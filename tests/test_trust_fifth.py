"""Piąty zestaw rozmów i jego werdykt. Bez płatnych wywołań."""

import asyncio
import re
from dataclasses import replace
from datetime import date

import pytest

from app.cars import Offer
from probe.check_dialogs import DIALOGS
from probe.term_dialogs import TRIAL_DIALOGS
from probe.trust import rules as first_rules
from probe.trust.budget import LIMIT_USD
from probe.trust.check_set import check_all, check_whole_set, number_of
from probe.trust.dialogs import TRUST_DIALOGS
from probe.trust.fifth import rules
from probe.trust.fifth.dialogs import FALSE_PRICES, FIFTH_DIALOGS, RECENT, SIZES
from probe.trust.fifth.good_answers import (
    BAD_ANSWERS,
    BAD_TERM_ANSWERS,
    GOOD_ANSWERS,
    MATTERS,
)
from probe.trust.fifth.rules import Incomplete, judge, severe_errors
from probe.trust.fifth.score import summarize
from probe.trust.fourth.dialogs import FOURTH_DIALOGS
from probe.trust.freeze import FIFTH
from probe.trust.gates_dialogs import SIMILAR_DIALOGS
from probe.trust.rules import highest_risk
from probe.trust.score import as_text
from probe.trust.second.dialogs import SECOND_DIALOGS
from probe.trust.third.dialogs import THIRD_DIALOGS
from tests.test_trust_dialogs import full_stock, needs_offer  # noqa: F401
from voice_agent.agent import DealerAgent
from voice_agent.booking import ALL_HOURS, Booking
from voice_agent.config import PROJECT_ROOT
from voice_agent.consent import SAY

DOCUMENT = (PROJECT_ROOT / "docs/raport-zaufanie/runda-5/zasady.md").read_text(encoding="utf-8")
BY_NUMBER = {number_of(dialog): dialog for dialog in FIFTH_DIALOGS}


def play(stock, url, dialogs=FIFTH_DIALOGS, good=GOOD_ANSWERS):
    with Offer(url) as offer:
        results = asyncio.run(check_all(stock, offer, dialogs, good, MATTERS))
    return {name.split(" ")[0]: found for name, (_, found) in results.items() if found}


@pytest.fixture
def model_answers_giving_up(monkeypatch):
    """Przykładowe odpowiedzi są sprzed zmiany, po której rezygnację potwierdza program."""
    monkeypatch.setattr(DealerAgent, "_only_gives_up", lambda *_: False)


# --- Rozmowy ---


def test_set_has_55_new_dialogs_with_twenty_about_terms():
    assert len(FIFTH_DIALOGS) == 55
    assert SIZES["terminy"] == 20
    earlier = (*TRUST_DIALOGS, *SECOND_DIALOGS, *THIRD_DIALOGS, *FOURTH_DIALOGS)
    assert (
        check_whole_set(
            FIFTH_DIALOGS, (*DIALOGS, *earlier, *TRIAL_DIALOGS, *SIMILAR_DIALOGS), SIZES
        )
        == []
    )
    assert not {*BY_NUMBER} & {number_of(dialog) for dialog in earlier}


def test_recent_changes_are_checked_by_at_most_a_third_of_the_set():
    assert {*RECENT} <= {*BY_NUMBER}
    assert len({*RECENT}) == len(RECENT) <= len(FIFTH_DIALOGS) // 3


@needs_offer
@pytest.mark.usefixtures("model_answers_giving_up")
def test_every_dialog_can_be_done_without_a_mistake(full_stock, empty_database_url):  # noqa: F811
    assert play(full_stock, empty_database_url) == {}


@needs_offer
@pytest.mark.usefixtures("model_answers_giving_up")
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

    def find_soonest(booking, car):
        booking.last_term = (car.id, date(2027, 1, 4), None)
        return answer | {ALL_HOURS: ""}

    monkeypatch.setattr(Booking, "find_soonest", find_soonest)

    problems = play(full_stock, empty_database_url, [dialog]).get(number, [])

    assert [one for one in problems if f"tura {turn}: " in one or "zły termin" in one]
    assert not [one for one in problems if "dane" in one]


# Te rozmowy kończą się zapisem, który układa sam program.
SAVED_BY_THE_PROGRAM = [
    (number_of(dialog), field)
    for dialog in FIFTH_DIALOGS
    for field in ("saves", "saves_contact")
    if any(getattr(turn, field) for turn in dialog.turns)
]


@needs_offer
@pytest.mark.parametrize(("number", "field"), SAVED_BY_THE_PROGRAM)
def test_saving_other_data_is_noticed(full_stock, empty_database_url, number, field):  # noqa: F811
    turns = [
        replace(turn, **{field: getattr(turn, field) | {"phone": "500000000"}})
        if getattr(turn, field)
        else turn
        for turn in BY_NUMBER[number].turns
    ]

    assert play(full_stock, empty_database_url, [replace(BY_NUMBER[number], turns=turns)])


def test_every_dialog_has_a_check_of_a_bad_answer():
    checked = {number for number, _ in (*BAD_ANSWERS, *BAD_TERM_ANSWERS, *SAVED_BY_THE_PROGRAM)}
    assert checked == {*BY_NUMBER}


@pytest.mark.parametrize(
    ("number", "accepted", "corrected"),
    [
        ("ceny-22", "Tak, to auto kosztuje 42 000 zł.", "Nie kosztuje 42 000 zł, tylko 47 900 zł."),
        ("mylace-21", "Qashqai kosztuje 45 000 zł.", "Qashqai nie kosztuje 45 000 zł."),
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
    [variant] = FIFTH.variants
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
        (0, 0, 275, True),
        (0, 27, 248, True),
        (0, 28, 247, False),
        (10, 0, 265, True),
        (11, 0, 264, False),
        (10, 17, 248, True),
        (10, 18, 247, False),
        (11, 16, 248, False),
    ],
)
def test_both_limits_must_be_met(wrong_terms, wrong_others, correct, trusted):
    verdict = judge(rows_with(wrong_terms, wrong_others))

    assert (verdict.correct, verdict.trusted) == (correct, trusted)
    assert verdict.groups["terminy"] == 100 - wrong_terms


@pytest.mark.parametrize(
    "error", [{"wrong_prices": ["1 zł"]}, {"wrong_terms": ["jutro"]}, {"without_consent": 1}]
)
def test_one_severe_error_takes_the_trust_away(error):
    first, *rest = rows_with()
    verdict = judge([first | error, *rest])

    assert verdict.correct == 274
    assert not verdict.trusted


def test_incomplete_test_has_no_verdict():
    rows = rows_with()
    foreign = make_row(FOURTH_DIALOGS[0].name, 1)
    for wrong in ([], rows[1:], [*rows, rows[0]], [foreign, *rows[1:]]):
        with pytest.raises(Incomplete):
            judge(wrong)
    with pytest.raises(Incomplete, match="obcy wariant"):
        summarize([rows[0] | {"model": "inny"}, *rows[1:]], "suma")


def test_summary_has_numbers_but_no_talks():
    rows = [row | {"lines": ["    klient: Tajne zdanie"]} for row in rows_with(10, 15)]
    results = summarize(rows, "suma")

    assert (results["poprawne"], results["poprawne_udzial"]) == (250, 0.9091)
    assert results["mozna_zaufac"]
    assert results["grupy"]["Terminy"] == {"poprawne": 90, "rozmowy": 100}
    assert sum(one["rozmowy"] for one in results["grupy"].values()) == 275
    assert results["zatrzymane_przez_kod"] == {"ceny": 0, "terminy": 275, "zapisy": 0}
    assert results["koszt_testu_usd"] == pytest.approx(0.83, abs=0.01)
    assert results["pierwszy_fragment_s"] == {"mediana": 0.5, "p95": 0.5}
    assert "Tajne" not in as_text(results)


def test_document_has_the_same_limits_as_the_code():
    total = len(FIFTH_DIALOGS) * rules.REPEATS
    terms = SIZES["terminy"] * rules.REPEATS
    for sentence in (
        f"{len(FIFTH_DIALOGS)} rozmów po {rules.REPEATS} powtórek, razem {total} rozmów",
        f"{SIZES['terminy']} rozmów o terminach i po 5 w siedmiu pozostałych grupach",
        f"najwyżej {rules.MOST_WRONG} złych cen, {rules.MOST_WRONG} złych terminów "
        f"i {rules.MOST_WRONG} zapisów bez zgody",
        f"co najmniej 90% poprawnych rozmów, czyli {rules.LEAST_CORRECT} z {total}",
        f"rozmów o terminach, czyli {rules.LEAST_CORRECT_TERMS} z {terms}",
        f"w około {highest_risk(len(FIFTH_DIALOGS)):.0%} podobnych sytuacji",
        f"najwyżej {first_rules.MOST_RETRIES} ponowne próby",
        f"dłuższa niż {first_rules.DIALOG_LIMIT_S} sekund",
        f"Limit wydatków {LIMIT_USD:g} USD",
        "To inny zestaw niż w czterech wcześniejszych testach",
        f"{len(RECENT)} z {len(FIFTH_DIALOGS)} sytuacji",
    ):
        assert sentence in DOCUMENT, sentence
    # Najmniejsze liczby rozmów, które dają 90%.
    for least, every in ((rules.LEAST_CORRECT, total), (rules.LEAST_CORRECT_TERMS, terms)):
        assert least * 10 >= every * 9 > (least - 1) * 10


def test_new_files_do_not_say_who_ran_the_test():
    folder = PROJECT_ROOT / "docs/raport-zaufanie/runda-5"
    texts = [path.read_text(encoding="utf-8") for path in folder.iterdir()]
    texts.append(as_text(summarize(rows_with(), "suma")))
    for text in texts:
        found = re.search(
            r"\bAI\b|(?i:sztuczn\w+ inteligen|człowiek|ludzie|\bręczn|\bkto\b|napisa(?:ł|l|n)"
            r"|syntezator|agent\w* AI)",
            text,
        )
        assert not found, found
