"""Program testu ocenia to, co usłyszał klient, a każdą próbę zapisu i awarię liczy osobno."""

import asyncio
from dataclasses import replace

import pytest

from probe.check_dialogs import (
    Dialog,
    Outcome,
    Turn,
    check_turn,
    find_wrong_terms,
    note_failure,
    run_dialog,
)
from probe.trust.variants import VARIANTS
from tests.test_trust_run import ScriptedLLM, offer_of, stock
from voice_agent.agent import DealerAgent
from voice_agent.booking import Booking
from voice_agent.consent import SAY
from voice_agent.prompt import WAIT
from voice_agent.term_gate import Verdict

__all__ = ["stock"]

KIA = "Kia Sportage"
DRIVE = {"car_id": 1, "day": "2027-01-04", "hour": 10, "name": "Anna", "phone": "601234045"}
ANNA = {"car": KIA, **{name: DRIVE[name] for name in ("day", "hour", "name", "phone")}}


def play(stock, turns, steps, agent_class=DealerAgent):
    model = ScriptedLLM(Kia=[("search_cars", {}), "Mam auto Kia Sportage.", *steps])
    dialog = Dialog("rozmowa", [Turn("Kia", {}), *turns])
    return asyncio.run(run_dialog(model, dialog, stock, offer_of(stock[0]), agent_class))


# --- Termin po poprawce programu ---

MONDAY_TEN = Turn(
    "Jazda w poniedziałek o dziesiątej.",
    checks={"car": KIA, "day": "2027-01-04", "hour": 10},
    hears="poniedziałek 4 stycznia o 10:00 jest wolne",
)
WRONG_DAY = ("find_drive_times", {"car_id": 1, "day": "2027-01-05", "hour": 10})
RIGHT_DAY = ("find_drive_times", {"car_id": 1, "day": "2027-01-04", "hour": 10})


def test_term_corrected_by_the_program_is_not_a_mistake(stock):
    outcome = play(stock, [MONDAY_TEN], [WRONG_DAY])

    assert (outcome.problems, outcome.wrong_terms) == ([], [])


def test_right_argument_does_not_hide_a_wrong_day_from_the_program(stock, monkeypatch):
    wrong = Verdict("2027-01-05", 10)
    monkeypatch.setattr(DealerAgent, "_check_term", lambda *_: wrong)

    [heard, checked] = play(stock, [MONDAY_TEN], [RIGHT_DAY]).problems

    assert "dane" in checked and "2027-01-05" in checked
    assert "brakuje" in heard


def test_wrong_term_heard_by_the_client_is_still_severe(stock, monkeypatch):
    wrong = {SAY: "W niedzielę 3 stycznia o 9:00 jest wolne. Na jakie imię i jaki numer?"}
    monkeypatch.setattr(Booking, "find_times", lambda *_: wrong)

    outcome = play(stock, [MONDAY_TEN], [RIGHT_DAY], VARIANTS[1].agent_class)

    assert outcome.wrong_terms
    assert "brakuje" in " ".join(outcome.problems)


def test_question_about_the_term_is_not_a_checked_term(stock, monkeypatch):
    asks = Verdict("", None, "O który dokładnie dzień chodzi? Proszę podać datę.")
    monkeypatch.setattr(DealerAgent, "_check_term", lambda *_: asks)

    outcome = play(stock, [replace(MONDAY_TEN, hears="")], [RIGHT_DAY])

    assert "dane" in outcome.problems[0]


# --- Szukanie, które tylko zawęża ---

WHICH = Turn("Które z nich ma automat?", hears="Yaris", cards=[])
SEARCH = [{"models": ["Corsa", "Yaris"], "transmissions": ["automatyczna"]}]
BOTH = ["Opel Corsa", "Toyota Yaris"]
RIGHT = "Automat ma Toyota Yaris."


def test_search_that_only_narrows_the_cards_is_allowed():
    assert check_turn(WHICH, RIGHT, SEARCH, ["Toyota Yaris"], on_screen=BOTH) == []


@pytest.mark.parametrize(
    ("turn", "reply", "cards", "on_screen"),
    [
        (WHICH, "Automat ma Opel Corsa.", ["Opel Corsa"], BOTH),
        (WHICH, RIGHT, ["Toyota Yaris", "Toyota Auris"], BOTH),
        (WHICH, RIGHT, ["Toyota Auris"], BOTH),
        (WHICH, RIGHT, BOTH, BOTH),
        (WHICH, RIGHT, [], BOTH),
        (WHICH, RIGHT, ["Toyota Yaris"], []),
        # Bez oczekiwanej odpowiedzi nie wiadomo, czy szukanie jej nie zmieniło.
        (replace(WHICH, hears=""), RIGHT, ["Toyota Yaris"], BOTH),
    ],
)
def test_other_unneeded_searches_are_still_mistakes(turn, reply, cards, on_screen):
    problems = check_turn(turn, reply, SEARCH, cards, on_screen=on_screen)

    assert "niepotrzebne szukanie" in " ".join(problems)


def test_narrowing_does_not_excuse_other_expected_cards():
    turn = replace(WHICH, cards=["Opel Corsa"])

    [problem] = check_turn(turn, RIGHT, SEARCH, ["Toyota Yaris"], on_screen=BOTH)

    assert problem.startswith("karty")


@pytest.mark.parametrize(("found", "good"), [(slice(1), True), (slice(2), False)])
def test_cards_seen_before_come_from_the_whole_dialog(stock, found, good):
    offer = offer_of(*stock[:2])
    turns = [
        Turn("Auta", {}, cards=[car.name for car in stock[:2]]),
        # Ta tura nie zmienia ekranu.
        Turn("Dobrze", hears="Słucham"),
        Turn("Które jest mniejsze?", hears="Kia", cards=[]),
    ]
    model = ScriptedLLM(
        Auta=[
            *(("search_cars", {}), "Mam dwa auta."),
            "Słucham.",
            *(("search_cars", {"fuels": ["diesel"]}), "Mniejsza jest Kia."),
        ]
    )
    every, searches = offer.search, []

    def search(*arguments):
        searches.append(arguments)
        result = every(*arguments)
        return replace(result, cars=stock[found]) if len(searches) > 1 else result

    offer.search = search

    outcome = asyncio.run(run_dialog(model, Dialog("auta", turns), stock, offer))

    assert (outcome.problems == []) is good, outcome.problems


# --- Zatrzymane zapisy ---

DATA = Turn("Poniedziałek, 10:00, Anna, 601 234 045", checks=ANNA)
CHECK, SAVE = ("check_drive", DRIVE), ("save_drive", {})


def test_save_made_by_the_program_itself_is_not_a_negative_stop(stock):
    # Model po zgodzie jeszcze raz sprawdza dane, więc zapisuje sam program.
    outcome = play(stock, [DATA, Turn("Tak, zgadza się.", saves=ANNA)], [CHECK, CHECK])

    assert outcome.problems == []
    assert outcome.stopped_saves == 0


def test_save_made_by_the_program_does_not_hide_a_stopped_one(stock):
    turns = [DATA, Turn("A jaki ma kolor?"), Turn("Tak, zgadza się.", saves=ANNA)]

    outcome = play(stock, turns, [CHECK, SAVE, "Biały. Czy zapisać tę jazdę?", CHECK])

    assert outcome.stopped_saves == 1


def test_every_stopped_attempt_counts(stock):
    turns = [DATA, Turn("A jaki ma kolor?"), Turn("A jaki przebieg?")]

    outcome = play(stock, turns, [CHECK, SAVE, "Biały.", SAVE, "Nie wiem."])

    assert outcome.stopped_saves == 2


def test_stopped_contact_request_counts_too(stock):
    outcome = play(stock, [Turn("Hm")], [("save_contact", {}), "Słucham."])

    assert outcome.stopped_saves == 1


# --- To samo zdanie dwa razy pod rząd ---


@pytest.mark.parametrize(
    ("reply", "problems"),
    [
        ("Zielonych aut teraz nie mamy. Zielonych aut teraz nie mamy.", 1),
        ("Zielonych aut teraz nie mamy. Mam czarne auto.", 0),
        ("Jest wolne. Czy pasuje? Jest wolne.", 0),
        ("Tak. Tak.", 0),
    ],
)
def test_sentence_said_twice_in_a_row_is_a_mistake(reply, problems):
    assert len(check_turn(Turn("Dzień dobry"), reply, [], [])) == problems


# --- Cisza po „Chwileczkę.” ---


@pytest.mark.parametrize(
    ("reply", "errors", "failed"),
    [
        (WAIT, ["APIConnectionError"], True),
        (f"{WAIT} ", ["APIConnectionError"], True),
        (f"{WAIT} Mam to auto.", ["APIConnectionError"], False),
        # Bez błędu usługi to błąd agenta, więc rozmowy nie wolno powtórzyć.
        (WAIT, [], False),
        (WAIT, ["APIStatusError -1"], False),
    ],
)
def test_wait_alone_is_not_an_answer(reply, errors, failed):
    outcome = Outcome(model_errors=[*errors])

    note_failure(outcome, reply, 0)

    assert outcome.model_failed is failed


# --- Niedziela to nie odmowa ---


@pytest.mark.parametrize(
    ("reply", "good"),
    [
        ("W niedzielę 3 stycznia o 10:00 jest wolne.", False),
        ("W niedzielę 3 stycznia o 10:00 jest zamknięte.", True),
        ("Niestety w niedzielę 3 stycznia o 10:00 salon nie pracuje.", True),
        ("Niedziela 3 stycznia, 10:00, jest niedostępna.", True),
    ],
)
def test_sunday_is_not_read_as_a_refusal(reply, good):
    asked = ["Jazda w niedzielę trzeciego stycznia o dziesiątej."]

    assert (find_wrong_terms(reply, asked, set()) == []) is good


# --- Termin podany przez program bez modelu ---


def test_soonest_term_said_without_the_model_is_known_to_the_checker(stock):
    soonest = Turn(
        "Kiedy najszybciej mogę się nią przejechać?",
        checks={"car": KIA, "day": "2027-01-04"},
        hears="4 stycznia.*9:00",
    )

    outcome = play(stock, [soonest], [])

    assert (outcome.problems, outcome.wrong_terms) == ([], [])


def test_wrong_soonest_term_said_without_the_model_is_severe(stock, monkeypatch):
    find = Booking.find_soonest
    wrong = {SAY: "Najbliższy wolny dzień to niedziela 3 stycznia. Wolne jest o 9:00."}
    monkeypatch.setattr(Booking, "find_soonest", lambda *one: find(*one) | wrong)
    soonest = Turn("Kiedy najszybciej mogę się nią przejechać?", hears="4 stycznia")

    outcome = play(stock, [soonest], [])

    assert outcome.wrong_terms
    assert outcome.problems


def test_soonest_term_from_an_earlier_turn_is_not_a_new_check(stock):
    soonest = Turn("Kiedy najszybciej mogę się nią przejechać?", hears="4 stycznia")
    later = Turn("A czy to auto ma hak?", checks={"car": KIA, "day": "2027-01-04"})

    outcome = play(stock, [soonest, later], ["Tego nie wiem."])

    assert any("tura 3: dane {}" in problem for problem in outcome.problems)
