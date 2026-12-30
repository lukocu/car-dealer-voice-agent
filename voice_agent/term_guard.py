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
from app.cars import Car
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
from voice_agent.consent import plain
from voice_agent.contact import NEW_OFFER, OFFER
from voice_agent.price_guard import named_cars

# Zdanie obiecuje wolny albo zapisany termin.
PROMISE = re.compile(r"woln|dostepn|zapisa[nl]|umowi(?:on|lem|lam)|zarezerw|zaprasza|do zobaczenia")
REFUSAL = re.compile(
    r"(?<!\w)(?:nie|niestety|brak\w*|zajet\w*|zamkniet\w*|nieczynn\w*|swiet\w*|najwczesniej|"
    r"najpozniej|najdalej)(?!\w)"
)

# O czym jest „zapisana”. Bez tych słów zdanie może dotyczyć jazdy albo prośby.
ABOUT_DRIVE = re.compile(r"(?<!\w)(?:jazd|termin|rezerw|umow)")
# Zdanie mówi o wolnym terminie, a nie o już zapisanym.
SAYS_FREE = re.compile(r"(?<!\w)(?:woln|dostepn)")
ABOUT_SAVED = re.compile(r"zapisa[nl]|zapraszam|do zobaczenia")
ABOUT_REQUEST = re.compile(r"(?<!\w)(?:prosb|kontakt|zglosz|wiadomosc|spraw[aey](?!\w))")
# Obietnica dla klienta także w czasie przyszłym: „przekażę”, „oddzwonimy”.
PASSED_ON = re.compile(
    r"(?<!\w)(?:przekaza(?:n[aeoy]|l[ae]m|lismy|no)|przekaz(?:e|emy|uje|ujemy|a)|"
    r"wysla(?:n[aeoy]|l[ae]m|lismy|no)|zglosz(?:on[aey]|ono)|zglosil[ae]m)(?!\w)"
)
# To samo o przyszłości. Po zapisanej prośbie taka obietnica dotyczy nowej, jeszcze niezapisanej.
WILL_PASS_ON = re.compile(r"(?<!\w)przekaz(?:e|emy|uje|ujemy|a)(?!\w)")
# Agent nie umie niczego dopisać do zapisanej prośby.
ADDED = re.compile(
    r"(?<!\w)(?:(?:dopisa|doda|zaktualizowa|uzupelni)(?:l[ae]m|lismy|n[aeoy])|"
    r"dopis(?:ze|zemy|uje)|dodam|dodaje|zaktualizuje|uzupelni(?:e|on[aey]))(?!\w)"
)
# Agent nie zmienia ani nie odwołuje jazd i nie wie, czy zrobi to pracownik.
CANCELLED = re.compile(r"(?<!\w)(?:odwolan[aeo]|anulowan[aeo])(?!\w)")
DRIVE_CHANGED = re.compile(
    r"(?<!\w)(?:(?:odwola|anulowa|zmieni|przelozy|przesune)(?:l[ae]m|lismy)|odwola(?:m|my)?|anuluje(?:my)?|"
    r"(?:zmieni|przeloz|przesuni)on[aey]|przesuniet[aey]|zmieni(?:e|my)?|przeloz(?:e|y|ymy)|"
    r"przesun(?:e|ie|iemy))(?!\w)"
)
# Nazwa narzędzia albo pola, np. „check_drive”. Model AI czyta wtedy polecenie zamiast je wykonać.
INTERNAL = re.compile(r"[^\W_]_[^\W_]")
GO_ON = "Czy przejść dalej?"
UNCHANGED = "Nie mogę zmienić ani odwołać zapisanej jazdy."
NOT_SAVED = "Ta jazda nie została zapisana."
REGISTERED = re.compile(
    r"(?<!\w)(?:przyjet[aeo]|zarejestrowan[aeo]|"
    r"(?:czeka|trafil)\w* (?:juz )?(?:na|do) pracowni\w+)(?!\w)"
)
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
    # Wolne godziny i umówione terminy zaczynają się od id auta, dla którego je sprawdzono.
    free: Mapping[tuple[int, date], Collection[int]] = field(default_factory=dict)
    agreed: Collection[tuple[int, date, int]] = ()
    # To, o co pytał klient. Agent może to powtórzyć, ale nie obiecać.
    asked_hours: Collection[tuple[int, int]] = ()
    asked_days: Collection[date] = ()
    # Czy agent może powiedzieć, że jazda jest zapisana.
    can_say_saved: bool = False
    # Czy agent może powiedzieć, że prośba o kontakt jest zapisana.
    contact_saved: bool = False
    cars: Collection[Car] = ()
    # Id aut, o których klient teraz mówi. Dotyczy ich zdanie bez nazwy auta.
    current: Collection[int] = ()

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

    def fits(day: date) -> bool:
        return day in dates if dates else not weekdays or day.weekday() in weekdays

    # Auta, o których jest zdanie. Termin musi być wolny dla każdego z nich.
    named = named_cars(text, known.cars)
    groups = [{car.id for car in same} for same in named] or [set(known.current)]
    free = {(car, day, hour) for (car, day), hours in known.free.items() for hour in hours}
    free = {term for term in free | set(known.agreed) if fits(term[1])}
    if not named and known.can_say_saved and ABOUT_SAVED.search(folded):
        # „Do zobaczenia w piątek o 10:00” dotyczy zapisanej jazdy, także po pytaniu o inne auto.
        groups = [{car} for car, *_ in known.agreed][-1:] or groups
    hours = find_hours(folded)
    for hour, minutes in hours:
        free_for = {car for car, _, free_hour in free if free_hour == hour}
        offered = minutes == 0 and all(same and same <= free_for for same in groups)
        if not offered and (promise or (hour, minutes) not in known.asked_hours):
            return False

    # „Ten termin też jest wolny”, choć sprawdzony był tylko dla innego auta.
    about_term = dates or weekdays or "termin" in folded
    if free and promise and not hours and about_term and SAYS_FREE.search(folded):
        checked = {car for car, *_ in free}
        return all(same and same <= checked for same in groups)
    return True


def claims_changed_drive(text: str) -> bool:
    """„Jazda jest odwołana”, „przełożę jazdę”. Takiego zdania agent nigdy nie może powiedzieć."""
    folded = fold(text)
    if CONDITION.search(folded):
        return False
    about_drive = ABOUT_DRIVE.search(folded) is not None
    return any(
        CANCELLED.search(clause) or (about_drive and DRIVE_CHANGED.search(clause))
        for clause in CLAUSE.split(folded)
        if not NEGATION.search(clause)
    )


def promises_new_request(text: str) -> bool:
    """Obietnica przekazania nowej sprawy albo dopisania jej do zapisanej prośby."""
    folded = fold(text)
    if CONDITION.search(folded):
        return False
    about_request = ABOUT_REQUEST.search(folded) is not None
    return any(
        WILL_PASS_ON.search(clause) or (about_request and ADDED.search(clause))
        for clause in CLAUSE.split(folded)
        if not NEGATION.search(clause)
    )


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
    new_request: str = NEW_OFFER,
    about_change: str = UNCHANGED,
) -> AsyncIterator[ChatChunk | str | FlushSentinel]:
    """Zamiast nieprawdziwego zdania pada pytanie, najwyżej raz w odpowiedzi."""
    asked = False
    said_instead: set[str] = set()
    async for chunk in chunks:
        replacement = None
        if isinstance(chunk, str) and plain(chunk) in said_instead:
            # Model zadał to samo pytanie, które przed chwilą podstawił program.
            continue
        if isinstance(chunk, str):
            if INTERNAL.search(chunk):
                # Gdy dane czekają na zgodę, „tak” może dotyczyć tylko pytania o nią.
                replacement = GO_ON if question == TERM_QUESTION else question
            elif claims_changed_drive(chunk):
                replacement = about_change
            elif promises_new_request(chunk):
                replacement = new_request if known.contact_saved else about_contact
            elif not is_true_about_contact(chunk, known):
                replacement = about_contact
            elif not is_allowed(chunk, known):
                replacement = question
        if replacement is None:
            yield chunk
            continue
        on_blocked()
        if not asked:
            asked = True
            sentences = [plain(one) for one in re.findall(r"[^.!?]+[.!?]*", replacement)]
            said_instead = {plain(replacement), *sentences} - {""}
            yield replacement + (" " if chunk[-1].isspace() else "")


def known_terms(
    now: datetime,
    client_says: Iterable[str],
    free: Mapping[tuple[int, date], Collection[int]],
    agreed: Collection[tuple[int, date, int]],
    asked_hours: Collection[int],
    can_say_saved: bool = False,
    contact_saved: bool = False,
    cars: Collection[Car] = (),
    current: Collection[int] = (),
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
        cars=tuple(cars),
        current=tuple(current),
    )
