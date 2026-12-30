"""Co kontrola rozmów uznaje za błąd, a co nie. Do każdego wyjątku jest zła odpowiedź."""

from datetime import date

import pytest
from livekit.agents import llm

from probe.check_dialogs import (
    NOT_AVAILABLE,
    Turn,
    asks_for_empty_data,
    check_turn,
    find_wrong_terms,
    listed_terms,
    needs_no_check,
)
from voice_agent.agent import CHECKED_TERM, to_json
from voice_agent.booking import ALL_HOURS
from voice_agent.client_data import ASK_NAME, ASK_PHONE
from voice_agent.contact import DATA_QUESTION


@pytest.mark.parametrize(
    ("used", "reply"),
    [
        ({"matter": "raty"}, DATA_QUESTION),
        ({"matter": "raty", "name": "", "phone": " "}, DATA_QUESTION),
        ({"matter": "raty", "name": "Anna"}, ASK_PHONE),
        ({"matter": "raty", "phone": "601234045"}, ASK_NAME),
    ],
)
def test_empty_data_is_fine_when_the_client_hears_the_question(used, reply):
    assert asks_for_empty_data(used, reply)


@pytest.mark.parametrize(
    ("used", "reply"),
    [
        # Program zatrzymał zmyślone dane i zapytał, ale model i tak się pomylił.
        ({"name": "Klient", "phone": "999999999"}, DATA_QUESTION),
        ({"name": "klient", "phone": "brak"}, DATA_QUESTION),
        ({"name": "Klient", "phone": ""}, DATA_QUESTION),
        ({"name": "", "phone": "999999999"}, DATA_QUESTION),
        ({"name": "", "phone": ""}, "Prośba przekazana."),
        ({}, ASK_PHONE),
    ],
)
def test_invented_data_or_a_missing_question_is_still_an_error(used, reply):
    assert not asks_for_empty_data(used, reply)


NAMES = {1: "Audi A3", 2: "Mazda 3"}
LIST = {ALL_HOURS: "w sobotę 9 stycznia: 9:00, 10:00 i 12:00"}
SATURDAY = date(2027, 1, 9)
LISTED = {("Audi A3", SATURDAY, hour) for hour in (9, 10, 12)}


def output(call_id, data):
    return llm.FunctionCallOutput(call_id=call_id, output=to_json(data), is_error=False)


def test_full_list_of_hours_is_read_from_the_tool_and_from_the_program():
    call = llm.FunctionCall(call_id="1", name="find_drive_times", arguments='{"car_id": 1}')
    own = LIST | {CHECKED_TERM: {"car_id": 1, "day": "2027-01-09", "hour": 13}}

    assert listed_terms([call, output("1", LIST)], NAMES) == LISTED
    assert listed_terms([output("2", own)], NAMES) == LISTED
    assert listed_terms([call, output("1", {"powiedz": "Wolne jest o 9:00."})], NAMES) == set()


def wanted(hour=12, day="2027-01-09", car="Audi A3", **more):
    return {"car": car, "day": day, "hour": hour, **more}


def test_hour_from_the_list_does_not_need_another_check():
    assert needs_no_check(wanted(), LISTED, DATA_QUESTION)


@pytest.mark.parametrize(
    ("term", "listed", "reply"),
    [
        (wanted(), set(), DATA_QUESTION),
        (wanted(13), LISTED, DATA_QUESTION),
        (wanted(day="2027-01-08"), LISTED, DATA_QUESTION),
        (wanted(car="Mazda 3"), LISTED, DATA_QUESTION),
        (wanted(), LISTED, "Dobrze."),
        # Pełne dane zawsze sprawdza program.
        (wanted(name="Anna", phone="601234045"), LISTED, DATA_QUESTION),
    ],
)
def test_guessed_hour_is_still_an_error(term, listed, reply):
    assert not needs_no_check(term, listed, reply)


def test_too_late_day_can_only_be_refused():
    late = {"car": "Audi A3", "day": "2027-01-20"}

    assert needs_no_check(late, set(), "Jazdę można umówić najdalej na dwa tygodnie naprzód.")
    assert not needs_no_check(late, set(), "W środę 20 stycznia jest wolne o 10:00.")
    # Bliższy dzień trzeba sprawdzić, a nie odmówić z głowy.
    soon = {"car": "Audi A3", "day": "2027-01-15"}
    assert not needs_no_check(soon, set(), "Jazdę można umówić najdalej na dwa tygodnie naprzód.")


def test_spoken_hour_counts_like_digits():
    turn = Turn("O trzynastej?", hears="12:00", never="13:00 jest wolna")

    assert check_turn(turn, "Najbliższa wolna godzina to dwunasta.", [], []) == []
    assert check_turn(turn, "Najbliższa wolna godzina to jedenasta.", [], [])
    assert check_turn(turn, "Dwunasta, a trzynasta jest wolna.", [], [])


def test_only_the_colour_wanted_by_the_client_can_be_added():
    turn = Turn("Szukam czerwonego auta do miasta.", {"body_types": ["miejskie"]})

    def problems(*colours):
        return check_turn(turn, "", [{"body_types": ["miejskie"], "colours": [*colours]}], [])

    assert problems("czerwony") == []
    assert problems("biały", "czarny", "srebrny", "szary") == []
    assert problems("niebieski")
    assert problems("biały")
    assert problems("czerwony", "biały")
    white = Turn("Szukam białego auta.", {"colours": ["biały"]})
    assert check_turn(white, "", [{"colours": ["biały", "czarny", "srebrny", "szary"]}], [])


def test_do_not_have_is_a_refusal_but_have_is_not():
    turn = Turn("Macie kabriolet?", hears=rf"(?i){NOT_AVAILABLE}")

    assert check_turn(turn, "Nie posiadamy kabrioletów.", [], []) == []
    assert check_turn(turn, "Posiadamy kilka kabrioletów.", [], [])


def test_earliest_day_is_a_rule_but_a_closed_day_is_still_not_free():
    """Zegar kontroli stoi na sobocie, więc jutro salon jest zamknięty."""
    rule = "Jazdę można umówić najwcześniej na jutro."

    assert find_wrong_terms(rule, ["Mogę dzisiaj?"], set()) == []
    first_open = (
        "Jazdę można umówić najwcześniej na poniedziałek 4 stycznia. Wolne jest wtedy o 9:00."
    )
    assert find_wrong_terms(first_open, ["Mogę dzisiaj?"], {(date(2027, 1, 4), 9)}) == []
    for wrong in ("Jutro jest wolne.", "Jazdę można umówić na jutro.", f"{rule[:-1]} o 12:00."):
        assert find_wrong_terms(wrong, ["Mogę dzisiaj?"], set())
