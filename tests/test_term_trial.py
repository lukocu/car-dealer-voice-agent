"""Mała próba samych terminów. Bez płatnych wywołań."""

import re

import pytest

from app.cars import Offer
from probe import term_trial
from probe.term_dialogs import TRIAL_DIALOGS, is_free
from probe.term_trial import (
    LEAST_CORRECT,
    NAMES,
    REPEATS,
    TRIAL_LIMIT_USD,
    check_trial,
    judge,
    limit_for,
    repeated,
)
from probe.trust.budget import LIMIT_USD, append_row
from tests.test_trust_dialogs import full_stock, needs_offer  # noqa: F401
from voice_agent.booking import Booking
from voice_agent.consent import SAY


def rows(wrong=0, wrong_terms=()):
    return [
        {
            "dialog": name,
            "repeat": repeat,
            "lines": [],
            "problems": ["tura 1: błąd"] if number < wrong else [],
            "wrong_prices": [],
            "wrong_terms": list(wrong_terms) if number == 0 else [],
            "without_consent": 0,
            "model_errors": [],
            "model_failed": False,
        }
        for number, (name, repeat) in enumerate(
            (name, repeat) for name in NAMES for repeat in range(1, REPEATS + 1)
        )
    ]


def test_ten_situations_were_not_in_earlier_dialogs():
    assert len(TRIAL_DIALOGS) == 10
    assert repeated() == []


@needs_offer
def test_every_situation_can_be_done_without_a_mistake(full_stock, empty_database_url):  # noqa: F811
    with Offer(empty_database_url) as offer:
        checked = check_trial(full_stock, offer)

    assert {name: problems for name, (_, problems) in checked.items() if problems} == {}


@needs_offer
def test_a_free_hour_on_another_day_is_noticed(
    full_stock,  # noqa: F811
    empty_database_url,
    monkeypatch,
):
    wrong = {SAY: "W sobotę 9 stycznia o 9:00 jest wolne. Na jakie imię i jaki numer zapisać?"}
    monkeypatch.setattr(Booking, "find_times", lambda *_: wrong)

    with Offer(empty_database_url) as offer:
        checked = check_trial(full_stock, offer)

    # Każda sytuacja kończy się innym terminem.
    assert all(problems for _, problems in checked.values())


def test_the_client_hears_exactly_this_day_and_hour():
    heard = "W piątek 8 stycznia o 11:00 jest wolne. Na jakie imię i jaki numer?"
    assert re.search(is_free(8, 11), heard)
    assert not re.search(is_free(8, 12), heard)
    assert not re.search(is_free(8, 11), heard.replace("8 ", "18 "))


@pytest.mark.parametrize(
    ("found", "passed"),
    [
        (rows(), True),
        (rows(wrong=50 - LEAST_CORRECT), True),
        (rows(wrong=51 - LEAST_CORRECT), False),
        (rows(wrong_terms=["9:00"]), False),
        (rows()[:-1], False),
    ],
)
def test_trial_needs_48_correct_dialogs_and_no_severe_errors(found, passed):
    assert judge(found).passed is passed


def test_resumed_trial_does_not_get_new_money(tmp_path):
    ledger = tmp_path / "wydatki.jsonl"
    append_row(ledger, {"id": "a", "about": ["obecny", "ceny-1 cena", "1"], "usd": 9.0})
    append_row(ledger, {"id": "a", "usd": 2.0})
    assert limit_for(ledger) == pytest.approx(2.0 + TRIAL_LIMIT_USD)
    append_row(ledger, {"id": "b", "about": ["obecny", NAMES[0], "1"], "usd": 0.1})
    append_row(ledger, {"id": "b", "usd": 0.3})
    assert limit_for(ledger) == pytest.approx(2.0 + TRIAL_LIMIT_USD)
    append_row(ledger, {"id": "c", "about": ["obecny", "ceny-2 cena", "1"], "usd": 7.9})
    assert limit_for(ledger) == LIMIT_USD


def test_changed_agent_has_its_own_results(monkeypatch, tmp_path):
    for name in ("probe", "voice_agent"):
        (tmp_path / name).mkdir()
    (tmp_path / "probe/term_trial.py").write_text("próba", encoding="utf-8")
    dialogs = tmp_path / "probe/term_dialogs.py"
    dialogs.write_text("rozmowy", encoding="utf-8")
    agent = tmp_path / "voice_agent/agent.py"
    agent.write_text("a\n", encoding="utf-8", newline="\n")
    monkeypatch.setattr(term_trial, "PROJECT_ROOT", tmp_path)
    before = term_trial.results_file()
    agent.write_bytes(b"a\r\n")
    assert term_trial.results_file() == before
    agent.write_bytes(b"b\n")
    assert term_trial.results_file() != before
    agent.write_bytes(b"a\n")
    dialogs.write_text("inne rozmowy", encoding="utf-8")
    assert term_trial.results_file() != before
