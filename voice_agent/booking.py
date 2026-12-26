"""Umawianie jazdy próbnej: wolne terminy, podsumowanie, zgoda klienta i zapis.

Moduł nie zależy od LiveKit. Wynik z polem `SAY` agent wypowiada słowo w słowo, a „wskazówka” mówi
modelowi AI, co powiedzieć własnymi słowami.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Any, Literal, Protocol

from app.calendar_rules import (
    DayProblem,
    TakenSlot,
    bookable_range,
    day_problem,
    free_hours,
    nearest_free_day,
    opening_hours,
    propose_hours,
)
from app.cars import Car
from app.drives import (
    CarUnavailable,
    Drive,
    DrivesUnavailable,
    PhoneBusy,
    PhoneLimitReached,
    SlotUnavailable,
)
from voice_agent.calendar_text import (
    DAY_WORDS,
    HOUR_WORDS,
    day_text,
    find_weekdays,
    fold,
    hours_text,
    term_text,
)
from voice_agent.speech import HUNDREDS, ONES, ONES_OF, TENS, TENS_OF
from voice_agent.trial_details import TrialDetails, parse_day, parse_details

SAY = "powiedz_dokładnie"
HINT = "wskazówka"
ALL_HOURS = "wszystkie_wolne_godziny"
TERM_QUESTION = "Który dzień Państwu pasuje?"
CONFIRM_QUESTION = "Czy zapisać tę jazdę?"

DAY_PROBLEMS = {
    DayProblem.TOO_SOON: "Jazdę można umówić najwcześniej na jutro.",
    DayProblem.TOO_LATE: "Jazdę można umówić najdalej na dwa tygodnie naprzód.",
    DayProblem.SUNDAY: "W niedzielę salon jest zamknięty.",
    DayProblem.HOLIDAY: "To dzień wolny od pracy i salon jest zamknięty.",
}
DATABASE_ERROR = (
    "Kalendarz jazd chwilowo nie działa, więc jazda nie została zapisana. "
    "Proszę spróbować ponownie za chwilę."
)


class Drives(Protocol):
    def taken(self, first: date, last: date) -> list[TakenSlot]: ...

    def save(
        self, car_id: int, day: date, hour: int, client_name: str, phone: str, now: datetime
    ) -> Drive: ...


@dataclass(frozen=True)
class Said:
    """Jedna wypowiedź z historii rozmowy. Przerwana wypowiedź agenta ma tylko to, co padło."""

    by_client: bool
    text: str = field(repr=False)


class Answer(Enum):
    """Co klient odpowiedział na podsumowanie."""

    YES = "yes"
    CHANGE = "change"
    UNCLEAR = "unclear"
    NOT_HEARD = "not_heard"


# --- Zgoda ---

NUMBER_WORDS = (
    {fold(word) for words in (ONES, ONES_OF, TENS, TENS_OF, HUNDREDS) for word in words if word}
    | set(DAY_WORDS)
    | set(HOUR_WORDS)
)
# Poprawka albo odmowa. Po niej potrzebne jest nowe podsumowanie.
CHANGE = re.compile(
    r"\d|(?<!\w)(?:nie|ale|jednak|lecz|tylko|zamiast|zle|blad\w*|bledn\w*|zmian\w*|zmien\w*|inn\w+|"
    r"popraw(?!n)\w*|pomyl\w*|wol[ea]\w*|czekaj\w*|stop|moment|chwil\w*|anuluj\w*|odwol\w*|"
    r"rezygn\w*|jutr\w*|pojutrz\w*|wczesniej\w*|pozniej\w*)(?!\w)"
)
YES = frozenset(
    "tak zgadza potwierdzam potwierdzamy dokladnie zgoda oczywiscie jasne poprawnie prawidlowo "
    "zapisac zapisz zapisujemy zapisuj".split()
)
# Reszta słów, które mogą stać przy zgodzie. Każde inne wymaga jeszcze jednego „tak”.
WITH_YES = frozenset(
    "no a i to jest sa sie jak najbardziej wszystko wszystkie dane prosze poprosze bardzo dziekuje "
    "dziekujemy dzieki super swietnie dobrze dobra ok okej okay okey mhm aha eee yyy hmm juz mozna "
    "moze byc pewnie w porzadku te ta jazde jazda termin pasuje teraz".split()
)


SAVE_REQUEST = re.compile(r"(?<!\w)zapis(?:ac|z|uj|ujemy)(?!\w)")
# Model AI twierdzi, że jazda jest zapisana. „Zostanie” i „czy” to jeszcze nie twierdzenie.
SAVED_CLAIM = re.compile(
    r"(?<!\w)(?:zapisa(?:n[aeoy]|lem|lam|lismy|no)|umowi(?:on[aey]|lem|lam|lismy|ono)|"
    r"zarezerwowa(?:n[aeoy]|lem|lam|lismy|no)|potwierdzon[aey])(?!\w)"
)
NOT_A_CLAIM = re.compile(
    r"(?<!\w)(?:nie|nic|bedzie|zostanie|gdy|kiedy|jesli|dopiero|zanim|aby|zeby)(?!\w)|^\W*czy(?!\w)"
)


def claims_saved(text: str) -> bool:
    folded = fold(text)
    return bool(SAVED_CLAIM.search(folded)) and not NOT_A_CLAIM.search(folded)


def is_change(text: str) -> bool:
    folded = fold(text)
    return bool(
        CHANGE.search(folded)
        or find_weekdays(folded)
        or not NUMBER_WORDS.isdisjoint(re.findall(r"\w+", folded))
    )


def is_yes(text: str) -> bool:
    """Tylko wyraźna zgoda. Pytanie, zastrzeżenie albo nieznane słowo to za mało."""
    words = set(re.findall(r"\w+", fold(text)))
    return not is_change(text) and bool(words & YES) and words <= YES | WITH_YES


def plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", fold(text)))


def read_answer(data: str, said: Sequence[Said]) -> Answer:
    """Ocenia rozmowę od ostatniego sprawdzenia danych. `data` to podsumowanie bez pytania."""
    summary = plain(data)
    heard = [n for n, one in enumerate(said) if not one.by_client and summary in plain(one.text)]
    if not heard:
        return Answer.NOT_HEARD
    after = said[heard[-1] + 1 :]
    if any(one.by_client and is_change(one.text) for one in after):
        return Answer.CHANGE
    questions = [number for number, one in enumerate(after) if not one.by_client]
    # Po innej wypowiedzi agenta „tak” może dotyczyć czegoś innego niż zapis.
    answer = " ".join(one.text for one in (after[questions[-1] + 1 :] if questions else after))
    asked = not questions or plain(CONFIRM_QUESTION) in plain(after[questions[-1]].text)
    # „Tak, proszę zapisać” jest jasne także bez naszego pytania.
    if is_yes(answer) and (asked or SAVE_REQUEST.search(fold(answer))):
        return Answer.YES
    return Answer.UNCLEAR


# --- Umawianie ---


def drive_data(car_name: str, details: TrialDetails) -> str:
    phone = " ".join(details.phone[start : start + 3] for start in (0, 3, 6))
    term = term_text(details.day, details.hour)
    return f"{car_name}, {term}, imię {details.name}, numer telefonu {phone}."


def summary_text(data: str) -> str:
    return f"Podsumowuję: {data} Czy wszystko się zgadza?"


def saved_text(car_name: str, term: str) -> str:
    return f"Jazda zapisana: {car_name}, {term}. Do zobaczenia w salonie."


@dataclass(frozen=True)
class Pending:
    """Dane czekające na zgodę. `said_before` to długość rozmowy w chwili sprawdzenia."""

    car: Car
    details: TrialDetails
    said_before: int

    @property
    def data(self) -> str:
        return drive_data(self.car.name, self.details)

    @property
    def summary(self) -> str:
        return summary_text(self.data)


@dataclass(frozen=True)
class DriveView:
    """Jazda na ekranie klienta. Telefon jest tylko przed zapisem, żeby klient go sprawdził."""

    state: Literal["to_confirm", "saved"]
    car_id: int
    car: str
    term: str
    name: str = field(repr=False)
    phone: str | None = field(default=None, repr=False)


class Booking:
    """Stan umawiania w jednej rozmowie."""

    def __init__(self, drives: Drives, clock: Callable[[], datetime]) -> None:
        self._drives = drives
        self._clock = clock
        self._pending: Pending | None = None
        self._contact_known = False
        self._taken: list[TakenSlot] = []
        self._saved: DriveView | None = None
        # Klient odrzucił podsumowanie, więc znika z ekranu do następnego.
        self._rejected = False
        # Przycisk na karcie zaczął umawianie, a klient nie podał jeszcze dnia.
        self._waiting_for_day = False
        # Terminy, które agent może podać: wolne godziny dnia, a osobno te już umawiane.
        self.free: dict[date, frozenset[int]] = {}
        self.agreed: set[tuple[date, int]] = set()
        # O te godziny pytał klient, więc agent może o nich wspomnieć, ale nie jako o wolnych.
        self.asked_hours: set[int] = set()

    @property
    def can_say_saved(self) -> bool:
        """Czy ostatnio umawiana jazda naprawdę jest zapisana."""
        return self._saved is not None and self._pending is None

    @property
    def question(self) -> str | None:
        """Pytanie, które pasuje, gdy dane czekają na zgodę."""
        return CONFIRM_QUESTION if self._pending else None

    @property
    def view(self) -> DriveView | None:
        """Dane do sprawdzenia, a bez nich ostatnia zapisana jazda."""
        pending = self._pending
        if pending is None or self._rejected:
            return self._saved
        details = pending.details
        term = sentence(term_text(details.day, details.hour))
        return DriveView(
            *("to_confirm", pending.car.id, pending.car.name, term, details.name, details.phone)
        )

    def cancel(self) -> None:
        """Klient zaczyna od nowa. Wcześniejsze podsumowanie przestaje obowiązywać."""
        self._pending = None
        self._waiting_for_day = True

    def find_times(self, car: Car, day: str, hour: int | None) -> dict[str, Any]:
        """Wolne godziny auta w podanym dniu."""
        self._waiting_for_day = False
        try:
            wanted = parse_day(self._with_right_year(day))
        except ValueError as error:
            return hint(str(error))
        try:
            free = self._free_hours(car, wanted)
            if hour is None and free:
                proposed = propose_hours(free)
                # Klient ma wiedzieć, że może wybrać także inną godzinę.
                example = "na przykład " if len(proposed) < len(free) else ""
                return {
                    SAY: f"{sentence(day_text(wanted))} jest wolne {example}o "
                    f"{hours_text(proposed)}. Która godzina Państwu pasuje?",
                    ALL_HOURS: all_hours(wanted, free),
                }
            if hour in free:
                if self._contact_known:
                    return hint(
                        "Ten termin jest wolny. Od razu użyj check_drive z tym samym imieniem i "
                        "numerem telefonu co poprzednio, chyba że klient poda inne."
                    )
                return {
                    SAY: f"{sentence(term_text(wanted, hour))} jest wolne. "
                    "Na jakie imię i jaki numer telefonu zapisać jazdę?"
                }
            return self._other_times(car, wanted, hour, free)
        except DrivesUnavailable:
            return {SAY: DATABASE_ERROR}

    def check(
        self, car: Car, day: str, hour: int, name: str, phone: str, said_before: int
    ) -> dict[str, Any]:
        """Sprawdza komplet danych i układa podsumowanie. Wcześniejsza zgoda przestaje działać."""
        self._pending = None
        self._rejected = False
        self._waiting_for_day = False
        try:
            details = parse_details(car.id, name, phone, self._with_right_year(day), hour)
        except ValueError as error:
            return hint(str(error))
        try:
            free = self._free_hours(car, details.day)
            if hour not in free:
                return self._other_times(car, details.day, hour, free)
        except DrivesUnavailable:
            return {SAY: DATABASE_ERROR}
        self._pending = Pending(car, details, said_before)
        self._contact_known = True
        self.agreed.add((details.day, hour))
        return {SAY: self._pending.summary}

    def unheard_summary(self, said: Sequence[Said]) -> str | None:
        """Podsumowanie do powtórzenia, gdy klient przerwał je słowem „tak”.

        Model AI kończył je wtedy własnymi słowami i następne „tak” niczego nie zapisywało.
        """
        pending = self._pending
        if pending is None or not said or not said[-1].by_client or not is_yes(said[-1].text):
            return None
        answer = read_answer(pending.data, said[pending.said_before :])
        return pending.summary if answer is Answer.NOT_HEARD else None

    def save(self, said: Sequence[Said]) -> dict[str, Any]:
        """Zapisuje jazdę tylko po wyraźnej zgodzie na pełne podsumowanie."""
        pending = self._pending
        if pending is None and self._waiting_for_day:
            return {SAY: TERM_QUESTION}
        if pending is None:
            return hint(
                "Nic nie czeka na zapis. Jeśli klient umawia nową jazdę lub coś zmienia przed "
                "zapisem, użyj check_drive. Nie mów, że coś zostało teraz zapisane."
            )
        answer = read_answer(pending.data, said[pending.said_before :])
        if answer is Answer.NOT_HEARD:
            return {SAY: pending.summary}
        if answer is Answer.CHANGE:
            self._rejected = True
            return hint(
                "Nic nie zostało zapisane, bo klient coś zmienia albo odmawia. Gdy podał poprawkę, "
                "użyj check_drive z poprawionymi danymi. W innym razie zapytaj, co poprawić."
            )
        if answer is Answer.UNCLEAR:
            return hint(
                "Nic nie zostało zapisane, bo brakuje wyraźnej zgody. Gdy klient poprawia dane, "
                "użyj check_drive. W innym razie odpowiedz krótko na jego wypowiedź i zakończ "
                f"dokładnie pytaniem: „{CONFIRM_QUESTION}”"
            )

        details = pending.details
        self._pending = None
        term = term_text(details.day, details.hour)
        try:
            drive = self._drives.save(
                *(details.car_id, details.day, details.hour),
                *(details.name, details.phone, self._clock()),
            )
        except SlotUnavailable:
            return self._lost_term(pending)
        except CarUnavailable:
            return hint(
                f"{pending.car.name} nie jest już dostępne i jazda nie została zapisana. "
                "Powiedz to i zaproponuj inne auta."
            )
        except PhoneBusy:
            return hint(
                "Jazda nie została zapisana, bo na ten numer jest już jazda innym autem o tej "
                "samej godzinie. Powiedz to i zapytaj o inną godzinę."
            )
        except PhoneLimitReached:
            return hint(
                "Jazda nie została zapisana, bo na ten numer są już dwie nadchodzące jazdy, a "
                "więcej nie można. Powiedz to. Nie proponuj innego terminu ani innego numeru."
            )
        except DrivesUnavailable:
            return {SAY: DATABASE_ERROR}
        self._saved = DriveView(
            *("saved", drive.car_id, drive.car_name, sentence(term), drive.client_name)
        )
        return {SAY: saved_text(drive.car_name, term)}

    def _with_right_year(self, day: str) -> str:
        """Pod koniec roku model AI podaje czasem zły rok, np. przy „30 grudnia”.

        Jazda jest najdalej za dwa tygodnie, więc rok wynika z samego dnia i miesiąca.
        """
        first, last = bookable_range(self._clock())
        days = (first + timedelta(days=number) for number in range((last - first).days + 1))
        return next((str(right) for right in days if str(right)[5:] == day[5:]), day)

    def _free_hours(self, car: Car, day: date) -> list[int]:
        now = self._clock()
        self._taken = self._drives.taken(*bookable_range(now))
        free = free_hours(day, car.id, self._taken, now)
        self.free[day] = frozenset(free)
        return free

    def _lost_term(self, pending: Pending) -> dict[str, Any]:
        """Ktoś zajął termin między podsumowaniem a zapisem."""
        day, hour = pending.details.day, pending.details.hour
        self.agreed.discard((day, hour))
        try:
            answer = self._other_times(pending.car, day, hour, self._free_hours(pending.car, day))
        except DrivesUnavailable:
            return {SAY: DATABASE_ERROR}
        reason = "Jazda nie została zapisana, bo termin właśnie się zajął."
        return answer | hint(f"{reason} {answer[HINT]}")

    def _other_times(
        self, car: Car, day: date, hour: int | None, free: Sequence[int]
    ) -> dict[str, Any]:
        """Dlaczego termin odpada i co jest wolne w zamian."""
        now = self._clock()
        if hour is not None:
            self.asked_hours.add(hour)
        problem = day_problem(day, now)
        if free:
            closed = hour not in opening_hours(day)
            reason = "salon nie prowadzi wtedy jazd" if closed else "ten termin jest zajęty"
            answer = hint(
                f"O {hour}:00 {reason}. Powiedz to i podaj najbliższe wolne godziny: "
                f"{day_text(day)} o {hours_text(propose_hours(free, hour))}. Zapytaj, która pasuje."
            )
            return answer | {ALL_HOURS: all_hours(day, free)}
        reason = DAY_PROBLEMS[problem] if problem else f"Brak wolnych godzin {day_text(day)}."
        other = nearest_free_day(day, car.id, self._taken, now)
        if other is None:
            return hint(f"{reason} W najbliższych dwóch tygodniach to auto nie ma wolnych godzin.")
        hours = free_hours(other, car.id, self._taken, now)
        self.free[other] = frozenset(hours)
        answer = hint(
            f"{reason} Powiedz to i zaproponuj najbliższy wolny dzień: {day_text(other)} o "
            f"{hours_text(propose_hours(hours, hour))}. Zapytaj, czy pasuje."
        )
        return answer | {ALL_HOURS: all_hours(other, hours)}


def hint(text: str) -> dict[str, str]:
    return {HINT: text}


def all_hours(day: date, hours: Sequence[int]) -> str:
    """Pełna lista dla modelu AI, bo na głos padają najwyżej trzy godziny."""
    return f"{day_text(day)}: {hours_text(hours)}"


def sentence(text: str) -> str:
    return text[0].upper() + text[1:]
