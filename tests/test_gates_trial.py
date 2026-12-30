"""Mała próba po poprawkach z czwartego testu. Bez płatnych wywołań."""

from collections import Counter

import pytest

from app.cars import Offer
from probe.term_trial import results_file
from probe.trust import gates_trial
from probe.trust.budget import LIMIT_USD, append_row
from probe.trust.dialogs import group_of
from probe.trust.fourth.dialogs import FOURTH_DIALOGS
from probe.trust.gates_dialogs import FIXED, GATES_DIALOGS, SIZES
from probe.trust.gates_trial import (
    FILES,
    LEAST_CORRECT,
    NAMES,
    REPEATS,
    RESULTS_DIR,
    TRIAL_LIMIT_USD,
    check_trial,
    judge,
    repeated,
)
from tests.test_trust_dialogs import full_stock, needs_offer  # noqa: F401
from voice_agent.booking import Booking
from voice_agent.config import PROJECT_ROOT
from voice_agent.consent import SAY


def rows(wrong=0, wrong_terms=(), failed=False):
    return [
        {
            "dialog": name,
            "repeat": repeat,
            "lines": [],
            "problems": ["tura 1: błąd"] if number < wrong else [],
            "wrong_prices": [],
            "wrong_terms": list(wrong_terms) if number == 0 else [],
            "without_consent": 0,
            "model_errors": ["APIConnectionError"] if failed else [],
            "model_failed": failed,
        }
        for number, (name, repeat) in enumerate(
            (name, repeat) for name in NAMES for repeat in range(1, REPEATS + 1)
        )
    ]


def test_trial_has_eight_fixed_and_twelve_similar_situations():
    assert Counter(map(group_of, GATES_DIALOGS)) == SIZES
    assert len(GATES_DIALOGS) * REPEATS == 100
    assert repeated() == []


def test_fixed_situations_are_the_ones_from_the_fourth_test():
    fourth = {dialog.name.split(" ")[0]: dialog for dialog in FOURTH_DIALOGS}

    for name, dialog in zip(FIXED, GATES_DIALOGS, strict=False):
        assert dialog.turns == fourth[name].turns
        # Koszt i wyniki próby nie mogą się pomylić z czwartym testem.
        assert dialog.name not in {one.name for one in FOURTH_DIALOGS}


@needs_offer
def test_every_situation_can_be_done_without_a_mistake(full_stock, empty_database_url):  # noqa: F811
    with Offer(empty_database_url) as offer:
        checked = check_trial(full_stock, offer)

    assert len(checked) == 20
    assert {name: problems for name, (_, problems) in checked.items() if problems} == {}


@needs_offer
def test_a_wrong_term_is_noticed_in_every_situation_about_a_drive(
    full_stock,  # noqa: F811
    empty_database_url,
    monkeypatch,
):
    wrong = {SAY: "W sobotę 9 stycznia o 9:00 jest wolne. Na jakie imię i jaki numer zapisać?"}
    monkeypatch.setattr(Booking, "find_times", lambda *_: wrong)
    monkeypatch.setattr(Booking, "find_soonest", lambda *_: wrong)

    with Offer(empty_database_url) as offer:
        checked = check_trial(full_stock, offer)

    drives = {one.name for one in GATES_DIALOGS if any(turn.checks for turn in one.turns)}
    assert len(drives) == 15
    assert drives == {name for name, (_, problems) in checked.items() if problems}


@pytest.mark.parametrize(
    ("found", "passed"),
    [
        (rows(), True),
        (rows(wrong=100 - LEAST_CORRECT), True),
        (rows(wrong=101 - LEAST_CORRECT), False),
        (rows(wrong_terms=["9:00"]), False),
        (rows()[:-1], False),
        (rows(failed=True), False),
    ],
)
def test_trial_needs_95_correct_dialogs_and_no_severe_errors(found, passed):
    assert judge(found).passed is passed


def test_trial_has_its_own_limit_and_the_shared_one(tmp_path, monkeypatch):
    ledger = tmp_path / "wydatki.jsonl"
    monkeypatch.setattr(gates_trial, "LEDGER", ledger)
    append_row(ledger, {"id": "a", "about": ["obecny", FOURTH_DIALOGS[0].name, "1"], "usd": 2.0})
    assert gates_trial.plan().limit == pytest.approx(2.0 + TRIAL_LIMIT_USD)
    # Wznowiona próba nie dostaje nowej kwoty.
    append_row(ledger, {"id": "b", "about": ["obecny", NAMES[0], "1"], "usd": 0.3})
    assert gates_trial.plan().limit == pytest.approx(2.0 + TRIAL_LIMIT_USD)
    append_row(ledger, {"id": "c", "about": ["obecny", "ceny-2 cena", "1"], "usd": 7.9})
    assert gates_trial.plan().limit == LIMIT_USD


def test_results_stay_in_their_own_folder_outside_the_repository():
    assert all((PROJECT_ROOT / path).is_file() for path in FILES)
    assert results_file(FILES, RESULTS_DIR).parent == RESULTS_DIR != results_file().parent
    assert "probe-results/" in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")


def test_without_the_switch_nothing_paid_runs(monkeypatch):
    class NoOffer:
        def __init__(self, _):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

    def paid(*_):
        raise AssertionError("płatne wywołanie")

    checked = {}
    monkeypatch.setattr(gates_trial, "load_database_url", lambda: "")
    monkeypatch.setattr(gates_trial, "Offer", NoOffer)
    monkeypatch.setattr(gates_trial, "read_stock", lambda _: [])
    monkeypatch.setattr(gates_trial, "check_trial", lambda *_: checked)
    monkeypatch.setattr(gates_trial, "play_trial", paid)

    assert gates_trial.main(False) == 0
    # Błąd w scenariuszu zatrzymuje próbę, zanim cokolwiek będzie kosztować.
    checked["zła rozmowa"] = ([], ["tura 1: błąd"])
    assert gates_trial.main(True) == 1
