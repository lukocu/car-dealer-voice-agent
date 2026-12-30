"""Kiedy można umówić jazdę próbną. Bieżący czas i zajęte terminy przychodzą z zewnątrz."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import Enum
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Europe/Warsaw")
DAYS_AHEAD = 14
DRIVES_AT_ONCE = 2
MAX_PROPOSALS = 3

# Jazda trwa godzinę, więc ostatnia zaczyna się godzinę przed zamknięciem salonu.
WEEKDAY_HOURS = range(9, 17)
SATURDAY_HOURS = range(9, 13)
SATURDAY, SUNDAY = 5, 6

FIXED_HOLIDAYS = {
    "Nowy Rok": (1, 1),
    "Trzech Króli": (1, 6),
    "Święto Pracy": (5, 1),
    "Święto Konstytucji": (5, 3),
    "Wniebowzięcie": (8, 15),
    "Wszystkich Świętych": (11, 1),
    "Święto Niepodległości": (11, 11),
    "Wigilia": (12, 24),
    "Boże Narodzenie": (12, 25),
    "drugi dzień Bożego Narodzenia": (12, 26),
}
# Dni od Wielkanocy.
EASTER_OFFSETS = {
    "Wielkanoc": 0,
    "Poniedziałek Wielkanocny": 1,
    "Zielone Świątki": 49,
    "Boże Ciało": 60,
}


class DayProblem(Enum):
    """Dlaczego danego dnia nie ma jazd."""

    TOO_SOON = "too_soon"
    TOO_LATE = "too_late"
    SUNDAY = "sunday"
    HOLIDAY = "holiday"


class MoveProblem(Enum):
    """Dlaczego jazda nie może przejść na termin wybrany przez pracownika."""

    PAST = "past"
    NOT_FULL_HOUR = "not_full_hour"
    CLOSED = "closed"
    ALL_DAY = "all_day"
    CAR_BUSY = "car_busy"
    CLIENT_BUSY = "client_busy"
    FULL = "full"


@dataclass(frozen=True)
class TakenSlot:
    car_id: int
    starts_at: datetime


def easter(year: int) -> date:
    """Niedziela wielkanocna w kalendarzu gregoriańskim (algorytm Meeusa)."""
    a, b, c = year % 19, year // 100, year % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(year, f // 31, f % 31 + 1)


def is_holiday(day: date) -> bool:
    if (day.month, day.day) in FIXED_HOLIDAYS.values():
        return True
    return (day - easter(day.year)).days in EASTER_OFFSETS.values()


def next_holiday(name: str, today: date) -> date:
    """Najbliższe takie święto po dzisiejszym dniu."""

    def in_year(year: int) -> date:
        if name in FIXED_HOLIDAYS:
            return date(year, *FIXED_HOLIDAYS[name])
        return easter(year) + timedelta(days=EASTER_OFFSETS[name])

    this_year = in_year(today.year)
    return this_year if this_year > today else in_year(today.year + 1)


def bookable_range(now: datetime) -> tuple[date, date]:
    """Pierwszy i ostatni dzień, na który można się umówić."""
    today = now.astimezone(TIMEZONE).date()
    return today + timedelta(days=1), today + timedelta(days=DAYS_AHEAD)


def day_problem(day: date, now: datetime) -> DayProblem | None:
    first, last = bookable_range(now)
    if day < first:
        return DayProblem.TOO_SOON
    if day > last:
        return DayProblem.TOO_LATE
    if is_holiday(day):
        return DayProblem.HOLIDAY
    if day.weekday() == SUNDAY:
        return DayProblem.SUNDAY
    return None


def opening_hours(day: date) -> range:
    """Godziny, o których tego dnia zaczynają się jazdy."""
    if day.weekday() == SUNDAY or is_holiday(day):
        return range(0)
    return SATURDAY_HOURS if day.weekday() == SATURDAY else WEEKDAY_HOURS


def next_open_day(now: datetime) -> date:
    """Pierwszy dzień od jutra, w którym salon jest otwarty."""
    day = bookable_range(now)[0]
    while not opening_hours(day):
        day += timedelta(days=1)
    return day


def slot_start(day: date, hour: int) -> datetime:
    return datetime.combine(day, time(hour), TIMEZONE)


def move_problem(starts_at: datetime, now: datetime) -> MoveProblem | None:
    """Pracownik może wybrać też dzisiejszy termin i dalszy niż 14 dni."""
    local = starts_at.astimezone(TIMEZONE)
    if starts_at <= now:
        return MoveProblem.PAST
    if local != slot_start(local.date(), local.hour):
        return MoveProblem.NOT_FULL_HOUR
    if local.hour not in opening_hours(local.date()):
        return MoveProblem.CLOSED
    return None


def free_hours(day: date, car_id: int, taken: Collection[TakenSlot], now: datetime) -> list[int]:
    """Godziny, o których salon ma miejsce, a to auto jest wolne."""
    if day_problem(day, now):
        return []
    free = []
    for hour in opening_hours(day):
        start = slot_start(day, hour)
        cars = [slot.car_id for slot in taken if slot.starts_at == start]
        if len(cars) < DRIVES_AT_ONCE and car_id not in cars:
            free.append(hour)
    return free


def propose_hours(free: Sequence[int], wanted: int | None = None) -> list[int]:
    """Do trzech godzin: najbliższe wybranej albo pierwsza, środkowa i ostatnia."""
    if len(free) <= MAX_PROPOSALS:
        return list(free)
    if wanted is None:
        return [free[0], free[len(free) // 2], free[-1]]
    return sorted(sorted(free, key=lambda hour: abs(hour - wanted))[:MAX_PROPOSALS])


def nearest_free_day(
    day: date, car_id: int, taken: Collection[TakenSlot], now: datetime
) -> date | None:
    """Dzień z wolną godziną najbliżej wybranego. Przy równej odległości późniejszy."""
    first, last = bookable_range(now)
    days = [first + timedelta(days=number) for number in range((last - first).days + 1)]
    free = [other for other in days if other != day and free_hours(other, car_id, taken, now)]
    return min(free, key=lambda other: (abs(other - day), day - other), default=None)
