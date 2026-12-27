"""Sprawdzanie danych podanych przez klienta. Terminy zna `app/calendar_rules.py`."""

import re
from dataclasses import dataclass, field
from datetime import date

MAX_NAME_LENGTH = 60
# Model AI potrafi wpisać to w miejsce danych, których klient jeszcze nie podał.
MISSING_NAME = "Brakuje imienia. Zapytaj o imię."
NOT_A_NAME = re.compile(
    r"(?i)nieznan\w*|nie\s?podan\w*|brak\b.*|klient\w*|anonim\w*|imię|unknown|n/a|\W+"
)


@dataclass(frozen=True)
class TrialDetails:
    car_id: int
    name: str = field(repr=False)
    phone: str = field(repr=False)
    day: date
    hour: int


def parse_name(name: str) -> str:
    name = " ".join(name.split())
    if not name or NOT_A_NAME.fullmatch(name):
        raise ValueError(MISSING_NAME)
    if len(name) > MAX_NAME_LENGTH or any(character.isdigit() for character in name):
        raise ValueError("To nie wygląda na imię. Zapytaj o samo imię.")
    return name


def phone_digits(phone: str) -> str:
    """Same cyfry, bez polskiego numeru kierunkowego."""
    digits = re.sub(r"[^0-9]", "", phone)
    return digits[2:] if len(digits) == 11 and digits.startswith("48") else digits


def parse_phone(phone: str) -> str:
    digits = phone_digits(phone)
    if len(digits) != 9:
        raise ValueError("Numer telefonu musi mieć dziewięć cyfr. Poproś o cały numer.")
    # „000 000 000” to zastępstwo wymyślone przez model AI, a nie numer.
    if len(set(digits)) == 1:
        raise ValueError("To nie jest numer od klienta. Poproś o numer telefonu.")
    return digits


def person_data(name: str, phone: str) -> str:
    """Koniec podsumowania. Numer jest w trójkach, bo tak agent go czyta."""
    return f"imię {name}, numer telefonu {phone[:3]} {phone[3:6]} {phone[6:]}."


def parse_day(day: str) -> date:
    try:
        return date.fromisoformat(day)
    except ValueError:
        raise ValueError("Nieprawidłowy dzień. Dopytaj, który dzień pasuje.") from None


def parse_term(day: str, hour: int) -> date:
    """Sprawdza dzień i godzinę. Komunikaty błędów czyta model AI."""
    parsed_day = parse_day(day)
    if not 0 <= hour <= 23:
        raise ValueError("Nieprawidłowa godzina. Dopytaj, która godzina pasuje.")
    return parsed_day


def parse_details(car_id: int, name: str, phone: str, day: str, hour: int) -> TrialDetails:
    """Sprawdza dane przed podsumowaniem."""
    parsed_day = parse_term(day, hour)
    return TrialDetails(car_id, parse_name(name), parse_phone(phone), parsed_day, hour)
