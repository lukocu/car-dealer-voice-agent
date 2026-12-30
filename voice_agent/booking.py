"""Umawianie jazdy próbnej: wolne terminy, podsumowanie, zgoda klienta i zapis."""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, ClassVar, Literal, Protocol

from app.calendar_rules import (
    DayProblem,
    TakenSlot,
    bookable_range,
    day_problem,
    free_hours,
    nearest_free_day,
    next_open_day,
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
from voice_agent.calendar_text import PartOfDay, day_name, day_text, fold, hours_text, term_text
from voice_agent.client_data import ask_for_missing
from voice_agent.consent import HINT, SAY, Answer, Consent, Said, asks_term_again, gives_up, hint
from voice_agent.contact import is_refusal
from voice_agent.trial_details import (
    TrialDetails,
    parse_day,
    parse_details,
    parse_term,
    person_data,
)

ALL_HOURS = "wszystkie_wolne_godziny"
TERM_QUESTION = "Który dzień Państwu pasuje?"
DATA_QUESTION = "Na jakie imię i jaki numer telefonu zapisać jazdę?"
CONSENT = Consent(
    question="Czy zapisać tę jazdę?",
    orders=frozenset(
        "zapisac zapisz zapiszcie zapisujemy zapisuj zapisujcie rezerwuj rezerwujcie rezerwujemy "
        "rezerwowac zarezerwowac zarezerwuj zarezerwujcie umow umowcie umowic "
        "wpisz wpiszcie wpisac zapisanie zarezerwowanie".split()
    ),
    about=frozenset("jazde jazda jazdy termin dzien godzina godzine rezerwacje auto zapis".split()),
    summary_question="Czy wszystko się zgadza?",
)

# Dzień w zdaniu mówi klientowi, jak agent go zrozumiał.
DAY_PROBLEMS = {
    DayProblem.TOO_SOON: "Jazdę można umówić najwcześniej na {}.",
    DayProblem.TOO_LATE: "Jazdę można umówić najdalej na dwa tygodnie naprzód.",
    DayProblem.SUNDAY: "{} salon jest zamknięty.",
    DayProblem.HOLIDAY: "{} jest święto i salon jest zamknięty.",
}
TOMORROW = "jutro"
NO_FREE_HOURS = (
    "W najbliższych dwóch tygodniach to auto nie ma wolnych godzin. Czy poszukać innego auta?"
)
DATABASE_ERROR = (
    "Kalendarz jazd chwilowo nie działa, więc jazda nie została zapisana. "
    "Proszę spróbować ponownie za chwilę."
)


class Drives(Protocol):
    def taken(self, first: date, last: date) -> list[TakenSlot]: ...

    def save(
        self, car_id: int, day: date, hour: int, client_name: str, phone: str, now: datetime
    ) -> Drive: ...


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


def drive_data(car_name: str, details: TrialDetails) -> str:
    term = term_text(details.day, details.hour)
    return f"{car_name}, {term}, {person_data(details.name, details.phone)}"


def summary_text(data: str) -> str:
    return f"Podsumowuję: {data} {CONSENT.summary_question}"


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

    kind: ClassVar = "drive"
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
        # O tym wolnym terminie klient już słyszał, więc nie trzeba go powtarzać.
        self._told_free: tuple[int, date, int] | None = None
        self._taken: list[TakenSlot] = []
        self._saved: DriveView | None = None
        # Ostatni zapis się nie udał, np. ktoś zajął termin albo baza nie działa.
        self._failed = False
        # Klient odrzucił podsumowanie, więc znika z ekranu do następnego.
        self._rejected = False
        # Długość rozmowy, w której klient zrezygnował po podsumowaniu.
        self._refused_at: int | None = None
        # Przycisk na karcie zaczął umawianie, a klient nie podał jeszcze dnia.
        self._waiting_for_day = False
        # Terminy, które agent może podać: wolne godziny dnia, a osobno te już umawiane.
        # Pierwszy jest id auta, bo godzina wolna dla jednego auta bywa zajęta dla innego.
        self.free: dict[tuple[int, date], frozenset[int]] = {}
        self.agreed: set[tuple[int, date, int]] = set()
        # Id auta, dzień i godzina, o które klient pytał ostatnio.
        self.last_term: tuple[int, date, int | None] | None = None
        # O te godziny pytał klient, więc agent może o nich wspomnieć, ale nie jako o wolnych.
        self.asked_hours: set[int] = set()
        # Pora dnia, o którą prosi klient. Ustawia ją agent, a propozycje godzin jej pilnują.
        self.part_of_day: PartOfDay | None = None

    @property
    def can_say_saved(self) -> bool:
        """Czy ostatnio umawiana jazda naprawdę jest zapisana."""
        return self._saved is not None and self._pending is None and not self._failed

    @property
    def question(self) -> str | None:
        """Pytanie, które pasuje, gdy dane czekają na zgodę."""
        return CONSENT.question if self._pending and not self._rejected else None

    @property
    def waits_since(self) -> int:
        """Długość rozmowy, przy której dane zaczęły czekać na zgodę."""
        return self._pending.said_before if self._pending else 0

    @property
    def refused(self) -> bool:
        """Czy klient odrzucił ostatnie podsumowanie i nie dostał jeszcze nowego."""
        return self._pending is not None and self._rejected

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

    def set_aside(self) -> None:
        """Klient przeszedł do prośby. Jazda będzie potrzebować nowego podsumowania."""
        self._pending = None
        self._waiting_for_day = False

    def cancel(self) -> None:
        """Klient zaczyna od nowa. Wcześniejsze podsumowanie przestaje obowiązywać."""
        self._pending = None
        self._waiting_for_day = True

    @property
    def knows_client(self) -> bool:
        """Czy klient podał już w tej rozmowie imię i numer do jazdy."""
        return self._contact_known

    def ask_term(self, question: str) -> dict[str, Any]:
        """Pytanie o termin. „Tak” ma teraz dotyczyć jego, a nie starego podsumowania."""
        self.set_aside()
        return {SAY: question}

    def find_times(self, car: Car, day: str, hour: int | None, heard: str = "") -> dict[str, Any]:
        """Wolne godziny auta w podanym dniu. `heard` to ostatnia wypowiedź asystenta."""
        self._waiting_for_day = False
        try:
            wanted = parse_day(self.with_right_year(day))
        except ValueError as error:
            return hint(str(error))
        self.last_term = (car.id, wanted, hour)
        try:
            free = self._free_hours(car, wanted)
            if hour is None and free:
                pending = self._pending
                if pending and pending.details.hour in free:
                    # Klient podał już godzinę, więc przy zmianie dnia nie trzeba o nią pytać.
                    return hint(
                        "Gdy klient zmienia tylko dzień, od razu użyj check_drive z dniem "
                        f"{wanted} i resztą danych bez zmian: {_same_data(pending)}. Gdy pyta o "
                        "wolne godziny albo chce inną, podaj najwyżej trzy z listy i zapytaj, "
                        "która pasuje."
                    ) | {ALL_HOURS: all_hours(wanted, free)}
                proposed = propose_hours(self._in_part(free) or free)
                # Klient ma wiedzieć, że może wybrać także inną godzinę.
                example = "na przykład " if len(proposed) < len(free) else ""
                start = f"{sentence(day_text(wanted))} jest wolne"
                if missing := self._nothing_in_part(free):
                    start = f"{sentence(day_text(wanted))} {missing}. Wolne jest"
                said = f"{start} {example}o {hours_text(proposed)}. Która godzina Państwu pasuje?"
                if said in heard:
                    # Drugi raz to samo zdanie nie pomoże klientowi, którego nie zrozumieliśmy.
                    examples = " albo ".join(f"„godzina {one}:00”" for one in proposed[:2])
                    said = (
                        f"Proszę jeszcze podać godzinę jazdy {day_text(wanted)}. "
                        f"Wystarczy powiedzieć na przykład {examples}."
                    )
                return {SAY: said, ALL_HOURS: all_hours(wanted, free)}
            if hour in free:
                if self._contact_known:
                    return hint(
                        "Ten termin jest wolny. Od razu użyj check_drive z tym samym imieniem i "
                        "numerem telefonu co poprzednio, chyba że klient poda inne."
                    )
                self._told_free = (car.id, wanted, hour)
                return {SAY: f"{sentence(term_text(wanted, hour))} jest wolne. {DATA_QUESTION}"}
            return self._other_times(car, wanted, hour, free)
        except DrivesUnavailable:
            return {SAY: DATABASE_ERROR}

    def find_soonest(self, car: Car) -> dict[str, Any]:
        """Pierwszy dzień z wolną godziną. Święta, niedziele i zajęte dni odpadają.

        „Zapisz” ma potem dotyczyć nowego terminu, więc stare podsumowanie jest odkładane.
        """
        self.set_aside()
        now = self._clock()
        day = next_open_day(now)
        try:
            free = self._free_hours(car, day)
        except DrivesUnavailable:
            return {SAY: DATABASE_ERROR}
        if not free:
            other = nearest_free_day(day, car.id, self._taken, now)
            if other is None:
                return {SAY: NO_FREE_HOURS}
            day, free = other, free_hours(other, car.id, self._taken, now)
            self.free[car.id, day] = frozenset(free)
        self.last_term = (car.id, day, None)
        proposed = propose_hours(self._in_part(free) or free)
        missing = self._nothing_in_part(free)
        missing = f"{sentence(missing)}. " if missing else ""
        example = "na przykład " if len(proposed) < len(free) else ""
        only = "tylko " if len(free) == 1 else ""
        question = "Czy pasuje?" if len(free) == 1 else "Która godzina Państwu pasuje?"
        return {
            SAY: f"Najbliższy wolny dzień to {day_name(day)}. {missing}Wolne jest {only}{example}o "
            f"{hours_text(proposed)}. {question}",
            ALL_HOURS: all_hours(day, free),
        }

    def _in_part(self, free: Sequence[int]) -> list[int]:
        """Wolne godziny z pory dnia, o którą prosił klient. Bez takiej prośby wszystkie."""
        part = self.part_of_day
        return [hour for hour in free if part is None or hour in part.hours]

    def _nothing_in_part(self, free: Sequence[int]) -> str:
        part = self.part_of_day
        return "" if part is None or self._in_part(free) else f"{part.value} nie ma wolnych godzin"

    def term_of_other_car(self, car: Car) -> tuple[date, int | None] | None:
        """Ostatni termin innego auta. Po podsumowaniu zmianę auta prowadzi `swap_car`."""
        if self._pending or self.last_term is None or self.last_term[0] == car.id:
            return None
        return self.last_term[1:]

    def swap_car(self, car: Car) -> str | None:
        """Wskazówka, gdy po podsumowaniu jazdy klient wybiera inne auto i nie podaje terminu."""
        pending = self._pending
        if pending is None or pending.car.id == car.id:
            return None
        return (
            f"Dane do jazdy autem {pending.car.name} czekają na zgodę. Gdy klient chce teraz "
            f"{car.name} zamiast niego, nie omawiaj auta i o nic nie pytaj, tylko od razu użyj "
            f"check_drive z car_id {car.id}, dniem {pending.details.day} i resztą danych bez "
            f"zmian: {_same_data(pending)}. W innym razie: "
        )

    def is_agreed(self, checked: tuple[Any, ...], said: Sequence[Said]) -> bool:
        """Czy klient zgodził się już na dokładnie te dane: auto, dzień, godzinę, imię i numer."""
        pending = self._pending
        if pending is None or self._rejected:
            return False
        car, day, hour, name, phone = checked
        try:
            same = parse_details(car.id, name, phone, self.with_right_year(day), hour)
        except ValueError:
            return False
        answer = CONSENT.read_answer(pending.data, said[pending.said_before :])
        return same == pending.details and answer is Answer.YES

    def check(
        self,
        car: Car,
        day: str,
        hour: int,
        name: str,
        phone: str,
        said_before: int,
        client_words: Sequence[str],
    ) -> dict[str, Any]:
        """Sprawdza komplet danych i układa podsumowanie. Wcześniejsza zgoda przestaje działać.

        Imię i numer muszą być w `client_words`, czyli w wypowiedziach klienta.
        """
        self._pending = None
        self._rejected = False
        self._waiting_for_day = False
        try:
            wanted = parse_term(self.with_right_year(day), hour)
        except ValueError as error:
            return hint(str(error))
        self.last_term = (car.id, wanted, hour)
        try:
            free = self._free_hours(car, wanted)
            if hour not in free:
                return self._other_times(car, wanted, hour, free)
        except DrivesUnavailable:
            return {SAY: DATABASE_ERROR}
        if missing := ask_for_missing(name, phone, client_words, DATA_QUESTION):
            return self._with_free_term(missing, car, wanted, hour)
        details = parse_details(car.id, name, phone, str(wanted), hour)
        self._pending = Pending(car, details, said_before)
        self._contact_known = True
        self.agreed.add((car.id, details.day, hour))
        return {SAY: self._pending.summary}

    def unheard_summary(self, said: Sequence[Said]) -> str | None:
        """Podsumowanie do powtórzenia, gdy klient przerwał je słowem „tak” lub „dobrze”."""
        pending = self._pending
        unheard = pending and CONSENT.is_unheard(pending.data, said, pending.said_before)
        return pending.summary if unheard else None

    def repeated(self, said: Sequence[Said]) -> str | None:
        """Dane jeszcze raz, gdy klient o nie prosi. Podsumowanie układa program, a nie model."""
        pending = self._pending
        if pending and not self._rejected and CONSENT.is_repeat_wanted(said):
            return pending.summary
        if self.can_say_saved and self._saved and self.last_term and said[-1:]:
            car_id, day, hour = self.last_term
            # Po zapisie klient mógł pytać o inny termin i wtedy „na kiedy” nie jest o tej jeździe.
            is_same = hour is not None and self._saved.car_id == car_id
            is_same = is_same and self._saved.term == sentence(term_text(day, hour))
            if is_same and said[-1].by_client and asks_term_again(said[-1].text):
                return f"Jazda zapisana: {self._saved.car}, {term_text(day, hour)}."
        return None

    def notice_refusal(self, said: Sequence[Said]) -> bool:
        """Czy klient właśnie odmówił po podsumowaniu. Wtedy dane znikają z ekranu."""
        pending = self._pending
        if pending and not self._rejected and said[-1:] and said[-1].by_client:
            answer = CONSENT.read_answer(pending.data, said[pending.said_before :])
            refuses = is_refusal(said[-1].text) and answer is Answer.CHANGE
            if refuses or gives_up(said[-1].text):
                self._rejected = True
                self._refused_at = len(said)
        # Biblioteka może przygotować odpowiedź na te same słowa dwa razy.
        return self._rejected and self._refused_at == len(said)

    def save(self, said: Sequence[Said]) -> dict[str, Any]:
        """Zapisuje jazdę tylko po wyraźnej zgodzie na pełne podsumowanie."""
        pending = self._pending
        if pending is None and self._waiting_for_day:
            return {SAY: TERM_QUESTION}
        if pending is None:
            return hint(
                "Nic nie czeka na zapis. Jeśli klient umawia nową jazdę lub coś zmienia przed "
                "zapisem, użyj check_drive. W innym razie wróć do ostatniego pytania i nie mów o "
                "zapisie. Nie mów, że coś zostało teraz zapisane."
            )
        answer = CONSENT.read_answer(pending.data, said[pending.said_before :])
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
                f"dokładnie pytaniem: „{CONSENT.question}”"
            )

        details = pending.details
        self._pending = None
        self._failed = True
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
        self._failed = False
        self._saved = DriveView(
            *("saved", drive.car_id, drive.car_name, sentence(term), drive.client_name)
        )
        return {SAY: saved_text(drive.car_name, term)}

    def _with_free_term(
        self, answer: dict[str, Any], car: Car, day: date, hour: int
    ) -> dict[str, Any]:
        """Klient mógł właśnie pytać o tę godzinę, więc najpierw słyszy, że jest wolna."""
        if self._told_free == (car.id, day, hour):
            return answer
        self._told_free = (car.id, day, hour)
        free = f"{sentence(term_text(day, hour))} jest wolne."
        if SAY in answer:
            return {SAY: f"{free} {answer[SAY]}"}
        return hint(f"Najpierw powiedz: „{free}” {answer[HINT]}")

    def with_right_year(self, day: str) -> str:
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
        self.free[car.id, day] = frozenset(free)
        return free

    def _lost_term(self, pending: Pending) -> dict[str, Any]:
        """Ktoś zajął termin między podsumowaniem a zapisem."""
        day, hour = pending.details.day, pending.details.hour
        self.agreed.discard((pending.car.id, day, hour))
        try:
            free = self._free_hours(pending.car, day)
        except DrivesUnavailable:
            return {SAY: DATABASE_ERROR}
        reason = "Jazda nie została zapisana, bo ten termin właśnie się zajął."
        return self._other_times(pending.car, day, hour, free, reason)

    def _other_times(
        self, car: Car, day: date, hour: int | None, free: Sequence[int], reason: str = ""
    ) -> dict[str, Any]:
        """Zdanie o tym, dlaczego termin odpada i co jest wolne w zamian."""
        now = self._clock()
        if hour is not None:
            self.asked_hours.add(hour)
        offered = free
        if free:
            closed = hour not in opening_hours(day)
            why = "salon nie prowadzi jazd" if closed else "termin jest już zajęty"
            reason = reason or f"O {hour}:00 {why}."
        else:
            problem = day_problem(day, now)
            why = DAY_PROBLEMS[problem] if problem else "{} to auto nie ma już wolnych godzin."
            first_open = next_open_day(now)
            is_too_soon = not reason and problem is DayProblem.TOO_SOON
            named = _first_day_text(first_open, now) if is_too_soon else sentence(day_text(day))
            reason = reason or why.format(named)
            other = nearest_free_day(day, car.id, self._taken, now)
            if other is None:
                return {SAY: f"{reason} {NO_FREE_HOURS}"}
            day, free = other, free_hours(other, car.id, self._taken, now)
            self.free[car.id, day] = frozenset(free)
            offered = (self._in_part(free) if hour is None else ()) or free
            if is_too_soon and day == first_open and named != TOMORROW:
                # Ten dzień padł już w zdaniu wyżej.
                hours = hours_text(propose_hours(offered, hour))
                fits = "Czy pasuje?" if len(free) == 1 else "Czy któraś pasuje?"
                return {
                    SAY: f"{reason} Wolne jest wtedy o {hours}. {fits}",
                    ALL_HOURS: all_hours(day, free),
                }
        proposed = f"{day_text(day)} o {hours_text(propose_hours(offered, hour))}"
        if len(free) == 1:
            nearest = f"Najbliższa wolna godzina jest {proposed}. Czy pasuje?"
        else:
            nearest = f"Najbliższe wolne godziny są {proposed}. Czy któraś pasuje?"
        return {SAY: f"{reason} {nearest}", ALL_HOURS: all_hours(day, free)}


def _first_day_text(day: date, now: datetime) -> str:
    """„Jutro”, a gdy salon jest jutro zamknięty, najbliższy otwarty dzień."""
    if day == bookable_range(now)[0]:
        return TOMORROW
    return day_text(day).partition(" ")[2]


def _same_data(pending: Pending) -> str:
    details = pending.details
    return f"godzina {details.hour}, imię {details.name}, numer {details.phone}"


def agrees_without_data(said: Sequence[Said]) -> bool:
    """Czy na pytanie o imię i numer klient odpowiada samą zgodą, np. „Tak, zapisujcie”."""
    if len(said) < 2 or not said[-1].by_client or said[-2].by_client:
        return False
    answer = said[-1].text
    agrees = CONSENT.is_yes(answer) or CONSENT.is_short_yes(answer)
    return agrees and said[-2].text.strip().endswith(DATA_QUESTION)


def all_hours(day: date, hours: Sequence[int]) -> str:
    """Pełna lista dla modelu AI, bo na głos padają najwyżej trzy godziny."""
    return f"{day_text(day)}: {hours_text(hours)}"


def sentence(text: str) -> str:
    return text[0].upper() + text[1:]
