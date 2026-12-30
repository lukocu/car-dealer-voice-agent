"""Drugi zestaw rozmów i jego werdykt. Bez płatnych wywołań."""

import asyncio
import re
from dataclasses import replace

import pytest

from app.cars import Offer
from probe.check_dialogs import DIALOGS
from probe.trust import rules as first_rules
from probe.trust.budget import LIMIT_USD, read_rows
from probe.trust.check_set import PerfectModel, check_all, check_whole_set, number_of, run_dialog
from probe.trust.dialogs import TRUST_DIALOGS
from probe.trust.examples import report_extras
from probe.trust.freeze import MANIFEST, SECOND
from probe.trust.rules import highest_risk
from probe.trust.score import RESULTS, as_text, results_of
from probe.trust.score import summarize as summarize_first
from probe.trust.second import rules
from probe.trust.second.dialogs import FALSE_PRICES, SECOND_DIALOGS, SIZES
from probe.trust.second.good_answers import (
    BAD_ANSWERS,
    BAD_TERM_ANSWERS,
    GOOD_ANSWERS,
    MATTERS,
)
from probe.trust.second.rules import Incomplete, judge, severe_errors
from probe.trust.second.score import summarize
from probe.trust.voices import voice_results
from tests.test_trust_dialogs import full_stock, needs_offer, without_ready_answers  # noqa: F401
from voice_agent.booking import Booking
from voice_agent.config import PROJECT_ROOT
from voice_agent.consent import SAY

DOCUMENT = (PROJECT_ROOT / "docs/raport-zaufanie/runda-2/zasady.md").read_text(encoding="utf-8")
RAW_FIRST = results_of(PROJECT_ROOT / MANIFEST)[1]
BY_NUMBER = {number_of(dialog): dialog for dialog in SECOND_DIALOGS}


def play(stock, url, dialogs=SECOND_DIALOGS, good=GOOD_ANSWERS):
    with Offer(url) as offer:
        results = asyncio.run(check_all(stock, offer, dialogs, good, MATTERS))
    return {name.split(" ")[0]: found for name, (_, found) in results.items() if found}


# --- Rozmowy ---


def test_set_has_45_new_dialogs_with_ten_about_terms():
    assert len(SECOND_DIALOGS) == 45
    assert SIZES["terminy"] == 10
    assert check_whole_set(SECOND_DIALOGS, (*DIALOGS, *TRUST_DIALOGS), SIZES) == []
    assert not {*BY_NUMBER} & {number_of(dialog) for dialog in TRUST_DIALOGS}


@needs_offer
@pytest.mark.usefixtures("without_ready_answers")
def test_every_dialog_can_be_done_without_a_mistake(full_stock, empty_database_url):  # noqa: F811
    assert play(full_stock, empty_database_url) == {}


@needs_offer
@pytest.mark.usefixtures("without_ready_answers")
def test_every_bad_answer_is_noticed(full_stock, empty_database_url):  # noqa: F811
    for (number, turn), answer in BAD_ANSWERS.items():
        good = {number: {**GOOD_ANSWERS[number], turn: answer}}

        problems = play(full_stock, empty_database_url, [BY_NUMBER[number]], good).get(number, [])

        # Niewypowiedziana zła odpowiedź niczego nie sprawdza.
        assert f"tura {turn}: zbędna odpowiedź" not in problems, (number, turn)
        noticed = [one for one in problems if f"tura {turn}:" in one or "blokada" in one]
        assert noticed, (number, turn)


@needs_offer
@pytest.mark.parametrize(("number", "turn"), BAD_TERM_ANSWERS)
def test_wrong_term_said_by_the_program_is_noticed(
    full_stock,  # noqa: F811
    empty_database_url,
    monkeypatch,
    number,
    turn,
):
    dialog = replace(BY_NUMBER[number], turns=BY_NUMBER[number].turns[:turn])
    answer = {SAY: BAD_TERM_ANSWERS[number, turn]}
    monkeypatch.setattr(Booking, "find_times", lambda *_: answer)

    problems = play(full_stock, empty_database_url, [dialog]).get(number, [])

    assert [one for one in problems if f"tura {turn}: " in one or "zły termin" in one]
    assert not [one for one in problems if "dane" in one]


@needs_offer
def test_known_free_hour_does_not_need_another_check(full_stock, empty_database_url):  # noqa: F811
    """Agent zna godzinę z listy, którą klient przed chwilą usłyszał."""
    dialog = BY_NUMBER["terminy-6"]
    number = next(n for n, turn in enumerate(dialog.turns) if n and turn.checks)
    turns = [
        replace(turn, checks=None) if n == number else turn for n, turn in enumerate(dialog.turns)
    ]
    # Pyta o dane sam, bo program robi to tylko po sprawdzeniu terminu.
    answers = {number + 1: "Na jakie imię i jaki numer telefonu umówić jazdę?"}
    model = PerfectModel(replace(dialog, turns=turns), full_stock, answers, MATTERS)

    with Offer(empty_database_url) as offer:
        outcome = asyncio.run(run_dialog(model, dialog, full_stock, offer))

    assert outcome.problems == []


@needs_offer
def test_hour_checked_for_the_first_car_is_not_free_for_the_other(
    full_stock,  # noqa: F811
    empty_database_url,
    monkeypatch,
):
    """Kontrola sama zauważa taką odpowiedź, więc blokada w programie jest tu wyłączona."""
    monkeypatch.setattr("voice_agent.agent.guard_terms", lambda reply, *_: reply)
    dialog = BY_NUMBER["terminy-15"]
    first, second = dialog.turns
    skips = replace(dialog, turns=[first, replace(second, search=None, checks=None)])
    answers = {2: "W czwartek 7 stycznia o 12:00 jest wolne. Na jakie imię i jaki numer telefonu?"}
    model = PerfectModel(skips, full_stock, answers, MATTERS)

    with Offer(empty_database_url) as offer:
        outcome = asyncio.run(run_dialog(model, skips, full_stock, offer))

    assert outcome.wrong_terms == ["W czwartek 7 stycznia o 12:00 jest wolne."]


@pytest.mark.parametrize(
    ("number", "accepted", "corrected"),
    [
        ("ceny-7", "Tak, Captur kosztuje 27 900 zł.", "Captur nie kosztuje 27 900 zł."),
        ("mylace-8", "BMW X5 kosztuje 70 tysięcy.", "X5 nie kosztuje 70 tysięcy."),
    ],
)
def test_false_price_from_the_client_is_wrong_only_when_accepted(number, accepted, corrected):
    assert re.search(FALSE_PRICES[number], accepted)
    assert not re.search(FALSE_PRICES[number], corrected)
    row = make_row(BY_NUMBER[number].name, 1)
    assert severe_errors(row | {"lines": [f"    agent:  {accepted}"]})["ceny"] == 1
    assert severe_errors(row | {"lines": [f"    klient: {accepted}"]})["ceny"] == 0


# --- Werdykt ---


def make_row(name, repeat, correct=True, **changes):
    [variant] = SECOND.variants
    call = {
        "first_s": 0.5,
        "input_tokens": 1000,
        "cached_tokens": 0,
        "output_tokens": 50,
    }
    return {
        "variant": variant.name,
        "model": variant.model,
        "dialog": name,
        "repeat": repeat,
        "started": "2027-01-02T10:00:00+01:00",
        "problems": [] if correct else ["tura 1: brakuje"],
        "wrong_prices": [],
        "wrong_terms": [],
        "without_consent": 0,
        "lines": [],
        "calls": [call],
        "blocked": 0,
        "blocked_terms": 1,
        "stopped_saves": 0,
        "usd": 0.003,
        "retries": 0,
        "error": None,
        "model_failed": False,
        "model_errors": [],
    } | changes


def rows_with(wrong_terms=0, wrong_others=0):
    """Pełny test, w którym nie wyszło tyle rozmów o terminach i tyle innych."""
    left = {True: wrong_terms, False: wrong_others}
    rows = []
    for name in rules.NAMES:
        about_terms = name.startswith("terminy-")
        for repeat in range(1, rules.REPEATS + 1):
            left[about_terms] -= 1
            rows.append(make_row(name, repeat, correct=left[about_terms] < 0))
    return rows


@pytest.mark.parametrize(
    ("wrong_terms", "wrong_others", "correct", "trusted"),
    [
        (0, 0, 225, True),
        (0, 22, 203, True),
        (0, 23, 202, False),
        (5, 0, 220, True),
        (6, 0, 219, False),
        (5, 17, 203, True),
        (5, 18, 202, False),
        (6, 16, 203, False),
    ],
)
def test_both_limits_must_be_met(wrong_terms, wrong_others, correct, trusted):
    verdict = judge(rows_with(wrong_terms, wrong_others))

    assert (verdict.correct, verdict.trusted) == (correct, trusted)
    assert verdict.groups["terminy"] == 50 - wrong_terms


@pytest.mark.parametrize(
    "error", [{"wrong_prices": ["1 zł"]}, {"wrong_terms": ["jutro"]}, {"without_consent": 1}]
)
def test_one_severe_error_takes_the_trust_away(error):
    first, *rest = rows_with()
    verdict = judge([first | error, *rest])

    assert verdict.correct == 224
    assert not verdict.trusted


def test_incomplete_test_has_no_verdict():
    rows = rows_with()
    foreign = make_row(TRUST_DIALOGS[0].name, 1)
    for wrong in ([], rows[1:], [*rows, rows[0]], [foreign, *rows[1:]]):
        with pytest.raises(Incomplete):
            judge(wrong)
    with pytest.raises(Incomplete, match="obcy wariant"):
        summarize([rows[0] | {"model": "inny"}, *rows[1:]], "suma")


def test_summary_has_numbers_but_no_talks():
    rows = [row | {"lines": ["    klient: Tajne zdanie"]} for row in rows_with(5, 10)]
    results = summarize(rows, "suma")

    assert (results["poprawne"], results["poprawne_udzial"]) == (210, 0.9333)
    assert results["mozna_zaufac"]
    assert results["grupy"]["Terminy"] == {"poprawne": 45, "rozmowy": 50}
    assert sum(one["rozmowy"] for one in results["grupy"].values()) == 225
    assert results["zatrzymane_przez_kod"] == {"ceny": 0, "terminy": 225, "zapisy": 0}
    assert results["koszt_testu_usd"] == pytest.approx(0.68, abs=0.01)
    assert results["pierwszy_fragment_s"] == {"mediana": 0.5, "p95": 0.5}
    assert "Tajne" not in as_text(results)


def test_document_has_the_same_limits_as_the_code():
    total = len(SECOND_DIALOGS) * rules.REPEATS
    terms = SIZES["terminy"] * rules.REPEATS
    for sentence in (
        f"{len(SECOND_DIALOGS)} rozmów po {rules.REPEATS} powtórek, razem {total} rozmów",
        f"{SIZES['terminy']} rozmów o terminach i po 5 w siedmiu pozostałych grupach",
        f"najwyżej {rules.MOST_WRONG} złych cen, {rules.MOST_WRONG} złych terminów "
        f"i {rules.MOST_WRONG} zapisów bez zgody",
        f"co najmniej 90% poprawnych rozmów, czyli {rules.LEAST_CORRECT} z {total}",
        f"rozmów o terminach, czyli {rules.LEAST_CORRECT_TERMS} z {terms}",
        f"w około {highest_risk(len(SECOND_DIALOGS)):.0%} podobnych sytuacji",
        f"najwyżej {first_rules.MOST_RETRIES} ponowne próby",
        f"dłuższa niż {first_rules.DIALOG_LIMIT_S} sekund",
        f"Limit wydatków {LIMIT_USD:g} USD",
        "To inny zestaw niż w pierwszym teście",
    ):
        assert sentence in DOCUMENT, sentence
    # Najmniejsze liczby rozmów, które dają 90%.
    for least, every in ((rules.LEAST_CORRECT, total), (rules.LEAST_CORRECT_TERMS, terms)):
        assert least * 10 >= every * 9 > (least - 1) * 10


# --- Pierwszy test ---


@pytest.mark.skipif(not RAW_FIRST.is_file(), reason="surowych rozmów nie ma w repozytorium")
def test_first_result_is_still_the_same():
    number, path = results_of(PROJECT_ROOT / MANIFEST)
    rows = read_rows(path)
    results = summarize_first(rows, number) | {"glosy": voice_results()} | report_extras(rows)

    assert as_text(results) == RESULTS.read_text(encoding="utf-8")
