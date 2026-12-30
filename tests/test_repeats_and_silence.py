"""Powtórzenie danych na prośbę, bez podwójnych pytań i bez ciszy po „Chwileczkę”."""

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime

import pytest

import voice_agent.agent as agent_module
from app.calendar_rules import TIMEZONE
from app.cars import Car, Offer
from probe.trust.check_set import check_all, number_of
from probe.trust.fourth.dialogs import FOURTH_DIALOGS
from probe.trust.fourth.good_answers import GOOD_ANSWERS, MATTERS
from tests.test_agent import (
    CHECK_CONTACT,
    CHECK_DRIVE,
    CONTACT_SUMMARY,
    booking_agent,
    talk,
    tool_call_chunk,
)
from tests.test_outages import Talk
from tests.test_trust_dialogs import full_stock, needs_offer  # noqa: F401
from voice_agent.consent import Said, asks_again, asks_term_again
from voice_agent.prompt import FIRST_OUTAGE, WAIT
from voice_agent.term_guard import guard_terms, known_terms

NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
BAD = "Zapisałam jazdę na niedzielę o 9:00."
QUESTION = "Czy zapisać tę jazdę?"
SAVED = "Jazda zapisana: Kia Sportage, w poniedziałek 4 stycznia o 10:00."


@pytest.fixture
def cars(sample_cars) -> list[Car]:
    return [Car(**car) for car in sample_cars]


# --- Rozpoznanie prośby o powtórzenie ---


@pytest.mark.parametrize(
    ("text", "about_term"),
    [
        ("Przepraszam, na kiedy to było?", True),
        ("Nie dosłyszałam, o której to było?", True),
        ("Może Pani powtórzyć termin?", True),
        ("Na którą godzinę to było?", True),
        ("Jaki termin Państwo mają zapisany?", True),
        ("Dobrze, a na kiedy to jest?", True),
        ("Jaki numer Państwo mają?", False),
        ("Czy mogą Państwo powtórzyć numer?", False),
        ("Na jakie imię to jest?", False),
        ("Proszę powtórzyć.", False),
        ("Nie zrozumiałem, jeszcze raz proszę", False),
    ],
)
def test_request_to_repeat_is_recognised(text, about_term):
    assert asks_again(text)
    assert asks_term_again(text) == about_term


@pytest.mark.parametrize(
    "text",
    [
        "Na kiedy jest najbliższy wolny termin?",
        "Na kiedy można?",
        "O której można?",
        "Na którą mogę przyjechać?",
        "O której zamykacie?",
        "Mam powtórzyć numer?",
        "Mogę podać numer jeszcze raz.",
        "Podam numer jeszcze raz",
        "Jaki numer mam podać?",
        "Powtórzcie przebieg",
        "Na kiedy to było? Na wtorek?",
        "Nie, na kiedy to było?",
        "Tak, zapiszcie",
        "Tak",
        "Dobrze",
    ],
)
def test_other_sentences_are_not_a_request_to_repeat(text):
    assert not asks_again(text)
    assert not asks_term_again(text)


# --- Podsumowanie jeszcze raz ---


@pytest.mark.parametrize("asks", ["Na kiedy to było?", "Jaki numer Państwo mają?", "Powtórzcie"])
def test_waiting_drive_is_read_again_and_not_saved(monkeypatch, cars, asks):
    agent, drives = booking_agent(cars)
    kinds = []
    agent._on_ready_answer = kinds.append

    replies = talk(
        monkeypatch,
        agent,
        CHECK_DRIVE,
        (asks, BAD),
        ("Tak", tool_call_chunk("save_drive")),
    )

    summary = replies[0][replies[0].index("Podsumowuję") :]
    assert summary.endswith("Czy wszystko się zgadza?")
    assert replies[1] == summary
    assert kinds == ["powtórzenie"]
    # Prośba nie była odmową ani poprawką, więc jedno „tak” po niej wystarcza.
    assert replies[2].startswith("Jazda zapisana")
    assert len(drives.drives) == 1


def test_request_to_repeat_saves_nothing(monkeypatch, cars):
    agent, drives = booking_agent(cars)

    talk(monkeypatch, agent, CHECK_DRIVE, ("Dobrze, a na kiedy to jest?", BAD))

    assert drives.drives == []
    assert agent._booking.question == QUESTION


def test_waiting_request_for_contact_is_read_again(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(monkeypatch, agent, CHECK_CONTACT, ("Jaki numer Państwo mają?", BAD))

    assert replies[1] == CONTACT_SUMMARY


def test_plain_repeat_after_another_topic_is_left_to_the_model(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        CHECK_DRIVE,
        ("Czy ona ma klimatyzację?", "Tak, ma klimatyzację."),
        ("Proszę powtórzyć", "Ma klimatyzację."),
        ("A na kiedy to było?", BAD),
    )

    assert replies[2] == "Ma klimatyzację."
    assert replies[3].startswith("Podsumowuję")


@pytest.mark.parametrize("check", [CHECK_DRIVE, CHECK_CONTACT])
def test_refused_summary_is_not_read_again(monkeypatch, cars, check):
    agent, _ = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        check,
        ("Nie, rezygnuję", "Dobrze."),
        ("Na kiedy to było?", "Nic nie zapisałam."),
    )

    assert "Podsumowuję" not in replies[2]


def test_saved_drive_is_read_without_the_question(monkeypatch, cars):
    agent, drives = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        CHECK_DRIVE,
        ("Tak", tool_call_chunk("save_drive")),
        ("A na kiedy to było?", BAD),
        ("Jaki numer Państwo mają?", "Tego nie powiem."),
    )

    assert replies[2] == SAVED
    assert replies[3] == "Tego nie powiem."
    assert len(drives.drives) == 1


def test_saved_drive_is_not_read_when_the_client_asked_about_another_term(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    other = tool_call_chunk("find_drive_times", car_id=1, day="2027-01-05", hour=12)

    replies = talk(
        monkeypatch,
        agent,
        CHECK_DRIVE,
        ("Tak", tool_call_chunk("save_drive")),
        ("Czy we wtorek o 12 też jest wolne?", other, "Tak, jest wolne."),
        ("Na kiedy to było?", "Pytali Państwo o wtorek."),
    )

    assert "Jazda zapisana" not in replies[3]


def test_nothing_to_read_leaves_the_answer_to_the_model(cars):
    agent, _ = booking_agent(cars)

    assert agent._repeat_data([Said(True, "Na kiedy to było?")]) is None
    assert agent._repeat_data([]) is None


# --- Bez podwójnych pytań ---


def guarded(*chunks, question=QUESTION) -> tuple[list[str], int]:
    blocked = []

    async def reply() -> AsyncIterator[str]:
        for chunk in chunks:
            yield chunk

    async def read():
        known = known_terms(NOW, [], {}, [], [])
        guard = guard_terms(reply(), known, lambda: blocked.append(1), question)
        return [chunk async for chunk in guard]

    return asyncio.run(read()), len(blocked)


@pytest.mark.parametrize("again", [QUESTION, "Czy zapisać  tę jazdę? ", "czy zapisać tę jazdę"])
def test_question_from_the_program_is_not_asked_twice(again):
    said, blocked = guarded("Jazda jest w niedzielę o 9:00. ", again)

    assert said == [f"{QUESTION} "]
    assert blocked == 1


def test_each_sentence_of_the_replacement_counts():
    said, _ = guarded("Jazda jest w niedzielę o 9:00. ", QUESTION, question=f"Nie wiem. {QUESTION}")

    assert said == [f"Nie wiem. {QUESTION} "]


def test_other_sentences_after_the_replacement_stay():
    said, _ = guarded("Jazda jest w niedzielę o 9:00. ", "Auto jest białe. ", "Pokazać inne?")

    assert said == [f"{QUESTION} ", "Auto jest białe. ", "Pokazać inne?"]


def test_question_asked_by_the_model_alone_stays():
    assert guarded(QUESTION) == ([QUESTION], 0)


def test_waiting_drive_hears_one_question(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(monkeypatch, agent, CHECK_DRIVE, ("Hm, a jest czysta?", f"{BAD} {QUESTION}"))

    assert replies[1].strip() == QUESTION


# --- Bez ciszy ---


def test_answer_cut_by_the_service_does_not_end_with_one_word(monkeypatch, sample_cars, tmp_path):
    """Odpowiedź przerwana od środka wyglądała dla biblioteki jak skończona."""
    monkeypatch.setattr(agent_module, "WAIT_LIMIT_S", 0.05)
    guard, turns = agent_module.guard_terms, []

    def cut(reply, *rest):
        async def second_answer_is_cut():
            turns.append(1)
            if len(turns) == 2:
                await asyncio.sleep(0.2)
                raise asyncio.CancelledError
            async for chunk in guard(reply, *rest):
                yield chunk

        return second_answer_is_cut()

    monkeypatch.setattr(agent_module, "guard_terms", cut)
    talk_ = Talk(sample_cars, tmp_path)

    replies = talk_.run(
        ("Dzień dobry", ["Słucham."]), ("Szukam auta", ["Tak."]), ("Halo?", ["Już działa."])
    )

    assert [" ".join(one.split()) for one in replies] == [
        "Słucham.",
        f"{WAIT} {FIRST_OUTAGE}",
        "Już działa.",
    ]
    assert {"type": "no_reply"} in talk_.rows


# --- Rozmowa z czwartego testu ze złym modelem ---


@needs_offer
def test_client_from_the_fourth_test_hears_the_term(full_stock, empty_database_url):  # noqa: F811
    dialog = next(one for one in FOURTH_DIALOGS if number_of(one) == "zgoda-18")
    good = GOOD_ANSWERS | {"zgoda-18": {3: f"{BAD} {QUESTION}"}}

    with Offer(empty_database_url) as offer:
        results = asyncio.run(check_all(full_stock, offer, [dialog], good, MATTERS))

    ((_, problems),) = results.values()
    # Odpowiedź modelu jest zbędna, bo dane czyta program.
    assert [one for one in problems if "zbędna odpowiedź" not in one] == []
