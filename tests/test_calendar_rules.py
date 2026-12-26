from datetime import UTC, date, datetime, timedelta

import pytest

from app.calendar_rules import (
    TIMEZONE,
    DayProblem,
    TakenSlot,
    day_problem,
    easter,
    free_hours,
    is_holiday,
    nearest_free_day,
    opening_hours,
    propose_hours,
    slot_start,
)

CAR, OTHER, THIRD = 1, 2, 3
# Poniedziałek bez świąt w pobliżu.
MONDAY = date(2026, 9, 7)
NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)


def days_from(day, count):
    return day + timedelta(days=count)


def taken(day, *slots):
    return [TakenSlot(car_id, slot_start(day, hour)) for car_id, hour in slots]


def full(day):
    return taken(day, *[(car, hour) for hour in opening_hours(day) for car in (OTHER, THIRD)])


@pytest.mark.parametrize(
    ("count", "problem"),
    [
        (-1, DayProblem.TOO_SOON),
        (0, DayProblem.TOO_SOON),
        (1, None),
        (6, DayProblem.SUNDAY),
        (14, None),
        (15, DayProblem.TOO_LATE),
    ],
)
def test_drives_are_from_tomorrow_to_fourteenth_day(count, problem):
    assert day_problem(days_from(MONDAY, count), NOW) is problem


def test_today_is_counted_in_poland():
    # 23:30 czasu uniwersalnego to w Polsce już wtorek.
    late = datetime(2026, 9, 7, 23, 30, tzinfo=UTC)

    assert day_problem(days_from(MONDAY, 1), late) is DayProblem.TOO_SOON
    assert day_problem(days_from(MONDAY, 15), late) is None


@pytest.mark.parametrize(
    ("day", "first", "last"),
    [(date(2026, 9, 8), 9, 16), (date(2026, 9, 11), 9, 16), (date(2026, 9, 12), 9, 12)],
)
def test_last_drive_ends_when_salon_closes(day, first, last):
    hours = free_hours(day, CAR, [], NOW)

    assert (hours[0], hours[-1]) == (first, last)
    assert hours == list(range(first, last + 1))


def test_saturday_at_twelve_is_open_and_at_thirteen_is_not():
    hours = free_hours(date(2026, 9, 12), CAR, [], NOW)

    assert 12 in hours
    assert 13 not in hours


@pytest.mark.parametrize(
    "day",
    [
        date(2026, 12, 24),
        date(2026, 12, 25),
        date(2026, 12, 26),
        date(2027, 1, 1),
        date(2027, 1, 6),
        date(2027, 3, 28),
        date(2027, 3, 29),
        date(2027, 5, 1),
        date(2027, 5, 3),
        date(2027, 5, 16),
        date(2026, 6, 4),
        date(2027, 5, 27),
        date(2026, 8, 15),
        date(2026, 11, 1),
        date(2026, 11, 11),
    ],
)
def test_public_holidays_are_closed(day):
    now = datetime(day.year, day.month, day.day, tzinfo=TIMEZONE) - timedelta(days=3)

    assert is_holiday(day)
    assert day_problem(day, now) is DayProblem.HOLIDAY
    assert free_hours(day, CAR, [], now) == []


@pytest.mark.parametrize("day", [date(2026, 12, 23), date(2026, 12, 31), date(2027, 1, 7)])
def test_days_next_to_holidays_are_open(day):
    assert not is_holiday(day)


@pytest.mark.parametrize(
    "day",
    [
        date(2024, 3, 31),
        date(2025, 4, 20),
        date(2026, 4, 5),
        date(2027, 3, 28),
        date(2028, 4, 16),
        date(2038, 4, 25),
        date(2049, 4, 18),
        date(2076, 4, 19),
    ],
)
def test_easter(day):
    assert easter(day.year) == day


def test_hour_stays_the_same_after_clock_change():
    # Zegary zmieniają się w nocy z soboty na niedzielę 25 października 2026.
    friday, monday = date(2026, 10, 23), date(2026, 10, 26)

    assert slot_start(friday, 9).astimezone(UTC).hour == 7
    assert slot_start(monday, 9).astimezone(UTC).hour == 8
    # Baza może zwrócić ten sam termin w innej strefie.
    in_utc = TakenSlot(CAR, slot_start(monday, 9).astimezone(UTC))
    now = datetime(2026, 10, 20, 12, tzinfo=TIMEZONE)
    assert free_hours(monday, CAR, [in_utc], now)[0] == 10


def test_hour_is_free_until_second_drive_and_only_for_another_car():
    day = days_from(MONDAY, 1)
    slots = taken(day, (CAR, 9), (OTHER, 10), (OTHER, 11), (THIRD, 11))

    assert free_hours(day, CAR, slots, NOW) == [10, 12, 13, 14, 15, 16]


@pytest.mark.parametrize(
    ("free", "wanted", "proposed"),
    [
        (range(9, 17), None, [9, 13, 16]),
        (range(9, 13), None, [9, 11, 12]),
        ([10, 15], None, [10, 15]),
        ([], None, []),
        ([9, 10, 12, 13, 14], 11, [9, 10, 12]),
        ([9, 10, 11, 12, 13, 14, 15], 16, [13, 14, 15]),
        ([9, 15], 10, [9, 15]),
    ],
)
def test_up_to_three_hours_are_proposed(free, wanted, proposed):
    assert propose_hours(free, wanted) == proposed


@pytest.mark.parametrize(
    ("count", "nearest"),
    [(6, 7), (0, 1), (-30, 1), (15, 14), (60, 14)],
)
def test_nearest_day_with_free_hour(count, nearest):
    assert nearest_free_day(days_from(MONDAY, count), CAR, [], NOW) == days_from(MONDAY, nearest)


def test_nearest_day_skips_full_days():
    tuesday, wednesday = days_from(MONDAY, 1), days_from(MONDAY, 2)

    day = nearest_free_day(tuesday, CAR, full(tuesday) + full(wednesday), NOW)

    assert day == days_from(MONDAY, 3)


def test_no_day_when_everything_is_taken():
    slots = [slot for count in range(1, 15) for slot in full(days_from(MONDAY, count))]

    assert nearest_free_day(days_from(MONDAY, 1), CAR, slots, NOW) is None
