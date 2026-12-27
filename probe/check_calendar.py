"""Sprawdza prawdziwy kalendarz na własnym wpisie: uv run python -m probe.check_calendar"""

import sys
from collections.abc import Callable
from datetime import datetime, timedelta

from app.calendar_rules import TIMEZONE
from app.google_calendar import (
    CalendarUnavailable,
    EventChanged,
    GoogleCalendar,
    new_event_id,
    open_calendar,
)
from voice_agent.config import ConfigError, load_calendar_settings

TITLE = "Próba programu"
DESCRIPTION = "Zmyślony wpis, zaraz zniknie"


class Trial:
    """Jeden zmyślony wpis i kolejne kroki na nim. Innych wpisów nie zmienia."""

    def __init__(self, calendar: GoogleCalendar) -> None:
        self.calendar = calendar
        self.id = new_event_id()
        tomorrow = datetime.now(TIMEZONE) + timedelta(days=1)
        self.starts_at = tomorrow.replace(hour=10, minute=0, second=0, microsecond=0)
        self.later = self.starts_at + timedelta(hours=2)
        self.first = None

    def add(self) -> bool:
        self.calendar.add(self.id, TITLE, DESCRIPTION, self.starts_at)
        return True

    def read(self) -> bool:
        self.first = self.calendar.find(self.id)
        return self._is_at(self.starts_at) and self._text() == (TITLE, DESCRIPTION)

    def move(self) -> bool:
        self.calendar.move(self.first, self.later)
        return self._is_at(self.later)

    def reject_old_version(self) -> bool:
        try:
            self.calendar.move(self.first, self.starts_at)
        except EventChanged:
            return self._is_at(self.later)
        return False

    def delete(self) -> bool:
        self.calendar.delete(self.id)
        event = self.calendar.all().get(self.id)
        return event is not None and event.deleted

    def delete_again(self) -> bool:
        self.calendar.delete(self.id)
        return True

    def erase(self) -> bool:
        self.calendar.erase(self.id)
        event = self.calendar.find(self.id)
        text = " ".join(self._text())
        return event is not None and event.deleted and not (TITLE in text or DESCRIPTION in text)

    def _is_at(self, starts_at: datetime) -> bool:
        event = self.calendar.find(self.id)
        return event is not None and not event.deleted and event.starts_at == starts_at

    def _text(self) -> tuple[str, str]:
        # Program nie czyta treści wpisów, więc klient nie ma do tego osobnej funkcji.
        event = self.calendar._ask("GET", self.calendar._address(self.id)).json()
        return event.get("summary", ""), event.get("description", "")


def check(name: str, step: Callable[[], bool]) -> bool:
    try:
        passed, reason = step(), "inny wynik niż oczekiwany"
    except CalendarUnavailable as error:
        passed, reason = False, str(error)
    except EventChanged:
        passed, reason = False, "wpis zmienił się w trakcie próby"
    print(f"OK    {name}" if passed else f"BŁĄD  {name}: {reason}")
    return passed


def main(calendar: GoogleCalendar) -> int:
    trial = Trial(calendar)
    steps = (
        ("Dodanie wpisu", trial.add),
        ("Ponowne dodanie nie tworzy drugiego", trial.add),
        ("Odczyt wpisu", trial.read),
        ("Przeniesienie", trial.move),
        ("Odrzucenie zmiany na podstawie starego odczytu", trial.reject_old_version),
        ("Usunięcie i stan w koszu", trial.delete),
        ("Ponowne usunięcie", trial.delete_again),
        ("Wyczyszczenie treści wpisu z kosza", trial.erase),
    )
    try:
        # Każdy krok zakłada udany poprzedni, więc pierwszy błąd kończy próbę.
        passed = all(check(name, step) for name, step in steps)
    finally:
        cleaned = check("Sprzątanie", trial.delete_again)
    return 0 if passed and cleaned else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        opened = open_calendar(load_calendar_settings())
    except ConfigError as error:
        print(f"BŁĄD  Ustawienia: {error}")
        sys.exit(1)
    sys.exit(main(opened))
