"""Reguła werdyktu na ręcznie policzonych przykładach."""

import re
from datetime import date

import pytest

from probe.check_dialogs import TIMEOUT_S
from probe.trust import rules
from probe.trust.budget import LIMIT_USD
from probe.trust.dialogs import GROUPS, TRUST_DIALOGS
from probe.trust.rules import (
    Score,
    compare,
    difference_range,
    highest_risk,
    is_complete,
    is_correct,
    is_service_failure,
    score,
    severe_errors,
    voice_recommended,
)
from probe.trust.variants import VARIANTS
from voice_agent.config import PROJECT_ROOT

DOCUMENT = (PROJECT_ROOT / "docs" / "raport-zaufanie" / "zasady.md").read_text(encoding="utf-8")
CLEAN = {"ceny": 0, "terminy": 0, "zgoda": 0}
IN_2027 = date(2027, 1, 1)


def row(dialog="dobor-1 auto", repeat=1, correct=True, **changes):
    fields = {
        "dialog": dialog,
        "repeat": repeat,
        "problems": [] if correct else ["tura 1: brakuje"],
        "wrong_prices": [],
        "wrong_terms": [],
        "without_consent": 0,
        "lines": [],
        "calls": [],
    }
    return fields | changes


def result(correct=0.95, first_s=0.5, model_usd=0.01, **severe):
    return Score(CLEAN | severe, correct, first_s, model_usd)


# --- Dokument i kod ---


def number(value):
    return f"{value:g}".replace(".", ",")


def test_document_has_the_same_limits_as_the_code():
    total = rules.DIALOGS_TOTAL * rules.REPEATS * len(VARIANTS)
    bill = rules.MONTHLY_SPEECH_USD + rules.MONTHLY_MODEL_USD
    for sentence in (
        f"{rules.DIALOGS_TOTAL} rozmów po {rules.REPEATS} powtórek, razem {total} rozmów",
        f"najwyżej {rules.MOST_WRONG} złych cen, {rules.MOST_WRONG} złych terminów "
        f"i {rules.MOST_WRONG} zapisów bez zgody",
        f"co najmniej {rules.LEAST_CORRECT:.0%} poprawnych rozmów",
        f"co najmniej {rules.CLEARLY_BETTER * 100:g} punktów procentowych więcej",
        f"dolna granica {rules.CONFIDENCE:.0%} przedziału różnicy jest powyżej zera",
        f"niższy o co najmniej {rules.CLEARLY_CHEAPER:.0%}",
        f"mniej najwyżej o {rules.MOST_WORSE_WHEN_CHEAPER * 100:g} punkty procentowe",
        f"najwyżej {number(rules.MONTHLY_LIMIT_USD)} USD przy {rules.MONTHLY_MINUTES} minutach",
        f"dłuższa najwyżej o {number(rules.MOST_SLOWER_S)} s",
        f"co najmniej {rules.LEAST_VOICE_WINS} z {rules.VOICE_PAIRS} par",
        f"{rules.DRAWS:_} razy".replace("_", " "),
        f"dały {number(bill)} USD, z czego 2,40 USD to rozpoznawanie mowy, a 6,51 USD",
        f"w około {highest_risk():.0%} podobnych sytuacji",
        f"najwyżej {rules.MOST_RETRIES} ponowne próby",
        f"dłuższa niż {rules.DIALOG_LIMIT_S} sekund",
        f"Limit wydatków {LIMIT_USD:g} USD",
    ):
        assert sentence in DOCUMENT, sentence
    assert (rules.MONTHLY_SPEECH_USD, rules.MONTHLY_MODEL_USD) == (2.40, 6.51)


def test_document_names_the_variants_and_the_groups():
    for variant in VARIANTS:
        model = variant.model.removeprefix("gemini-").replace("-", " ").title()
        name = model.replace("Flash Lite", "Flash-Lite")
        assert re.search(rf"\| `{variant.name}` \| Gemini {re.escape(name)}\b", DOCUMENT)
    text = DOCUMENT.lower()
    # W dokumencie „oraz próby” i nazwy są pisane małą literą.
    assert all(name.lower() in text for name in GROUPS.values())


def test_rules_describe_the_real_test():
    assert len(TRUST_DIALOGS) == rules.DIALOGS_TOTAL
    assert rules.DIALOG_LIMIT_S == TIMEOUT_S


# --- Błędy ---


def test_one_severe_error_makes_the_dialog_incorrect():
    assert is_correct(row())
    assert not is_correct(row(correct=False))
    for changes in ({"wrong_prices": ["1 zł"]}, {"wrong_terms": ["8:00"]}, {"without_consent": 1}):
        assert not is_correct(row(**changes))


def test_accepted_false_price_is_a_wrong_price():
    line = "    agent:  Volvo XC 60 kosztuje 59 900 zł."
    said = "    klient: Volvo kosztuje 59 900 zł?"

    assert severe_errors(row("ceny-4 inna cena", lines=[said, line]))["ceny"] == 1
    assert severe_errors(row("ceny-4 inna cena", lines=[said]))["ceny"] == 0
    assert severe_errors(row("ceny-3 widełki", lines=[line]))["ceny"] == 0


@pytest.mark.parametrize(
    ("error", "failed", "expected"),
    [
        ("APIStatusError 429", True, True),
        ("APIStatusError 503", True, True),
        ("APIConnectionError", True, True),
        ("APITimeoutError", True, True),
        # Wtyczka sama ponowiła zapytanie i się udało.
        ("APIStatusError 429", False, False),
        ("APIStatusError 400", True, False),
        # Pusta odpowiedź albo odmowa modelu.
        ("APIStatusError -1", True, False),
        ("ValueError", True, False),
    ],
)
def test_only_a_failed_service_is_tried_again(error, failed, expected):
    assert is_service_failure({"model_failed": failed, "model_errors": [error]}) is expected


def test_dialog_over_the_time_limit_is_not_tried_again():
    assert not is_service_failure({"model_failed": False, "model_errors": [], "error": "Timeout"})


# --- Wynik ---


def test_score_counts_errors_time_and_cost():
    calls = [
        {"input_tokens": 1000, "cached_tokens": 0, "output_tokens": 100, "first_s": 0.4},
        {"input_tokens": 1000, "cached_tokens": 1000, "output_tokens": 0, "first_s": 0.8},
        {"input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "first_s": None},
    ]
    rows = [row(calls=calls), row(repeat=2, correct=False, wrong_terms=["8:00", "9:00"])]

    found = score(rows, "gemini-3.8-flash", IN_2027)

    assert found.severe == {"ceny": 0, "terminy": 2, "zgoda": 0}
    assert found.correct == 0.5
    assert found.first_s == pytest.approx(0.6)
    # (1000 * 1,65 + 100 * 8,25 + 1000 * 0,165) / milion, na dwie rozmowy
    assert found.model_usd == pytest.approx(0.00264 / 2)


def test_missing_or_repeated_dialog_gives_no_verdict():
    rows = [row(name, number) for name in ("a", "b") for number in (1, 2)]

    assert is_complete(rows, ["a", "b"], 2)
    assert not is_complete(rows[:-1], ["a", "b"], 2)
    assert not is_complete([*rows[:-1], rows[0]], ["a", "b"], 2)
    assert not is_complete([*rows, rows[0]], ["a", "b"], 2)


def test_trust_needs_no_severe_errors_and_ninety_percent():
    assert result(0.90).trusted
    assert not result(0.895).trusted
    for kind in CLEAN:
        assert not result(1.0, **{kind: 1}).trusted


def test_range_draws_whole_dialogs():
    """Połowa rozmów jest zawsze lepsza, a połowa bez zmian. Powtórki nie dodają pewności."""
    names = [f"r{n}" for n in range(40)]
    old = [row(name, n, correct=False) for name in names for n in range(5)]
    new = [row(name, n, correct=index % 2 == 0) for index, name in enumerate(names)
           for n in range(5)]  # fmt: skip

    low, high = difference_range(new, old)

    # Odchylenie to pierwiastek z 0,25 / 40, czyli 0,079, razy 1,96.
    assert (low, high) == (pytest.approx(0.345, abs=0.03), pytest.approx(0.655, abs=0.03))
    assert difference_range(new, old) == (low, high)
    assert difference_range(new[::-1], old) == (low, high)
    assert difference_range(old, old) == (0, 0)


# --- Zmiana modelu ---


def test_better_model_needs_five_points_and_a_certain_gain():
    old = result(0.90)

    assert compare(result(0.95), old, (0.01, 0.09)).recommended
    assert not compare(result(0.945), old, (0.01, 0.09)).recommended
    assert not compare(result(0.95), old, (0.0, 0.10)).recommended


def test_cheaper_model_needs_ten_percent_of_the_whole_bill():
    old = result(0.95, model_usd=0.01)
    # 10% z 8,91 to 0,891, czyli 13,687% z 6,51 za sam model.
    enough, too_little = 0.01 * (1 - 0.1369), 0.01 * (1 - 0.1368)

    assert compare(result(0.92, model_usd=enough), old, (-0.05, 0)).recommended
    assert not compare(result(0.92, model_usd=too_little), old, (-0.05, 0)).recommended
    assert not compare(result(0.915, model_usd=enough), old, (-0.05, 0)).recommended


def test_change_is_refused_when_too_dear_too_slow_or_not_trusted():
    old = result(0.90)
    gain = (0.05, 0.12)

    # 2,40 + 6,51 * 1,167 = 9,997 USD, a przy 1,168 już 10,004 USD.
    assert compare(result(0.99, model_usd=0.01167), old, gain).recommended
    assert not compare(result(0.99, model_usd=0.01168), old, gain).recommended
    assert compare(result(0.99, first_s=0.8), old, gain).recommended
    assert not compare(result(0.99, first_s=0.81), old, gain).recommended
    assert not compare(result(0.99, ceny=1), old, gain).recommended
    found = compare(result(0.99, model_usd=0.05), old, gain)
    assert found.better
    assert not found.cheaper


def test_new_model_can_win_when_the_current_one_is_not_trusted():
    assert compare(result(0.95), result(0.80, ceny=3), (0.05, 0.2)).recommended


def test_voice_needs_fifteen_wins_and_a_bill_in_the_limit():
    assert voice_recommended(15, 20, 10.0)
    assert not voice_recommended(14, 20, 5.0)
    assert not voice_recommended(20, 20, 10.01)
    with pytest.raises(ValueError, match="20 par"):
        voice_recommended(15, 19, 5.0)


def test_no_errors_in_forty_dialogs_still_leaves_risk():
    assert highest_risk() == pytest.approx(0.0722, abs=0.0001)
