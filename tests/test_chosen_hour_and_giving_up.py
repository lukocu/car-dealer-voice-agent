"""Wybrana godzina wraca w odpowiedzi, a rezygnacja kończy umawianie. Decyduje program."""

from datetime import date

import pytest

from app.calendar_rules import slot_start
from app.cars import Car
from app.drives import Drive
from probe.trust.variants import UnguardedAgent
from tests.test_agent import DRIVE, booking_agent, talk, tool_call_chunk
from voice_agent.agent import NOTHING_SAVED, asks_drive_data
from voice_agent.consent import gives_up, is_change
from voice_agent.term_gate import only_looks

ASKS = "Na jakie imię i jaki numer telefonu zapisać jazdę?"
CONFIRMED = f"W poniedziałek 4 stycznia o 13:00 jest wolne. {ASKS}"
SUMMARY = ("W poniedziałek o 10, na Annę, 601 234 045", tool_call_chunk("check_drive", **DRIVE))
DAY = (
    "Umówmy jazdę w poniedziałek.",
    tool_call_chunk("find_drive_times", car_id=1, day="2027-01-04"),
)


@pytest.fixture
def cars(sample_cars) -> list[Car]:
    return [Car(**car) for car in sample_cars]


# --- Rozpoznanie rezygnacji ---


@pytest.mark.parametrize(
    "text",
    [
        "Dziękuję, ale jednak nie przyjadę.",
        "Nie, jednak rezygnuję.",
        "Nie, rezygnuję.",
        "Przepraszam, rozmyśliłam się.",
        "Rozmyśliłem się.",
        "Niestety, nie dam rady przyjechać.",
        "Jednak nie chcę tej jazdy.",
        "Proszę to anulować.",
        "Nie zapisujcie.",
    ],
)
def test_giving_up_is_recognised(text):
    assert gives_up(text)
    # Rezygnacja nigdy nie jest zgodą na zapis.
    assert is_change(text)


@pytest.mark.parametrize(
    "text",
    [
        "Nie rezygnuję.",
        "Nie chcę rezygnować.",
        "Nie odwołuję.",
        "Rezygnuję z diesla.",
        "Rezygnuję z niego, pokażcie Škodę Fabię.",
        "Chyba nie przyjadę.",
        "Nie przyjadę o dziesiątej, tylko o jedenastej.",
        "A jak nie przyjadę?",
        "Rezygnuję?",
        "Nie, dziękuję.",
        "Tak, zapiszcie.",
        "",
    ],
)
def test_other_words_are_not_giving_up(text):
    assert not gives_up(text)


# --- Rezygnacja w rozmowie ---


def test_giving_up_after_the_summary_saves_nothing_even_after_yes(monkeypatch, cars):
    views = []
    agent, drives = booking_agent(cars, views.append)

    replies = talk(
        monkeypatch,
        agent,
        SUMMARY,
        ("Dziękuję, ale jednak nie przyjadę.",),
        ("Tak", tool_call_chunk("save_drive"), "Co zmienić?"),
    )

    assert replies[1] == NOTHING_SAVED
    assert views[-1] is None
    assert drives.drives == []


def test_giving_up_before_the_data(monkeypatch, cars):
    agent, drives = booking_agent(cars)

    replies = talk(monkeypatch, agent, DAY, ("Niestety, nie dam rady przyjechać.",))

    assert replies[1] == NOTHING_SAVED
    assert drives.drives == []


def test_saved_drive_is_not_called_off_by_the_ready_answer(monkeypatch, cars):
    agent, drives = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        SUMMARY,
        ("Tak", tool_call_chunk("save_drive")),
        ("Jednak nie przyjadę.", "Zmianę planów proszę zgłosić w salonie."),
    )

    assert "niczego nie zapisuję" not in replies[2]
    assert len(drives.drives) == 1


def test_giving_up_with_another_wish_goes_to_the_model(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(
        monkeypatch, agent, SUMMARY, ("Rezygnuję, wolę kombi.", "Jakie kombi Państwa interesuje?")
    )

    assert replies[1] == "Jakie kombi Państwa interesuje?"


def test_giving_up_without_any_booking_goes_to_the_model(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(monkeypatch, agent, ("Rezygnuję.", "Dobrze, do usłyszenia."))

    assert replies == ["Dobrze, do usłyszenia."]


# --- Inne auto zamiast jazdy ---


@pytest.mark.parametrize(
    "text",
    [
        "Rezygnuję z niego, pokażcie Škodę Fabię.",
        "Rezygnuję z jazdy, pokażcie Peugeota 3008.",
        "A macie Audi A3?",
        "Wolę zobaczyć coś innego.",
    ],
)
def test_asking_to_see_a_car_is_not_booking(text):
    assert only_looks(text, date(2027, 1, 2))


@pytest.mark.parametrize(
    "text",
    [
        "Rezygnuję z niego, wolę jazdę Fabią.",
        "Pokażcie Fabię i umówmy ją na ten sam termin.",
        "Pokażcie Fabię w czwartek.",
        "Chcę ją zobaczyć o jedenastej.",
        "Kiedy mogę zobaczyć Fabię?",
        "Zapiszcie mnie na Fabię.",
        "Tak.",
    ],
)
def test_booking_another_car_is_still_possible(text):
    assert not only_looks(text, date(2027, 1, 2))


def test_asking_to_see_another_car_does_not_book_it(monkeypatch, cars):
    views = []
    agent, drives = booking_agent(cars, views.append)

    replies = talk(
        monkeypatch,
        agent,
        SUMMARY,
        ("Rezygnuję z niego, pokażcie inne.", tool_call_chunk("check_drive", **DRIVE), "Oto auto."),
        ("Tak", tool_call_chunk("save_drive"), "Co dalej?"),
    )

    assert "Podsumowuję" in replies[0]
    assert "Podsumowuję" not in replies[1] and replies[1].endswith("Oto auto.")
    assert views[-1] is None
    assert drives.drives == []


def test_data_with_the_request_still_books(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        ("Umówmy jazdę w poniedziałek o dziesiątej.", ASKS),
        ("Chcę zobaczyć tę Kię, Anna, 601 234 045", tool_call_chunk("check_drive", **DRIVE)),
    )

    assert "Podsumowuję" in replies[1]


# --- Wybrana godzina ---


@pytest.mark.parametrize("model", [ASKS, "Dobrze. Na jakie imię zapisać jazdę? Jaki numer?"])
def test_chosen_hour_is_repeated_with_the_day(monkeypatch, cars, model):
    agent, drives = booking_agent(cars)

    replies = talk(monkeypatch, agent, DAY, ("Trzynasta mi pasuje.", model))

    assert replies[1].endswith(CONFIRMED)
    assert replies[1].count("?") == 1
    assert drives.drives == []


def test_term_said_by_the_model_is_not_repeated(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(monkeypatch, agent, DAY, ("Trzynasta mi pasuje.", CONFIRMED))

    assert replies[1] == CONFIRMED


def test_taken_hour_is_not_confirmed(monkeypatch, cars):
    agent, drives = booking_agent(cars)
    start = slot_start(date(2027, 1, 4), 13)
    drives.drives.append(Drive(9, 1, "Kia Sportage", start, "Ewa", "500100200"))

    replies = talk(monkeypatch, agent, DAY, ("Trzynasta mi pasuje.", ASKS))

    assert "o 13:00 jest wolne" not in replies[1]
    assert ASKS not in replies[1]
    assert replies[1].endswith("?") and "Ewa" not in replies[1]


def test_without_a_chosen_hour_the_model_question_stays(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(monkeypatch, agent, DAY, ("Dobrze.", ASKS))

    assert replies[1] == ASKS


def test_data_given_with_the_hour_is_not_asked_for_again(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(monkeypatch, agent, DAY, ("Trzynasta, Anna, 601 234 045.", ASKS))

    assert "13:00 jest wolne" not in replies[1]


def test_known_client_is_not_asked_for_the_data_by_the_program(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        SUMMARY,
        ("Tak", tool_call_chunk("save_drive")),
        ("Jeszcze jedną jazdę w poniedziałek.", DAY[1]),
        ("Trzynasta mi pasuje.", ASKS),
    )

    assert "13:00 jest wolne" not in replies[3]


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        (ASKS, True),
        ("Na jakie imię i jaki numer telefonu zapisać prośbę?", False),
        ("Na jakie imię mam przekazać sprawę?", False),
        ("Zapisuję na imię Anna.", False),
        ("Która godzina Państwu pasuje?", False),
    ],
)
def test_only_the_question_about_the_drive_data_is_replaced(sentence, expected):
    assert asks_drive_data(sentence) is expected


def test_version_without_gates_has_neither_of_them():
    for name in ("_only_gives_up", "_only_looks", "_confirm_hour"):
        assert name in vars(UnguardedAgent)
