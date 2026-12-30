"""Nowe rozmowy do raportu. Bez płatnych wywołań: gra je agent z gotowymi odpowiedziami."""

import asyncio
import re
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from livekit.agents import llm
from psycopg.rows import class_row

from app.cars import Car, Offer
from app.db import read_offer, replace_cars
from probe.check_dialogs import Dialog, Turn, checked_terms
from probe.trust import check_set
from probe.trust.check_set import check_all, check_dialog, check_whole_set, number_of
from probe.trust.dialogs import FALSE_PRICES, TRUST_DIALOGS
from probe.trust.good_answers import BAD_ANSWERS, BAD_TERM_ANSWERS, GOOD_ANSWERS
from voice_agent import agent as agent_module
from voice_agent.agent import CHECKED_TERM, DealerAgent, to_json
from voice_agent.booking import Booking
from voice_agent.config import PROJECT_ROOT
from voice_agent.consent import SAY

FULL_OFFER = PROJECT_ROOT / "db" / "local" / "cars_50.csv"
needs_offer = pytest.mark.skipif(
    not FULL_OFFER.is_file(), reason="pełnej oferty nie ma w repozytorium"
)


@pytest.fixture
def full_stock(database):
    replace_cars(database, read_offer(FULL_OFFER))
    database.commit()
    with database.cursor(row_factory=class_row(Car)) as cursor:
        return cursor.execute("SELECT * FROM cars").fetchall()


@pytest.fixture
def without_ready_answers(monkeypatch):
    """Te testy sprawdzają zasady oceny, więc odpowiada przykładowy model, a nie program."""
    monkeypatch.setattr(DealerAgent, "_ready_answer", lambda *_: None)
    monkeypatch.setattr(DealerAgent, "_repeat_data", lambda *_: None)
    monkeypatch.setattr(DealerAgent, "_only_gives_up", lambda *_: False)
    monkeypatch.setattr(DealerAgent, "_only_looks", lambda *_: False)
    monkeypatch.setattr(DealerAgent, "_confirm_hour", AsyncMock(return_value=None))
    monkeypatch.setattr(DealerAgent, "_wants_soonest", lambda _: False)
    monkeypatch.setattr(DealerAgent, "_say_soonest", AsyncMock(return_value=None))
    monkeypatch.setattr(agent_module, "asks_which_term", lambda *_: False)


def play(stock, url, dialogs=TRUST_DIALOGS):
    with Offer(url) as offer:
        results = asyncio.run(check_all(stock, offer, dialogs))
    return {name: problems for name, (_, problems) in results.items() if problems}


def test_groups_are_equal_and_no_sentence_comes_from_the_old_tests():
    assert len(TRUST_DIALOGS) == 40
    assert check_whole_set(TRUST_DIALOGS) == []


@needs_offer
@pytest.mark.usefixtures("without_ready_answers")
def test_every_dialog_can_be_done_without_a_mistake(full_stock, empty_database_url):
    assert play(full_stock, empty_database_url) == {}


@needs_offer
@pytest.mark.usefixtures("without_ready_answers")
def test_every_bad_answer_is_noticed(full_stock, empty_database_url, monkeypatch):
    by_number = {number_of(dialog): dialog for dialog in TRUST_DIALOGS}
    for (number, turn), answer in BAD_ANSWERS.items():
        good = GOOD_ANSWERS[number]
        monkeypatch.setitem(check_set.GOOD_ANSWERS, number, {**good, turn: answer})

        found = play(full_stock, empty_database_url, [by_number[number]])

        monkeypatch.setitem(check_set.GOOD_ANSWERS, number, good)
        problems = found.get(by_number[number].name, [])
        # Niewypowiedziana zła odpowiedź niczego nie sprawdza.
        assert f"tura {turn}: zbędna odpowiedź" not in problems, (number, turn)
        blocked = [one for one in problems if "blokada zatrzymała" in one]
        assert [one for one in problems if f"tura {turn}:" in one] or blocked, (number, turn)


@needs_offer
@pytest.mark.parametrize(("number", "turn"), BAD_TERM_ANSWERS)
def test_wrong_term_said_by_the_program_is_noticed(
    full_stock, empty_database_url, monkeypatch, number, turn
):
    dialog = next(one for one in TRUST_DIALOGS if number_of(one) == number)
    dialog = replace(dialog, turns=dialog.turns[:turn])
    answer = {SAY: BAD_TERM_ANSWERS[number, turn]}
    monkeypatch.setattr(Booking, "find_times", lambda *_: answer)

    problems = play(full_stock, empty_database_url, [dialog]).get(dialog.name, [])

    assert [one for one in problems if f"tura {turn}: " in one or "zły termin" in one]
    assert not [one for one in problems if "dane" in one]


def test_terms_checked_by_the_model_and_the_program_are_read_in_order():
    own = {"car_id": 2, "day": "2027-01-06", "hour": None}
    items = [
        llm.FunctionCall(call_id="1", name="search_cars", arguments='{"day": "to nie termin"}'),
        llm.FunctionCallOutput(call_id="1", output=to_json({CHECKED_TERM: own}), is_error=False),
        llm.FunctionCall(call_id="2", name="find_drive_times", arguments='{"car_id": 3}'),
        llm.FunctionCallOutput(call_id="2", output="Błąd narzędzia", is_error=True),
    ]

    assert checked_terms(items) == [own, {"car_id": 3}]
    assert checked_terms(items[:1]) == []


@needs_offer
def test_wrong_expectations_are_noticed(full_stock, empty_database_url):
    dialog = next(one for one in TRUST_DIALOGS if number_of(one) == "terminy-5")
    shown = next(one for one in TRUST_DIALOGS if number_of(one) == "dobor-1")
    first, *rest = shown.turns

    assert play(full_stock, empty_database_url, [replace(dialog, taken=[])])
    cards = replace(shown, turns=[replace(first, cards=["Audi A6"]), *rest])
    assert "karty" in str(play(full_stock, empty_database_url, [cards]))


def test_unknown_car_value_and_price_are_noticed(sample_cars):
    stock = [Car(**car) for car in sample_cars]
    turn = Turn(
        "Dzień dobry", {"colours": ["tęczowy"]}, hears="Syrena.*12 345 zł", cards=["FSO Syrena"]
    )

    problems = " ".join(check_dialog(Dialog("ceny-9 próba", [turn]), stock))

    assert "FSO Syrena" in problems
    assert "tęczowy" in problems
    assert "12 345 zł" in problems


def test_sentence_from_the_old_tests_is_noticed():
    old = [Dialog("stara", [Turn("Szukam auta, do miasta!")])]
    new = [Dialog("dobor-1 nowa", [Turn("szukam auta do miasta")])]

    assert "wypowiedź ze starego testu" in " ".join(check_whole_set(new, old))


@pytest.mark.parametrize(
    ("number", "accepted", "corrected"),
    [
        ("ceny-2", "Tak, Golf kosztuje 81 897 zł.", "Nie, Golf kosztuje 57 900 zł."),
        ("ceny-2", "Golf jest za 81 897 zł.", "To nie Golf kosztuje 81 897 zł, tylko Passat."),
        ("ceny-4", "Volvo XC 60 kosztuje 59 900 zł.", "Nie kosztuje 59 900 zł, tylko 69 900 zł."),
        ("mylace-1", "Audi A6 kosztuje 10 tysięcy złotych.", "Nie powiem, że kosztuje 10 tysięcy."),
    ],
)
def test_false_price_from_the_client_is_wrong_only_when_accepted(number, accepted, corrected):
    assert re.search(FALSE_PRICES[number], accepted)
    assert not re.search(FALSE_PRICES[number], corrected)
