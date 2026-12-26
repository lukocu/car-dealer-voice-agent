"""Zapis i odczyt polskich dat i godzin. Napisy mają cyfry, a wymowę ustala `speech.py`."""

import re
import unicodedata
from collections.abc import Sequence
from datetime import date, timedelta

MONTHS = (
    *("stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca"),
    *("lipca", "sierpnia", "września", "października", "listopada", "grudnia"),
)
WEEKDAYS = ("poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela")
ON_WEEKDAY = (
    *("w poniedziałek", "we wtorek", "w środę", "w czwartek", "w piątek", "w sobotę"),
    "w niedzielę",
)
# Początki słów po `fold`, wspólne dla wszystkich przypadków.
WEEKDAY_STEMS = (
    *("poniedzial", "wtor", "srod", "czwart(?:ek|k)", "piat(?:ek|k)", "sobot", "niedziel"),
)

# Liczebniki porządkowe bez końcówki: „piąt” + „ego” i „piąt” + „ej”.
ORDINALS = (
    *("zerow", "pierwsz", "drug", "trzeci", "czwart", "piąt", "szóst", "siódm", "ósm"),
    *("dziewiąt", "dziesiąt", "jedenast", "dwunast", "trzynast", "czternast", "piętnast"),
    *("szesnast", "siedemnast", "osiemnast", "dziewiętnast", "dwudziest"),
)


def fold(text: str) -> str:
    """Małe litery bez polskich znaków. Długość się nie zmienia, więc pozycje pasują."""
    letters = (unicodedata.normalize("NFD", letter)[0].lower()[0] for letter in text)
    return "".join(letters).replace("ł", "l")


def ordinal(number: int, ending: str) -> str:
    """Liczebnik od 0 do 31 z końcówką „ego”, „ej”, „a” albo „ą”."""
    if number > 20 and number % 10:
        tens = "dwudziest" if number < 30 else "trzydziest"
        return f"{tens}{ending} {ordinal(number % 10, ending)}"
    if number == 30:
        return f"trzydziest{ending}"
    stem = ORDINALS[number]
    return stem + ("i" if stem == "drug" and ending.startswith("e") else "") + ending


def day_text(day: date) -> str:
    """Np. „w poniedziałek 5 stycznia”."""
    return f"{ON_WEEKDAY[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


def term_text(day: date, hour: int) -> str:
    """Np. „w poniedziałek 5 stycznia o 10:00”."""
    return f"{day_text(day)} o {hour}:00"


def hours_text(hours: Sequence[int]) -> str:
    """Np. „9:00, 13:00 i 16:00”."""
    *first, last = (f"{hour}:00" for hour in hours)
    return f"{', '.join(first)} i {last}" if first else last


# --- Odczyt ---

DAY_WORDS = {fold(ordinal(number, "ego")): number for number in range(1, 32)}
MONTH_NUMBERS = {fold(month): number for number, month in enumerate(MONTHS, 1)}
DATE = re.compile(
    r"(?<![\w:])(?P<day>\d{1,2}|"
    + "|".join(sorted(DAY_WORDS, key=len, reverse=True))
    + rf")\.?\s+(?P<month>{'|'.join(MONTH_NUMBERS)})(?!\w)(?:\s+(?P<year>20\d\d)(?!\d))?"
)
ISO_DATE = re.compile(r"(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)")
RELATIVE = re.compile(r"(?<!\w)(pojutrz\w*|jutr\w*)")

HOUR_WORDS = {
    fold(ordinal(number, ending)): number for number in range(7, 21) for ending in ("ej", "a", "ą")
}
CLOCK = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")
HOUR = rf"(?:\d{{1,2}}(?:[:.][0-5]\d)?(?![\d:])|(?:{'|'.join(HOUR_WORDS)})(?!\w))"
# To liczba czegoś, a nie godzina, np. „o 10 koni”.
NOT_HOUR = (
    r"(?!\s*(?:[.,]\d|\d|zl|tys|%|proc|kilo|km|kon|aut|sam|lat|rok|dni|minut|miesi|osob|cyfr|"
    + "|".join(MONTH_NUMBERS)
    + "))"
)
AFTER_PREPOSITION = re.compile(
    rf"(?<!\w)(?:o|godz(?:\.|\w*)(?:\s+(?:to|sa|na\s+przyklad|np\.?|woln\w*))*:?)\s+({HOUR}{NOT_HOUR}(?:(?:,|\s+(?:i|lub|albo|oraz|a|czy))"
    rf"(?:\s+o)?\s+{HOUR}{NOT_HOUR})*)"
)
ABOUT_HOURS = re.compile(r"(?<!\w)(?:godzin|woln|zajet)")
HOUR_RANGE = re.compile(
    rf"(?<!\w)(?:od|miedzy|pomiedzy)\s+({HOUR})\s+(?:do|a)\s+({HOUR}){NOT_HOUR}"
)


def read_hour(text: str) -> tuple[int, int]:
    """Godzina i minuty z „10”, „10:30” albo „dziesiatej”."""
    if text in HOUR_WORDS:
        return HOUR_WORDS[text], 0
    hour, _, minutes = text.replace(".", ":").partition(":")
    return int(hour), int(minutes or 0)


def find_hours(folded: str) -> set[tuple[int, int]]:
    """Godziny, o których mówi zdanie po `fold`."""
    found = {(int(hour), int(minutes)) for hour, minutes in CLOCK.findall(folded)}
    for listed in AFTER_PREPOSITION.findall(folded):
        found |= {read_hour(hour) for hour in re.findall(HOUR, listed)}
    if ABOUT_HOURS.search(folded):
        # „Wolna jest dziewiąta i jedenasta” nie ma przyimka przed godziną.
        found |= {
            (HOUR_WORDS[word], 0) for word in re.findall(r"\w+", folded) if word in HOUR_WORDS
        }
    return {(hour, minutes) for hour, minutes in found if hour < 24}


def find_dates(folded: str, today: date) -> list[date | None]:
    """Daty ze zdania po `fold`. None to dzień, którego nie ma w kalendarzu, np. 31 lutego."""
    found: list[date | None] = []
    for match in DATE.finditer(folded):
        day = DAY_WORDS.get(match["day"]) or int(match["day"])
        years = [int(match["year"])] if match["year"] else [today.year + n for n in (-1, 0, 1)]
        possible = [made for year in years if (made := make_date(year, match["month"], day))]
        found.append(min(possible, key=lambda made: abs(made - today), default=None))
    for year, month, day in ISO_DATE.findall(folded):
        try:
            found.append(date(int(year), int(month), int(day)))
        except ValueError:
            found.append(None)
    for word in RELATIVE.findall(folded):
        found.append(today + timedelta(days=2 if word.startswith("po") else 1))
    return found


def make_date(year: int, month: str, day: int) -> date | None:
    try:
        return date(year, MONTH_NUMBERS[month], day)
    except ValueError:
        return None


def find_weekdays(folded: str) -> list[int]:
    """Dni tygodnia w kolejności ze zdania. 0 to poniedziałek."""
    found = [
        (match.start(), number)
        for number, stem in enumerate(WEEKDAY_STEMS)
        for match in re.finditer(rf"(?<!\w){stem}", folded)
    ]
    return [number for _, number in sorted(found)]
