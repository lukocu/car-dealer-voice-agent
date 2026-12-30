"""Gdy klient prosi o porę dnia, program proponuje tylko pasujące godziny."""

from datetime import date, datetime

import pytest

from app.calendar_rules import TIMEZONE, slot_start
from app.cars import Car
from app.drives import Drive
from probe.memory_drives import MemoryDrives
from tests.test_agent import one_car_agent, talk, tool_call_chunk
from voice_agent.booking import ALL_HOURS, Booking
from voice_agent.calendar_text import PartOfDay, read_part_of_day
from voice_agent.consent import SAY

# Sobota. Salon jest otwarty od poniedziałku 4 stycznia, a w środę 6 stycznia jest święto.
NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
MONDAY = date(2027, 1, 4)
SEARCH = tool_call_chunk("search_cars", brands=["Kia"])
MORNING, AFTERNOON, LATE = PartOfDay


@pytest.fixture
def cars(sample_cars) -> list[Car]:
    return [Car(**car) for car in sample_cars]


def booking_for(part, *taken):
    drives = [Drive(9, 1, "Inne", slot_start(*slot), "Ola", "500000000") for slot in taken]
    booking = Booking(MemoryDrives(drives), lambda: NOW)
    booking.part_of_day = part
    return booking


@pytest.mark.parametrize(
    ("texts", "part"),
    [
        (["W piątek po południu."], AFTERNOON),
        (["Popołudnie by mi pasowało."], AFTERNOON),
        (["Jutro rano, jeśli można."], MORNING),
        (["Najlepiej do południa."], MORNING),
        (["We wtorek z samego rana."], MORNING),
        (["Bladym świtem."], MORNING),
        (["W piątek przed południem."], MORNING),
        (["Wieczorem."], LATE),
        (["Mogę dopiero po pracy."], LATE),
        (["Późnym popołudniem."], LATE),
        # Ostatnia prośba wygrywa, a rozmowa o czym innym jej nie zmienia.
        (["Po południu.", "A ile ma koni?"], AFTERNOON),
        (["Po południu.", "Jednak rano."], MORNING),
        (["Rano pracuję, może po południu?"], AFTERNOON),
        (["Nie po południu, tylko rano."], MORNING),
        (["Rano nie mogę, wolę popołudnie."], AFTERNOON),
        # Pora odrzucona, dowolna albo kilka naraz.
        (["Rano pracuję."], None),
        (["Po południu.", "Po południu jednak nie mogę."], None),
        (["Rano albo po południu."], None),
        (["Po południu.", "Godzina jest mi obojętna."], None),
        (["Po południu.", "A są inne godziny?"], None),
        # To nie jest prośba o porę jazdy.
        (["Oddzwońcie po południu."], None),
        (["Dzień dobry, szukam Kii."], None),
        (["W piątek w południe."], None),
        ([], None),
    ],
)
def test_part_of_day_comes_from_the_client(texts, part):
    assert read_part_of_day(texts) is part


@pytest.mark.parametrize(
    ("part", "hours"),
    [
        (None, "9:00, 13:00 i 16:00"),
        (MORNING, "9:00, 10:00 i 11:00"),
        (AFTERNOON, "13:00, 15:00 i 16:00"),
        (LATE, "15:00 i 16:00"),
    ],
)
def test_only_hours_of_that_part_are_proposed(cars, part, hours):
    answer = booking_for(part).find_times(cars[0], "2027-01-04", None)

    assert answer[SAY] == (
        f"W poniedziałek 4 stycznia jest wolne na przykład o {hours}. Która godzina Państwu pasuje?"
    )
    # Pełna lista zostaje, bo klient może zapytać o inną godzinę.
    assert answer[ALL_HOURS] == booking_for(None).find_times(cars[0], "2027-01-04", None)[ALL_HOURS]
    soonest = booking_for(part).find_soonest(cars[0])[SAY]
    assert f"poniedziałek 4 stycznia. Wolne jest na przykład o {hours}." in soonest


def test_no_free_hour_in_that_part_is_said_openly(cars):
    # W sobotę salon działa do 13:00.
    assert booking_for(AFTERNOON).find_times(cars[0], "2027-01-09", None)[SAY] == (
        "W sobotę 9 stycznia po południu nie ma wolnych godzin. Wolne jest na przykład o "
        "9:00, 11:00 i 12:00. Która godzina Państwu pasuje?"
    )
    taken = [(MONDAY, hour) for hour in range(13, 17)]
    assert booking_for(AFTERNOON, *taken).find_soonest(cars[0])[SAY] == (
        "Najbliższy wolny dzień to poniedziałek 4 stycznia. Po południu nie ma wolnych godzin. "
        "Wolne jest na przykład o 9:00, 11:00 i 12:00. Która godzina Państwu pasuje?"
    )


def test_part_of_day_is_kept_when_the_day_is_closed(cars):
    said = booking_for(AFTERNOON).find_times(cars[0], "2027-01-06", None)[SAY]
    assert "7 stycznia o 13:00, 15:00 i 16:00" in said


def test_exact_hour_wins_over_the_part_of_day(cars):
    answer = booking_for(AFTERNOON).find_times(cars[0], "2027-01-04", 10)
    assert "o 10:00 jest wolne" in answer[SAY]
    taken = booking_for(AFTERNOON, (MONDAY, 10)).find_times(cars[0], "2027-01-04", 10)
    assert "o 9:00, 11:00 i 12:00" in taken[SAY]


def test_client_asks_for_the_afternoon_together_with_the_car(monkeypatch, cars):
    (reply,) = talk(
        monkeypatch,
        one_car_agent(cars),
        ("Umówmy jazdę Kią w poniedziałek po południu.", SEARCH),
    )
    assert "o 13:00, 15:00 i 16:00" in reply
    assert "9:00" not in reply


def test_day_given_later_keeps_the_afternoon(monkeypatch, cars):
    times = tool_call_chunk("find_drive_times", car_id=1, day="2027-01-05")
    replies = talk(
        monkeypatch,
        one_car_agent(cars),
        ("Umówmy jazdę Kią w poniedziałek po południu.", SEARCH),
        ("A we wtorek?", times),
        ("Jednak rano we wtorek.", times),
    )
    assert "5 stycznia jest wolne na przykład o 13:00, 15:00 i 16:00" in replies[1]
    assert "5 stycznia jest wolne na przykład o 9:00, 10:00 i 11:00" in replies[2]
