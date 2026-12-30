"""Bramka terminu: porównuje dzień i godzinę od modelu AI ze słowami klienta.

Model podaje termin jako argument narzędzia, ale o terminie decyduje rozmowa. Pewne słowa klienta
wygrywają z argumentem, a gdy ich brakuje, klient dostaje pytanie zamiast wyboru modelu.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from enum import Enum

from app.calendar_rules import DAYS_AHEAD, TIMEZONE, bookable_range, next_open_day
from voice_agent.bare_number import read_bare_number
from voice_agent.booking import CONSENT, TERM_QUESTION
from voice_agent.calendar_text import (
    SAME_TERM,
    SHIFT_DAY,
    SHIFT_HOUR,
    Unclear,
    count_word,
    day_text,
    find_dates,
    find_hours,
    find_weekdays,
    fold,
    hours_text,
    read_client_term,
    read_day_and_hour,
    read_named_days,
)
from voice_agent.client_data import has_whole_phone
from voice_agent.consent import Said
from voice_agent.prompt import FILLER

# Klient prosi o jazdę: „umówmy”, „przejechałbym się”. „Umowa” i „przejechał 90 tysięcy” to nie to.
ASKS_FOR_DRIVE = re.compile(
    r"(?<!\w)(?:jazd|przejech(?!al)|przejechal(?:a|i|y)?by|przeja[zd]|pojezdz|rundk|przetest|umow(?!a|e|y)|umaw|"
    r"rezerw|zarezerw|termin|w ruchu(?!\w)|poprowadzi|wyprob|za kierownic)"
)
# Przy jednym aucie sam dzień wystarczy za prośbę o jazdę, chyba że klient mówi o czymś takim.
NOT_ABOUT_DRIVE = re.compile(
    r"(?<!\w)(?:kupi|kupn|kupow|zakup|odbi[oe]r|odebra|dostaw|dostarcz|przywiez|dowiez|"
    r"otwar|otwier|czynn|zamyka|zamkni|(?<!nie )pracuje|do ktorej|od ktorej|urodzin|imienin)"
)
# „W grudniu miał przegląd?” to pytanie o auto.
ABOUT_CAR = re.compile(r"(?<!\w)(?:przeglad|rocznik|rejestr|gwaranc|ubezpiecz|sprowadz|serwis)")
# „Pokażcie Fabię”. Klient chce zobaczyć auto, a nie zapisać się na jazdę.
SHOW_CAR = re.compile(r"(?<!\w)(?:pokaz\w*|zobacz\w*|obejrz\w*|macie)(?!\w)")
WITHDRAWN_DRIVE = re.compile(
    r"(?<!\w)(?:rezygn\w*|zrezygn\w*|nie chc\w*) (?:juz )?(?:z )?(?:tej )?jazdy"
)
STILL_BOOKS = re.compile(r"(?<!\w)(?:zapis|kiedy|woln)")
# Niejasnego terminu nie wybiera model, tylko klient.
UNCLEAR_QUESTIONS = {
    Unclear.DAY: "O który dokładnie dzień chodzi? Proszę podać datę.",
    Unclear.SEVERAL_DAYS: "Który z tych dni Państwu bardziej pasuje?",
    Unclear.HOUR: "O której dokładnie godzinie ma być jazda?",
    Unclear.MINUTES: "Jazdy zaczynają się o pełnych godzinach. Która godzina Państwu pasuje?",
}

NEAREST = re.compile(
    r"(?<!\w)(?:najblizsz\w*|najwczesniejsz\w*|(?:jak )?najszybciej|jak najwczesniej|"
    r"pierwsz\w+ (?:woln|mozliw)\w*|kiedy)(?!\w)"
)
# „Kiedy mogę” też pyta o pierwszy możliwy dzień, ale „Kiedy mam jazdę?” już nie.
CAN = r"(?:moge|mozna|mozemy|mogl[abiy]\w*|da sie|daloby sie|jest mozliw\w*)"
SOONEST = re.compile(
    r"(?<!\w)(?:naj(?:szybciej|wczesniej)|jak najpredzej|mozliwie szybko|"
    rf"(?:kiedy|od kiedy|na kiedy|jak szybko) (?:\w+ ){{0,2}}?{CAN}|"
    r"(?:kiedy|na kiedy) (?:\w+ ){0,3}?woln\w+)(?!\w)"
)
# „Najwcześniejszą” po usłyszanych godzinach wybiera jedną z nich, a nie nowy dzień.
SOONEST_TERM = re.compile(
    r"(?<!\w)(?:najblizsz|najwczesniejsz|najszybsz|pierwsz)\w+ (?:(?:woln|mozliw|dostepn)\w+ )?"
    r"(?:termin|dzien|dni|jazd|godzin)\w*(?!\w)"
)
NOT_SOONEST = re.compile(
    r"(?<!\w)(?:nie (?:\w+,? ){0,5}?naj(?:szyb|wczesn|bliz)\w*|(?:od|za)dzwon\w*|skontakt\w*|"
    r"rano|z rana|poludni\w*|wieczor\w*|po pracy|weekend\w*|"
    r"przelozyc|przesunac|odwolac|zrezygnowac|"
    r"termin\w* (?:platn|splat|wazn|waz|realiz)\w*)(?!\w)"
)
# „Pasuje mi poniedziałek albo wtorek” to wybór dnia jazdy, a „w piątek i sobotę pracuję” już nie.
CHOOSES_TERM = re.compile(
    r"(?<!\w)(?:albo|lub|ewentualnie|pasuj\w*|pasowal\w*|odpowiada\w*|moge|mozemy|mogl[abiy]\w*)(?!\w)"
)
NOT_TERM_CHOICE = re.compile(
    r"(?<!\w)(?:(?:od|za)dzwon\w*|dzwoni\w*|skontakt\w*|kontakt\w*|(?:widzi|oglad)al\w*|"
    r"ogloszen\w*)(?!\w)"
)
# Klient może mówić o innym dniu, choć żadnego nie umiemy odczytać.
MOVES_DAY = re.compile(
    r"(?<!\w)(?:dzien|dni\w*|tydz\w*|tygod\w*|termin\w*|nastepn\w*|kolejn\w*|inn\w*|przeloz\w*|"
    r"przesun\w*|poczat\w*|koniec|koncu|kiedy)(?!\w)"
)
MOVES_HOUR = re.compile(
    r"(?<!\w)(?:pozniej\w*|wczesniej\w*|inn\w*|ktor\w*|jak\w* godzin\w*|godzin\w*|kiedy|rano|"
    r"wieczor\w*|po poludniu|przed poludniem)(?!\w)"
)
MAYBE_TIME = re.compile(
    r"\d|(?<!\w)(?:(?:w|we|na|za|po|przed|od|do|okolo) (?!jazd|przejazd|test|sprawie|ten|tym|to)"
    r"\w+|dzien|dni|tydz\w*|tygod\w*)"
)
# Sam dzień tygodnia może wskazywać datę, która już padła. Te słowa liczą go od nowa.
COUNTED_DAY = re.compile(
    r"\d|(?<!\w)(?:najblizsz|przyszl|nastepn|kolejn|tydz|tygod|jutr|pojutrz|dzis)|\w(?:ego|ym)(?!\w)"
)
CLOCK_HOUR = re.compile(r"(?<!\w)(?:o|na|godzin\w*) \d{1,2}(?::\d\d)?(?!\w)")
# „Po niedzieli” to nie niedziela.
BESIDE_DAY = re.compile(r"(?<!\w)(?:po|przed|od|do|oprocz|poza|nie w|nie we) (?=\w)")
NOT_CHOSEN = re.compile(
    r"(?<!\w)(?:(?:po|przed|od|do|oprocz|poza|zamiast) (?=\w)|(?:nie|odpada|wykluczon\w*)(?!\w))"
)
REFUSES = re.compile(r"(?<!\w)(?:nie|inn\w*|wol[ea]\w*|zmien\w*|zmian\w*|odpada|zamiast)(?!\w)")
FITS = re.compile(
    r"(?<!\w)(?:pasuj\w*|odpowiada|moze byc|swietnie|super|zgoda|biore|poprosze|bierzemy)(?!\w)"
)
ANY = re.compile(r"(?<!\w)(?:obojetn\w*|ktorakolwiek|wszystko jedno|bez roznicy)(?!\w)")
# „O drugiej” to godzina, a „ta druga” to wybór z dwóch propozycji.
WHICH = (
    re.compile(r"(?<!\w)(?<!\bo )(?<!\bna )(?:pierwsz[aey]\w*|(?:naj)?wczesniejsz\w*)(?!\w)"),
    re.compile(r"(?<!\w)(?<!\bo )(?<!\bna )drug(?:a|iej)(?!\w)"),
    re.compile(r"(?<!\w)(?<!\bo )(?<!\bna )trzeci(?:a|ej)(?!\w)"),
)
LAST = re.compile(r"(?<!\w)(?:ostatni\w*|(?:naj)?pozniejsz\w*)(?!\w)")
SENTENCE = re.compile(r"(?:[^.?!]|\.(?=\d))+")
# W takim zdaniu asystent mówi, czego nie ma, więc to nie propozycja.
NOT_OFFERED = re.compile(r"(?<!\w)(?:zajet\w*|nie|zamkniet\w*|najdalej|najwczesniej)(?!\w)")
ASKS_DATA = re.compile(r"(?<!\w)imie(?!\w)")
ASKS_TERM = re.compile(r"(?<!\w)(?:dzien|dni|termin|godzin)\w*")


class Reason(Enum):
    """Dlaczego program poprawił lub zatrzymał termin od modelu. Bez danych klienta."""

    WRONG_DAY = "wrong_day"
    WRONG_HOUR = "wrong_hour"
    ADDED_HOUR = "added_hour"
    MISSED_HOUR = "missed_hour"
    UNREAD_DAY = "unread_day"
    UNCLEAR_DAY = "unclear_day"
    SEVERAL_DAYS = "several_days"
    UNCLEAR_HOUR = "unclear_hour"
    MINUTES = "minutes"


REASONS = {
    Unclear.DAY: Reason.UNCLEAR_DAY,
    Unclear.SEVERAL_DAYS: Reason.SEVERAL_DAYS,
    Unclear.HOUR: Reason.UNCLEAR_HOUR,
    Unclear.MINUTES: Reason.MINUTES,
}


@dataclass(frozen=True)
class Verdict:
    """Termin, z którym pójdzie narzędzie, albo pytanie do klienta."""

    day: str
    hour: int | None
    question: str | None = None
    reasons: tuple[Reason, ...] = ()


@dataclass(frozen=True)
class Proposal:
    """Dzień i godziny, które klient usłyszał od asystenta."""

    day: date | None = None
    hours: tuple[int, ...] = ()
    # Czy padły w ostatniej wypowiedzi, więc „tak” dotyczy właśnie ich.
    is_last: bool = False


@dataclass
class ClientTerm:
    """Termin, który wynika z całej rozmowy. „Świeże” jest to, co padło w ostatniej kolejce."""

    day: date | None = None
    hour: int | None = None
    unclear_day: Unclear | None = None
    unclear_hour: Unclear | None = None
    has_fresh_day: bool = False
    has_fresh_hour: bool = False
    has_fresh_unclear: bool = False
    # Dni, o które klient pytał przy okazji, np. „Czy w piątek jest otwarte?”.
    mentioned: set[date] = field(default_factory=set)
    # „Dzień później”, gdy klient chciał niedzielę, a usłyszał o poniedziałku: możliwe są oba dni.
    either: set[date] = field(default_factory=set)
    # Dni, między którymi klient się waha. Sam dzień tygodnia wskazuje potem jeden z nich.
    choices: set[date] = field(default_factory=set)
    latest: str = ""
    heard: str = ""
    proposal: Proposal = Proposal()

    def start_turn(self) -> None:
        self.has_fresh_day = self.has_fresh_hour = self.has_fresh_unclear = False
        self.mentioned = set()
        self.latest = ""

    def hear(self, text: str, today: date) -> None:
        """Wypowiedź asystenta."""
        self.heard = text
        made = read_proposal(text, today)
        self.proposal = made if made.day else replace(self.proposal, is_last=False)

    def say(self, text: str, today: date) -> None:
        """Wypowiedź klienta."""
        lacks_hour = self.hour is None and (self.day or self.proposal.day) is not None
        # Zaraz po „o 15:00 jest wolne” samo „13” też zmienia godzinę.
        heard_hour = self.proposal.is_last and bool(self.proposal.hours)
        text = read_bare_number(text, self.heard, lacks_hour or heard_hour)
        folded = fold(text)
        self.latest = f"{self.latest} ; {folded}"
        day, hour = read_day_and_hour(text, today)
        day = self._heard_weekday(folded, today) or self._same_week(folded, day, today) or day
        asks = ASKS_FOR_DRIVE.search(folded) is not None
        if not asks and (NOT_ABOUT_DRIVE.search(folded) or ABOUT_CAR.search(folded)):
            if isinstance(day, date):
                self.mentioned.add(day)
            return
        about_term = asks or ASKS_TERM.search(fold(self.heard)) is not None
        if day == today and not about_term and hour is None:
            # „Szukam dzisiaj Golfa” to nie prośba o jazdę.
            return
        if isinstance(day, date):
            self._take_day(day)
        elif isinstance(day, Unclear):
            self.unclear_day, self.has_fresh_unclear = day, True
            if day is Unclear.SEVERAL_DAYS:
                self.choices = read_named_days(text, today)
        elif not self._take_answer(folded, hour) and not (self.day or about_term):
            return
        if isinstance(hour, Unclear):
            self.unclear_hour = hour
        elif hour is not None:
            # „Dzień wcześniej, o szesnastej” to nie godzina w dniu z propozycji.
            moved = self.either if self.has_fresh_unclear else set()
            if day is None and self.proposal.day and (not moved or self.proposal.day in moved):
                self._take_day(self.proposal.day)
            self._take_hour(hour)

    def _heard_weekday(self, folded: str, today: date) -> date | None:
        """„Tę niedzielę” po rozmowie o niedzieli dziesiątego to ta sama niedziela."""
        weekdays = set(find_weekdays(folded))
        chosen = {day for day in self.choices if day.weekday() in weekdays}
        if len(weekdays) == len(chosen) == 1 and not (
            COUNTED_DAY.search(CLOCK_HOUR.sub(" ", folded)) or NOT_CHOSEN.search(folded)
        ):
            return chosen.pop()
        if len(weekdays) != 1 or COUNTED_DAY.search(folded) or BESIDE_DAY.search(folded):
            return None
        heard = find_dates(fold(self.heard), today)
        known = {day for day in (*heard, self.proposal.day, self.day) if day}
        same = {day for day in known if day.weekday() in weekdays}
        return same.pop() if len(same) == 1 else None

    def _same_week(self, folded: str, read: date | Unclear | None, today: date) -> date | None:
        """„To w piątek” po rozmowie o czwartku czternastego to piątek piętnastego."""
        # „Środkowa” godzina to nie środa.
        weekdays = set(find_weekdays(re.sub(r"(?<!\w)srod(?:k|ow)\w*", ";", folded)))
        if not self.day or not weekdays or COUNTED_DAY.search(CLOCK_HOUR.sub(" ", folded)):
            return None
        if isinstance(read, date):
            weekdays &= {read.weekday()}
        elif BESIDE_DAY.search(folded):
            return None
        if len(weekdays) != 1:
            return None
        day = _monday(self.day) + timedelta(days=weekdays.pop())
        return day if today < day <= today + timedelta(days=DAYS_AHEAD) else None

    def _take_day(self, day: date) -> None:
        self.either = set()
        if day not in self.choices:
            self.choices = set()
        self.day, self.has_fresh_day = day, True
        self.unclear_day, self.has_fresh_unclear = None, False
        self.proposal = Proposal()

    def _take_hour(self, hour: int | None) -> None:
        self.hour, self.has_fresh_hour = hour, hour is not None
        self.unclear_hour = None

    def _moved_hour(self, shift: re.Match[str]) -> int:
        hours = 2 if shift[1] == "dwie" else count_word(shift[1])
        return (self.hour or 0) + (-hours if shift[2] == "wczesniej" else hours)

    def _take_answer(self, folded: str, hour: int | Unclear | None) -> bool:
        """Zgoda, wybór z propozycji albo przesunięcie. Czy wypowiedź dotyczyła terminu."""
        offered = self.proposal
        shift_day, shift_hour = SHIFT_DAY.search(folded), SHIFT_HOUR.search(folded)
        if self.day and SAME_TERM.search(folded) and not (shift_day or shift_hour):
            self._take_day(self.day)
            if hour is None:
                self._take_hour(self.hour)
            return True
        base = offered.day or self.day
        if base and (shift := shift_day):
            days = count_word(shift[1]) * (7 if (shift[2] or "").startswith("ty") else 1)
            moved_by = timedelta(days=-days if shift[3] == "wczesniej" else days)
            possible = {day + moved_by for day in (offered.day, self.day) if day}
            # Klient przesuwa dzień, o który pytał, więc nie chodzi mu znowu o ten sam.
            possible = possible - {self.day} or possible
            if len(possible) > 1:
                self.either = possible
                self.unclear_day, self.has_fresh_unclear = Unclear.DAY, True
            else:
                self._take_day(possible.pop())
                if shift_hour and self.hour is not None:
                    self._take_hour(self._moved_hour(shift_hour))
            return True
        if (shift := shift_hour) and self.hour is not None:
            moved = self._moved_hour(shift)
            if base:
                self._take_day(base)
            self._take_hour(moved)
            return True
        if hour is not None or offered.day is None or REFUSES.search(folded):
            return hour is not None
        chosen = _choose(folded, offered.hours)
        agrees = CONSENT.is_yes(folded) or CONSENT.is_short_yes(folded) or FITS.search(folded)
        # „Jakie godziny są jeszcze wolne?” po prośbie o imię to pytanie, a nie dane.
        asks_more = "?" in folded or MOVES_DAY.search(folded) or MOVES_HOUR.search(folded)
        gives_data = has_whole_phone(folded) or (
            ASKS_DATA.search(fold(self.heard)) and not asks_more
        )
        if chosen is None and not (offered.is_last and (agrees or gives_data)):
            return False
        if chosen is None and len(offered.hours) == 1:
            chosen = offered.hours[0]
        self._take_day(offered.day)
        if offered.hours:
            self._take_hour(chosen)
        return True


def only_looks(text: str, today: date) -> bool:
    """Czy klient prosi tylko o pokazanie auta, bez słowa o jeździe i bez terminu."""
    folded = WITHDRAWN_DRIVE.sub(" ", fold(text))
    if not SHOW_CAR.search(folded) or ASKS_FOR_DRIVE.search(folded) or STILL_BOOKS.search(folded):
        return False
    return read_day_and_hour(text, today) == (None, None)


def asks_soonest(text: str, heard: str, today: date) -> bool:
    """„Kiedy najszybciej mogę się przejechać?”, ale nie „Kiedy macie otwarte?”.

    `heard` to ostatnia wypowiedź asystenta. Po pytaniu o dzień wystarczy „Jak najszybciej”.
    """
    folded = fold(text)
    if any(one.search(folded) for one in (NOT_SOONEST, NOT_ABOUT_DRIVE, ABOUT_CAR)):
        return False
    # Własny dzień lub godzina klienta idą zwykłą drogą.
    if read_client_term(text, today) or find_hours(folded):
        return False
    if not (ASKS_FOR_DRIVE.search(folded) or TERM_QUESTION in heard):
        return False
    is_choice = bool(read_proposal(heard, today).hours)
    return bool(SOONEST.search(folded) or (SOONEST_TERM.search(folded) and not is_choice))


def asks_which_term(unclear: Unclear, text: str) -> bool:
    """Czy niejasny termin dotyczy jazdy. Dwa dni albo dwie godziny wystarczą bez tego słowa."""
    folded = fold(text)
    if ASKS_FOR_DRIVE.search(folded):
        return True
    if unclear not in (Unclear.SEVERAL_DAYS, Unclear.HOUR) or not CHOOSES_TERM.search(folded):
        return False
    return not any(one.search(folded) for one in (NOT_ABOUT_DRIVE, ABOUT_CAR, NOT_TERM_CHOICE))


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _choose(folded: str, hours: Sequence[int]) -> int | None:
    """Jedna z usłyszanych godzin, np. „ta druga”."""
    if not hours:
        return None
    if ANY.search(folded):
        return hours[0]
    if LAST.search(folded):
        return hours[-1]
    for number, pattern in enumerate(WHICH):
        if number < len(hours) and pattern.search(folded):
            # Samo „druga” przy wolnej 14:00 mogłoby znaczyć jedno i drugie.
            is_clear = number + 13 not in hours or hours[number] == number + 13
            is_clear = is_clear or "wczesniejsz" in folded
            return hours[number] if is_clear or re.search(r"(?<!\w)t[aeę] ", folded) else None
    return None


def read_proposal(text: str, today: date) -> Proposal:
    """Ostatni dzień z wypowiedzi asystenta i wolne godziny, które przy nim podał."""
    day: date | None = None
    hours: set[int] = set()
    for match in SENTENCE.finditer(fold(text)):
        said = match[0]
        found = {one for one in find_dates(said, today) if one}
        is_offer = NOT_OFFERED.search(said) is None
        if len(found) == 1 and (is_offer or "najwczesniej" in said):
            named = found.pop()
            hours = hours if named == day else set()
            day = named
        if is_offer and day:
            hours |= {hour for hour, minutes in find_hours(said) if not minutes}
    return Proposal(day, tuple(sorted(hours)), is_last=True)


def read_client(said: Sequence[Said], today: date) -> ClientTerm:
    """Termin z całej rozmowy, bez udziału modelu."""
    term = ClientTerm()
    is_new_turn = True
    for one in said:
        if not one.by_client:
            # „Już sprawdzam.” nie kończy kolejki klienta.
            if one.text.strip() and one.text.strip() != FILLER:
                term.hear(one.text, today)
                is_new_turn = True
            continue
        if is_new_turn:
            term.start_turn()
            is_new_turn = False
        term.say(one.text, today)
    return term


def check_term(
    said: Sequence[Said], day: str, hour: int | None, now: datetime, needs_hour: bool = False
) -> Verdict:
    """Termin zgodny ze słowami klienta albo pytanie. `day` ma już poprawiony rok."""
    client = read_client(said, now.astimezone(TIMEZONE).date())
    try:
        wanted = date.fromisoformat(day)
    except ValueError:
        wanted = None
    checked = _check_day(client, wanted, hour, now)
    if checked.question:
        return checked
    right_hour, question, reason = _check_hour(client, hour, needs_hour)
    reasons = (*checked.reasons, *([reason] if reason else []))
    return Verdict(checked.day, right_hour, question, reasons)


def _check_day(client: ClientTerm, wanted: date | None, hour: int | None, now: datetime) -> Verdict:
    accepted = {client.proposal.day, *client.mentioned} - {None}

    def use(day: date, *reasons: Reason) -> Verdict:
        return Verdict(day.isoformat(), hour, None, reasons)

    def ask(reason: Reason) -> Verdict:
        return Verdict("", None, _day_question(client, wanted, hour, now), (reason,))

    if client.either:
        if wanted in client.either:
            return use(wanted)
        wanted = min(client.either)
    if client.unclear_day:
        if wanted and wanted == client.day and not client.has_fresh_unclear:
            return use(wanted)
        question = UNCLEAR_QUESTIONS[Unclear.SEVERAL_DAYS]
        if client.unclear_day is Unclear.SEVERAL_DAYS and question not in client.heard:
            return Verdict("", None, question, (Reason.SEVERAL_DAYS,))
        return ask(REASONS[client.unclear_day])
    if wanted and (wanted == client.day or (wanted in accepted and not client.has_fresh_day)):
        return use(wanted)
    if client.has_fresh_day and client.day:
        return use(client.day, Reason.WRONG_DAY)
    if NEAREST.search(client.latest):
        # Najbliższy dzień wybiera kalendarz, a nie model.
        first = next_open_day(now)
        return use(first) if wanted == first else use(first, Reason.WRONG_DAY)
    if client.day and not MOVES_DAY.search(client.latest):
        return use(client.proposal.day or client.day, Reason.WRONG_DAY)
    return ask(Reason.UNREAD_DAY)


def _day_question(client: ClientTerm, wanted: date | None, hour: int | None, now: datetime) -> str:
    """Pytanie o dzień od modelu, żeby klient mógł go po prostu potwierdzić."""
    first, last = bookable_range(now)
    named = set(find_weekdays(client.latest))
    is_beside = BESIDE_DAY.search(client.latest) is not None
    if len(named) == 1 and not is_beside and (wanted is None or wanted.weekday() not in named):
        # „W sobotę” powiedziane w sobotę: pytamy o najbliższą, w którą można umówić jazdę.
        wanted = first + timedelta(days=(named.pop() - first.weekday()) % 7)
    if wanted is None or not first <= wanted <= last:
        return UNCLEAR_QUESTIONS[Unclear.DAY]
    if not MAYBE_TIME.search(client.latest) and TERM_QUESTION not in client.heard:
        return TERM_QUESTION
    question = f"Czy chodzi o {day_text(wanted).partition(' ')[2]}"
    if hour is not None and hour == client.hour:
        question += f" o {hours_text([hour])}"
    return UNCLEAR_QUESTIONS[Unclear.DAY] if question in client.heard else f"{question}?"


def _check_hour(
    client: ClientTerm, hour: int | None, needs_hour: bool
) -> tuple[int | None, str | None, Reason | None]:
    if unclear := client.unclear_hour:
        question = UNCLEAR_QUESTIONS[unclear]
        # Drugi raz to samo pytanie nie pomoże, więc klient usłyszy wolne godziny.
        return None, None if question in client.heard else question, REASONS[unclear]
    if hour == client.hour and (hour is not None or not needs_hour):
        return hour, None, None
    if client.has_fresh_hour:
        return client.hour, None, Reason.MISSED_HOUR if hour is None else Reason.WRONG_HOUR
    if client.hour is None or MOVES_HOUR.search(client.latest):
        return None, None, Reason.ADDED_HOUR if hour is not None else None
    return client.hour, None, Reason.MISSED_HOUR if hour is None else Reason.WRONG_HOUR
