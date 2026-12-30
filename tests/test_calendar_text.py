from datetime import date

import pytest

from app.calendar_rules import EASTER_OFFSETS, FIXED_HOLIDAYS, is_holiday, next_holiday
from voice_agent.calendar_text import HOLIDAY_NAMES, find_client_term, find_dates, fold

SATURDAY = date(2027, 1, 2)


@pytest.mark.parametrize(
    ("says", "day", "hour"),
    [
        ("Jazda w Trzech Króli", (2027, 1, 6), None),
        ("Szóstego stycznia, w święto Trzech Króli, o 11:00", (2027, 1, 6), 11),
        ("W Wielkanoc", (2027, 3, 28), None),
        ("W Poniedziałek Wielkanocny", (2027, 3, 29), None),
        ("W lany poniedziałek", (2027, 3, 29), None),
        ("W Boże Ciało", (2027, 5, 27), None),
        ("Trzeciego maja o dziewiątej", (2027, 5, 3), 9),
        ("W Wigilię", (2027, 12, 24), None),
        ("W Nowy Rok", (2028, 1, 1), None),
        ("Może szesnastego", (2027, 1, 16), None),
        ("Dwudziestego pierwszego o dziesiątej", (2027, 1, 21), 10),
        ("We wtorek piątego o czternastej", (2027, 1, 5), 14),
        ("Na piątego", (2027, 1, 5), None),
        ("Dopiero 20 stycznia", (2027, 1, 20), None),
        ("Jutro o 10", (2027, 1, 3), 10),
        ("Pojutrze rano", (2027, 1, 4), None),
        ("W środę na dziesiątą", (2027, 1, 6), 10),
        ("W piątek na 15", (2027, 1, 8), 15),
        ("W piątek o trzeciej", (2027, 1, 8), 15),
        ("W piątek o 3", (2027, 1, 8), 15),
        ("Tego drugiego auta w piątek", (2027, 1, 8), None),
        ("We wtorek, budżet do 60 tysięcy", (2027, 1, 5), None),
        ("W piątek, z nawigacją w środku", (2027, 1, 8), None),
    ],
)
def test_one_certain_term_is_read(says, day, hour):
    assert find_client_term(says, SATURDAY) == (date(*day), hour)


@pytest.mark.parametrize(
    "says",
    [
        "Chcę się umówić na jazdę",
        "W sobotę",
        "W piątek albo w sobotę",
        "Nie w piątek",
        "Za tydzień w piątek",
        "W przyszły piątek",
        "Po Trzech Królach",
        "Po świętach Wielkanocnych",
        "Od poniedziałku",
        "W poniedziałek 5 stycznia",
        "31 lutego",
        "30 grudnia",
        "W piątek piętnasty stycznia",
        "W piątek 15",
        "15.01",
        "W piątek o 10:30",
        "W piątek o wpół do dziesiątej",
        "W piątek po 15",
        "W piątek po trzeciej",
        "W piątek o 10 lub 11",
        "Tego drugiego poproszę",
        "Z nawigacją w środku",
        "W majówkę",
    ],
)
def test_uncertain_term_is_left_to_the_model(says):
    assert find_client_term(says, SATURDAY) is None


def test_every_named_holiday_comes_from_the_calendar():
    names = FIXED_HOLIDAYS.keys() | EASTER_OFFSETS.keys()

    assert set(HOLIDAY_NAMES.values()) <= names
    for name in names:
        assert is_holiday(next_holiday(name, SATURDAY))
        assert next_holiday(name, SATURDAY) > SATURDAY


def test_guard_still_does_not_read_days_without_a_month():
    assert find_dates(fold("Szesnastego albo w Trzech Króli"), SATURDAY) == []
