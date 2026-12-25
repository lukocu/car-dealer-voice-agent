"""Sprawdzanie danych jazdy próbnej. Agent użyje go dopiero przy umawianiu jazd (S-04)."""

import re
from dataclasses import dataclass
from datetime import date, datetime

from voice_agent.services import CAR_NAMES

OTHER_CAR = "inne auto"


@dataclass(frozen=True)
class TrialDetails:
    car: str
    name: str
    phone: str
    day: str
    time: str


def parse_details(
    car: str, name: str, phone: str, day: str, time: str, now: datetime
) -> TrialDetails:
    """Sprawdza dane przed zapisem. Komunikaty błędów czyta model AI."""
    if car not in (*CAR_NAMES, OTHER_CAR):
        raise ValueError("Auto spoza listy. Dopytaj o markę i model.")
    if not name.strip():
        raise ValueError("Brakuje imienia. Zapytaj o imię.")
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 11 and digits.startswith("48"):
        digits = digits[2:]
    if len(digits) != 9:
        raise ValueError("Numer telefonu musi mieć dziewięć cyfr. Poproś o cały numer.")
    try:
        parsed_day = date.fromisoformat(day)
        parsed_time = datetime.strptime(time, "%H:%M").time()
    except ValueError:
        raise ValueError("Nieprawidłowy dzień lub godzina. Dopytaj o termin.") from None
    if parsed_day < now.date():
        raise ValueError("Ten dzień już minął. Poproś o inny termin.")
    if datetime.combine(parsed_day, parsed_time) <= now:
        raise ValueError("Ta godzina już minęła. Poproś o późniejszą godzinę lub inny dzień.")
    return TrialDetails(
        car=car,
        name=name.strip(),
        phone=digits,
        day=parsed_day.isoformat(),
        time=parsed_time.strftime("%H:%M"),
    )
