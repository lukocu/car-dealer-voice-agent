"""Sama liczba z rozpoznawania mowy, np. „15..”, jest godziną albo dniem. Decyduje pytanie."""

from datetime import datetime

import pytest

from app.calendar_rules import TIMEZONE
from app.cars import Car
from tests.test_agent import booking_agent, talk, tool_call_chunk
from voice_agent.consent import Said
from voice_agent.price_guard import spoken_amounts
from voice_agent.term_gate import check_term

NOW = datetime(2026, 12, 30, 12, tzinfo=TIMEZONE)
FIRST = "Chcę się umówić na jazdę we wtorek dwunastego stycznia."
HOURS = (
    "We wtorek 12 stycznia jest wolne na przykład o 9:00, 13:00 i 16:00. "
    "Która godzina Państwu pasuje?"
)
DATA = "Na jakie imię i jaki numer telefonu zapisać jazdę?"
DAY = "Który dzień Państwu pasuje?"


@pytest.fixture
def cars(sample_cars) -> list[Car]:
    return [Car(**car) for car in sample_cars]


def term(text, heard=HOURS, first=FIRST):
    said = [Said(True, first), Said(False, heard), Said(True, text)]
    return check_term(said, "2027-01-12", None, NOW, needs_hour=True)


@pytest.mark.parametrize(
    ("text", "hour"),
    [
        ("A 15. Jest wolna?", 15),
        ("13..", 13),
        ("15. Mi pasuje.", 15),
        ("15", 15),
        ("Nie, 16.", 16),
        ("Może być 16.", 16),
        ("15-ta.", 15),
        ("15. 00.", 15),
        ("3. po południu", 15),
        ("15. Anna, 601 234 045.", 15),
    ],
)
def test_number_after_the_question_about_the_hour(text, hour):
    verdict = term(text)

    assert (verdict.day, verdict.hour, verdict.question) == ("2027-01-12", hour, None)


@pytest.mark.parametrize(
    "text",
    [
        *("Anna, 601. 234 045.", "60. 12. 34.", "Anna 601 234, 15.", "15 tysięcy", "nie 15"),
        *("Audi A3", "3.", "22.", "Peugeot 3008."),
    ],
)
def test_other_numbers_are_not_the_hour(text):
    assert term(text).hour is None


def test_day_with_the_month_stays_a_day():
    verdict = term("14. Stycznia.")

    assert (verdict.day, verdict.hour) == ("2027-01-14", None)


@pytest.mark.parametrize(
    ("text", "words"), [("15. albo 16.", "O której dokładnie"), ("15. 30.", "pełnych godzinach")]
)
def test_unclear_hour_is_asked_about(text, words):
    assert words in term(text).question


@pytest.mark.parametrize(
    ("text", "day", "hour"),
    [
        ("12.", "2027-01-12", None),
        ("Na 12..", "2027-01-12", None),
        ("8. o 15.", "2027-01-08", 15),
        ("2.", "2027-01-02", None),
    ],
)
def test_number_after_the_question_about_the_day(text, day, hour):
    verdict = term(text, DAY, "Chcę się umówić na jazdę.")

    assert (verdict.day, verdict.hour) == (day, hour)


def test_the_hour_counts_also_after_another_question():
    chosen = "We wtorek 12 stycznia o 13:00 jest wolne. " + DATA

    assert term("A 15. Jest wolna?", chosen).hour == 15
    assert term("15..", DATA).hour == 15
    # Tu godzina już jest, więc sama liczba może być częścią numeru.
    assert term("15..", DATA, FIRST[:-1] + " o trzynastej.").hour == 13


def test_client_choosing_hours_as_numbers_is_not_asked_in_circles(monkeypatch, cars):
    agent, drives = booking_agent(cars)
    times = tool_call_chunk("find_drive_times", car_id=1, day="2027-01-04")

    replies = talk(
        monkeypatch,
        agent,
        ("Umówmy jazdę w poniedziałek.", times),
        ("A 15. Jest wolna?", times),
        ("13..", times),
    )

    assert "Która godzina" in replies[0]
    assert f"o 15:00 jest wolne. {DATA}" in replies[1]
    assert f"o 13:00 jest wolne. {DATA}" in replies[2]
    assert drives.drives == []


def test_the_same_question_is_not_repeated_word_for_word(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    times = tool_call_chunk("find_drive_times", car_id=1, day="2027-01-04")
    check = tool_call_chunk("check_drive", car_id=1, day="2027-01-04", hour=10)

    replies = talk(
        monkeypatch,
        agent,
        ("Umówmy jazdę w poniedziałek.", times),
        ("Hmm, no ta.", times),
        ("Pięt.", check),
        ("13..", times),
    )

    assert "Która godzina" in replies[0]
    assert "Proszę jeszcze podać godzinę jazdy w poniedziałek 4 stycznia." in replies[1]
    assert replies[1].count("„godzina") == 2
    assert replies[2] != replies[1]
    assert "o 13:00 jest wolne" in replies[3]


def test_the_question_is_not_repeated_also_after_the_data(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    check = tool_call_chunk(
        "check_drive", car_id=1, day="2027-01-04", hour=10, name="Anna", phone="601234045"
    )

    replies = talk(
        monkeypatch,
        agent,
        (
            "Umówmy jazdę w poniedziałek.",
            tool_call_chunk("find_drive_times", car_id=1, day="2027-01-04"),
        ),
        ("Anna, 601. 234 045.", check),
    )

    assert "Proszę jeszcze podać godzinę jazdy" in replies[1]


def test_the_second_question_about_the_hour_is_understood_too():
    heard = (
        "Proszę jeszcze podać godzinę jazdy we wtorek 12 stycznia. "
        "Wystarczy powiedzieć na przykład „godzina 9:00” albo „godzina 13:00”."
    )

    assert term("15. Mi pasuje.", heard).hour == 15


def test_parts_of_the_phone_do_not_change_the_hour():
    chosen = "We wtorek 12 stycznia o 13:00 jest wolne. " + DATA
    first = FIRST[:-1] + " o trzynastej."

    assert term("Anna, 15.", chosen, first).hour == 13
    assert term("15. 123 456.").hour is None


def test_filler_is_not_the_last_thing_heard(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    said = [Said(False, HOURS), Said(True, "Pięt."), Said(False, "Już sprawdzam.")]
    monkeypatch.setattr(agent, "_said", lambda: said)

    assert agent._last_heard() == HOURS


@pytest.mark.parametrize("heard", [HOURS, DAY])
@pytest.mark.parametrize(
    "text",
    [
        *("37000", "37 000.", "37. 000.", "Do 37. 000 zł.", "Pokaż auta do 37. 000."),
        *("37. Tysięcy.", "15. Tysięcy.", "12. 000.", "Szukam auta do 15. Tysięcy."),
    ],
)
def test_amount_is_neither_the_hour_nor_the_day(text, heard):
    verdict = term(text, heard)

    assert (verdict.day, verdict.hour, verdict.question) == ("2027-01-12", None, None)


def test_amount_does_not_change_the_chosen_hour():
    chosen = "We wtorek 12 stycznia o 13:00 jest wolne. " + DATA

    assert term("A coś do 15. Tysięcy?", chosen, FIRST[:-1] + " o trzynastej.").hour == 13


@pytest.mark.parametrize("text", ["37000", "37 000", "Do 37. 000.", "37, 000 zł", "37. Tysięcy."])
def test_split_amount_is_the_whole_budget(text):
    assert spoken_amounts(text) == {37000}
