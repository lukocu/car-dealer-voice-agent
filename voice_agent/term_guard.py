"""Zatrzymuje termin spoza kalendarza i nieprawdziwe zapewnienia, zanim klient je usłyszy.

Działa za blokadą cen, która oddaje tekst całymi zdaniami.
"""

import re
from collections.abc import AsyncIterable, AsyncIterator, Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime

from livekit.agents import FlushSentinel
from livekit.agents.llm import ChatChunk

from app.calendar_rules import (
    SATURDAY,
    SATURDAY_HOURS,
    SUNDAY,
    TIMEZONE,
    WEEKDAY_HOURS,
    bookable_range,
    day_problem,
)
from voice_agent.booking import TERM_QUESTION, claims_saved
from voice_agent.calendar_text import (
    HOUR,
    HOUR_RANGE,
    HOUR_WORDS,
    find_dates,
    find_hours,
    find_weekdays,
    fold,
    read_hour,
)
from voice_agent.contact import OFFER

# Zdanie obiecuje wolny albo zapisany termin.
PROMISE = re.compile(r"woln|dostepn|zapisa[nl]|umowi(?:on|lem|lam)|zarezerw|zaprasza|do zobaczenia")
REFUSAL = re.compile(
    r"(?<!\w)(?:nie|niestety|brak\w*|zajet\w*|zamkniet\w*|nieczynn\w*|swiet\w*|najwczesniej|"
    r"najpozniej|najdalej)(?!\w)"
)

# O czym jest „zapisana”. Bez tych słów zdanie może dotyczyć jazdy albo prośby.
ABOUT_DRIVE = re.compile(r"(?<!\w)(?:jazd|termin|rezerw|umow)")
ABOUT_REQUEST = re.compile(r"(?<!\w)(?:prosb|kontakt|zglosz|wiadomosc|spraw[aey](?!\w))")
# Obietnica dla klienta także w czasie przyszłym: „przekażę”, „oddzwonimy”.
PASSED_ON = re.compile(
    r"(?<!\w)(?:przekaza(?:n[aeoy]|l[ae]m|lismy|no)|przekaz(?:e|emy|uje|ujemy|a)|"
    r"wysla(?:n[aeoy]|l[ae]m|lismy|no)|zglosz(?:on[aey]|ono)|zglosil[ae]m)(?!\w)"
)
REGISTERED = re.compile(r"(?<!\w)(?:przyjet[aeo]|zarejestrowan[aeo])(?!\w)")
CONTACT_VERB = r"(?:od|za)dzwonic|skontaktowac|odezwac"
CALLBACK = re.compile(
    r"(?<!\w)(?:(?:od|za)dzwoni(?:my|a)?|skontaktuj(?:e|a|emy)|odezw(?:ie|iemy|a)|"
    rf"(?:powin\w+|bedzie\w*|beda)\s(?:\w+\s)*(?:{CONTACT_VERB}))(?!\w)"
)
POSSIBLE_CALLBACK = re.compile(rf"(?<!\w)(?:{CONTACT_VERB})(?!\w)")
SOON = re.compile(
    r"(?<!\w)(?:zaraz|wkrotce|niedlugo|niebawem|szybko|najszybciej|natychmiast|od razu|dzis\w*|"
    r"jutr\w*|pojutrz\w*|rano|wieczor\w*|poludni\w*|chwil\w*|minut\w*|godzin\w*|dni|dnia|dniu|"
    r"dob[ay]|tygodni\w*|tydzien)(?!\w)"
)
CONDITION = re.compile(r"(?<!\w)(?:gdy|jesli|jezeli|dopiero|zanim|(?:ze|a)by\w*)(?!\w)")
NEGATION = re.compile(r"(?<!\w)(?:nie|nic|nikt)(?!\w)|^\W*czy(?!\w)")
# „Nie wiem, kiedy…” to jedna myśl, a „…, ale” zaczyna następną.
CLAUSE = re.compile(
    r"[;:]|(?:,|(?<!\w)(?:i|a|ale|wiec)(?!\w))"
    r"(?!\s*(?:i\s)?(?:ze|czy|kiedy|jak|kto|o ktorej)(?!\w))"
)


def hour_ranges(hours: range) -> set[tuple[int, int]]:
    """Od otwarcia do ostatniej jazdy albo do zamknięcia salonu."""
    return {(hours[0], hours[-1]), (hours[0], hours[-1] + 1)}


@dataclass(frozen=True)
class KnownTerms:
    """Terminy, o których agent może mówić."""

    now: datetime
    free: Mapping[date, Collection[int]] = field(default_factory=dict)
    agreed: Collection[tuple[date, int]] = ()
    # To, o co pytał klient. Agent może to powtórzyć, ale nie obiecać.
    asked_hours: Collection[tuple[int, int]] = ()
    asked_days: Collection[date] = ()
    # Czy agent może powiedzieć, że jazda jest zapisana.
    can_say_saved: bool = False
    # Czy agent może powiedzieć, że prośba o kontakt jest zapisana.
    contact_saved: bool = False

    @property
    def today(self) -> date:
        return self.now.astimezone(TIMEZONE).date()


def client_hours(text: str) -> set[tuple[int, int]]:
    """Każda możliwa godzina z wypowiedzi klienta. „O trzeciej” to też 15:00."""
    folded = fold(text)
    found = find_hours(folded) | {read_hour(hour) for hour in re.findall(HOUR, folded)}
    found |= {(HOUR_WORDS[word], 0) for word in re.findall(r"\w+", folded) if word in HOUR_WORDS}
    return found | {(hour + 12, minutes) for hour, minutes in found if 0 < hour < 8}


def client_days(text: str, now: datetime) -> set[date]:
    return {day for day in find_dates(fold(text), now.astimezone(TIMEZONE).date()) if day}


def is_allowed(text: str, known: KnownTerms) -> bool:
    """Czy terminy w zdaniu są z kalendarza lub od klienta, a „zapisana” jest prawdą."""
    folded = fold(text)
    if claims_saved(text) and not known.can_say_saved:
        other = ABOUT_REQUEST.search(folded) is not None or known.contact_saved
        if ABOUT_DRIVE.search(folded) or not other:
            return False
    weekdays = find_weekdays(folded)
    dates = find_dates(folded, known.today)
    refusal = REFUSAL.search(folded) is not None
    promise = not refusal and PROMISE.search(folded) is not None

    # „Od poniedziałku do piątku od 9:00 do 17:00” to godziny otwarcia, a nie termin jazdy.
    ranges = {(read_hour(start)[0], read_hour(end)[0]) for start, end in HOUR_RANGE.findall(folded)}
    if ranges:
        opening = hour_ranges(WEEKDAY_HOURS) if set(weekdays) != {SATURDAY} else set()
        opening |= hour_ranges(SATURDAY_HOURS) if SATURDAY in weekdays or not weekdays else set()
        if not ranges <= opening:
            return False
        folded = HOUR_RANGE.sub(" ", folded)

    first, last = bookable_range(known.now)
    for day in dates:
        if day is None:
            return False
        in_range = first <= day <= last
        is_open = day_problem(day, known.now) is None
        asked = day in known.asked_days
        if not (is_open or (refusal and (in_range or asked)) or (asked and not promise)):
            return False
    if len(dates) == len(weekdays) and dates:
        if [day.weekday() for day in dates] != weekdays:
            return False
    elif SUNDAY in weekdays and not refusal and not dates:
        return False

    free = {(day, hour) for day, hours in known.free.items() for hour in hours}
    free |= set(known.agreed)
    for hour, minutes in find_hours(folded):
        offered = minutes == 0 and any(
            hour == free_hour
            and (not dates or day in dates)
            and (dates or not weekdays or day.weekday() in weekdays)
            for day, free_hour in free
        )
        if not offered and (promise or (hour, minutes) not in known.asked_hours):
            return False
    return True


def is_true_about_contact(text: str, known: KnownTerms) -> bool:
    """Czy prośba naprawdę jest zapisana, a termin kontaktu nie jest wymyślony."""
    folded = fold(text)
    clauses = [clause for clause in CLAUSE.split(folded) if not NEGATION.search(clause)]
    promises_call = any(CALLBACK.search(clause) for clause in clauses)
    if promises_call or any(POSSIBLE_CALLBACK.search(clause) for clause in clauses):
        if SOON.search(folded) or find_weekdays(folded) or find_hours(folded):
            return False
    if known.contact_saved or CONDITION.search(folded):
        return True
    claims = ABOUT_REQUEST.search(folded) is not None and any(
        claims_saved(clause) or REGISTERED.search(clause) for clause in clauses
    )
    return not (promises_call or claims or any(PASSED_ON.search(clause) for clause in clauses))


async def guard_terms(
    chunks: AsyncIterable[ChatChunk | str | FlushSentinel],
    known: KnownTerms,
    on_blocked: Callable[[], None],
    question: str = TERM_QUESTION,
    about_contact: str = OFFER,
) -> AsyncIterator[ChatChunk | str | FlushSentinel]:
    """Zamiast nieprawdziwego zdania pada pytanie, najwyżej raz w odpowiedzi."""
    asked = False
    async for chunk in chunks:
        replacement = None
        if isinstance(chunk, str):
            if not is_true_about_contact(chunk, known):
                replacement = about_contact
            elif not is_allowed(chunk, known):
                replacement = question
        if replacement is None:
            yield chunk
            continue
        on_blocked()
        if not asked:
            asked = True
            yield replacement + (" " if chunk[-1].isspace() else "")


def known_terms(
    now: datetime,
    client_says: Iterable[str],
    free: Mapping[date, Collection[int]],
    agreed: Collection[tuple[date, int]],
    asked_hours: Collection[int],
    can_say_saved: bool = False,
    contact_saved: bool = False,
) -> KnownTerms:
    says = list(client_says)
    hours = {(hour, 0) for hour in asked_hours}
    return KnownTerms(
        now=now,
        free=dict(free),
        agreed=set(agreed),
        asked_hours=hours.union(*map(client_hours, says)),
        asked_days=set().union(*(client_days(text, now) for text in says)),
        can_say_saved=can_say_saved,
        contact_saved=contact_saved,
    )
