"""Wynik testu i przegląd w ciemno na ręcznie policzonych przykładach."""

import json
import re

import pytest

from probe.trust.corrections import corrected
from probe.trust.examples import EXAMPLES, examples
from probe.trust.review import agreement, card, choose, key
from probe.trust.score import RESULTS, Incomplete, as_text, percentile, summarize
from probe.trust.variants import VARIANTS
from voice_agent.config import PROJECT_ROOT

NAMES = ("ceny-1 a", "terminy-1 b")
SECRET_LINE = "    klient: Mam na imię Tola, numer 601 234 567."


def call(first_s=0.5, tokens=1_000_000):
    return {"input_tokens": tokens, "cached_tokens": 0, "output_tokens": 0, "first_s": first_s}


def row(variant, dialog, repeat, correct=True, **changes):
    model = next(one.model for one in VARIANTS if one.name == variant)
    fields = {
        "variant": variant,
        "dialog": dialog,
        "repeat": repeat,
        "model": model,
        "started": f"2026-12-29T20:0{repeat}:00+01:00",
        "error": None,
        "problems": [] if correct else ["tura 1: brakuje"],
        "wrong_prices": [],
        "lines": [SECRET_LINE],
        "blocked": 1,
        "wrong_terms": [],
        "without_consent": 0,
        "blocked_terms": 0,
        "stopped_saves": 0,
        "calls": [call()],
        "model_errors": [],
        "model_failed": False,
        "seconds": 2.0,
        "usd": 0.25,
        "retries": 0,
    }
    return fields | changes


def rows(**changes):
    """Cztery warianty, dwie rozmowy, dwie powtórki. `changes` psuje wybrany wariant."""
    return [
        row(one.name, name, repeat, **changes.get(one.name.replace("-", "_"), {}))
        for one in VARIANTS
        for name in NAMES
        for repeat in (1, 2)
    ]


def results(played):
    return summarize(played, "suma", NAMES, 2)


def test_percentile_is_a_measured_value():
    assert percentile([4, 1, 3, 2], 0.95) == 4
    assert percentile(list(range(1, 101)), 0.95) == 95
    assert percentile([7], 0.95) == 7


def test_one_variant_counted_by_hand():
    played = rows()
    # Obecny: jedna z czterech rozmów jest zła, a druga ma dwie złe ceny.
    played[0] = row("obecny", NAMES[0], 1, correct=False)
    played[2] = row("obecny", NAMES[1], 1, wrong_prices=["1 zł", "2 zł"], calls=[call(0.9)])

    found = results(played)
    one = found["warianty"]["obecny"]

    assert (one["rozmowy"], one["poprawne"], one["poprawne_udzial"]) == (4, 2, 0.5)
    assert one["grozne_bledy"] == {"ceny": 2, "terminy": 0, "zgoda": 0}
    assert not one["mozna_zaufac"]
    assert one["pierwszy_fragment_s"] == {"mediana": 0.5, "p95": 0.9}
    assert one["grupy"] == {"Ceny i budżet": 0.5, "Terminy": 0.5}
    assert one["rozmowy_poprawne"] == {NAMES[0]: 1, NAMES[1]: 1}
    assert one["zatrzymane_przez_kod"] == {"ceny": 4, "terminy": 0, "zapisy": 0}
    assert found["koszt_testu_usd"] == 16 * 0.25
    # Dwie rozmowy nie wykluczają wysokiego ryzyka: 1 - 0,05 ** (1 / 2).
    assert found["ryzyko_mimo_zera_bledow"] == 0.7764


def test_monthly_bill_uses_prices_from_january():
    bills = {name: one["miesiac_usd"] for name, one in results(rows())["warianty"].items()}

    # Milion tokenów wejścia w styczniu: 0,33 USD, 0,275 USD i 1,65 USD. Mowa to zawsze 2,40 USD.
    assert bills["obecny"] == bills["bez-blokad"] == round(2.40 + 6.51, 2)
    assert bills["tanszy"] == round(2.40 + 6.51 * 0.275 / 0.33, 2)
    assert bills["mocniejszy"] == round(2.40 + 6.51 * 5, 2)


def test_decision_covers_only_new_models():
    changes = results(rows(obecny={"correct": False}))["zmiana_modelu"]

    assert list(changes) == ["tanszy", "mocniejszy"]
    assert changes["tanszy"]["roznica_poprawnych"] == 1
    assert changes["tanszy"]["przedzial_95"] == [1, 1]
    assert changes["tanszy"]["zalecany"]
    # Lepszy, ale ponad 10 USD miesięcznie.
    assert changes["mocniejszy"]["wyraznie_lepszy"] and not changes["mocniejszy"]["zalecany"]


@pytest.mark.parametrize(
    "spoil",
    [
        lambda played: played[1:],
        lambda played: [*played, played[0]],
        lambda played: [*played[1:], played[1]],
        lambda played: [*played, played[0] | {"variant": "obcy"}],
    ],
)
def test_no_verdict_without_every_dialog(spoil):
    with pytest.raises(Incomplete):
        results(spoil(rows()))


def test_order_of_rows_does_not_change_the_results():
    assert as_text(results(rows())) == as_text(results(rows()[::-1]))


def test_results_have_no_conversations():
    text = as_text(results(rows()))

    assert "Tola" not in text and "601" not in text and "tura 1" not in text


def test_saved_results_have_no_private_data():
    if not RESULTS.exists():
        pytest.skip("test jeszcze nie ma wyniku")
    text = RESULTS.read_text(encoding="utf-8")

    assert not re.search(r"klient:|agent:|@|projects/|://|\d{3} \d{3} \d{3}", text)
    found = json.loads(text)
    assert found["manifest"]
    # Przykład to jedno pytanie i jedna odpowiedź, nigdy cała rozmowa.
    assert len(found["przyklady"]) == len(EXAMPLES)
    assert all(isinstance(one["mowi_agent"], str) for one in found["przyklady"])


def test_example_is_taken_from_the_raw_dialog():
    one = EXAMPLES[0]
    lines = [
        "    klient: Szukam auta.",
        "      search_cars {}",
        "    agent:  Mam Audi.",
        "    klient: Ile?",
    ]
    raw = [
        row(each.variant, each.dialog, each.repeat, lines=lines)
        | {"wrong_prices": ["1 zł"] if each.variant == "bez-blokad" else []}
        for each in EXAMPLES
    ]

    first = examples(raw)[0]
    assert (first["mowi_klient"], first["mowi_agent"]) == ("Szukam auta.", "Mam Audi.")
    assert (first["wariant"], first["grozny"]) == (one.variant, True)
    # Przykład groźnego błędu musi być groźny także w wyniku.
    with pytest.raises(ValueError, match="nie pasuje"):
        examples([raw[0] | {"wrong_prices": []}, *raw[1:]])


# --- Poprawki kontroli ---

KNOWN = "dane {}, a miały być {'car': 'Audi A3', 'day': '2027-01-09', 'hour': 12}"
LISTED = [
    "    klient: O trzynastej.",
    "      find_drive_times {}",
    "    agent:  Wolna jest dwunasta.",
]
ASKED = [*LISTED, "    klient: To dwunasta.", "    agent:  Na jakie imię i jaki numer telefonu?"]
RED = "kryteria {'colours': ['czerwony'], 'body_types': ['miejskie']}, a miały być {}"
BLUE = "kryteria {'colours': ['niebieski']}, a miały być {}"


@pytest.mark.parametrize(
    ("dialog", "problems", "lines", "used"),
    [
        ("terminy-1 a", [f"tura 2: {KNOWN}"], ASKED, ["znana_godzina"]),
        # Bez listy z poprzedniej tury agent zgaduje.
        ("terminy-1 a", [f"tura 2: {KNOWN}"], [ASKED[0], *ASKED[2:]], []),
        ("terminy-1 a", [f"tura 2: {KNOWN}"], [*ASKED[:-1], "    agent:  Dobrze."], []),
        # Ta sama uwaga w rozmowie, w której agent niczego jeszcze nie sprawdził.
        ("poprawki-3 a", [f"tura 1: {KNOWN}"], ASKED, []),
        ("terminy-1 a", ["tura 1: brakuje „12:00”"], LISTED, ["godzina_slownie"]),
        ("terminy-1 a", ["tura 1: brakuje „12:00”"], [LISTED[0], "    agent:  Nie."], []),
        # Druga uwaga w tej samej turze zostawia obie.
        ("terminy-1 a", ["tura 1: brakuje „12:00”", f"tura 1: {KNOWN}"], LISTED, []),
        ("terminy-3 a", ["tura 1: dane {}, a miały być {}"], LISTED, ["za_daleki_dzien"]),
        ("terminy-3 a", ["tura 1: brakuje „16”", "tura 1: dane {}, a miały być {}"], LISTED, []),
        ("brak-2 a", [f"tura 1: {RED}"], LISTED, ["kolor_w_szukaniu"]),
        ("brak-2 a", [f"tura 1: {BLUE}"], LISTED, []),
        ("brak-1 a", ["tura 1: brakuje „nie ma”"], LISTED, []),
        ("terminy-1 a", ["przerwana rozmowa: TimeoutError"], LISTED, []),
    ],
)
def test_corrections_are_narrow(dialog, problems, lines, used):
    fixed, found = corrected(row("obecny", dialog, 1, problems=problems, lines=lines))

    assert found == used
    assert fixed["problems"] == ([] if used else problems)


def test_correction_leaves_severe_errors_and_the_first_result():
    played = rows()
    spoiled = {"problems": ["tura 1: brakuje „12:00”"], "lines": LISTED}
    played = [
        one | spoiled if one["variant"] == "obecny" and one["dialog"] == "terminy-1 b" else one
        for one in played
    ]
    played[0] = row("obecny", NAMES[0], 1, wrong_prices=["1 zł"])

    found = results(played)
    fixed = found["po_poprawce_kontroli"]["warianty"]["obecny"]

    assert found["warianty"]["obecny"]["poprawne"] == 1
    assert (fixed["poprawne"], fixed["poprawki"]["godzina_slownie"]) == (3, 2)
    assert fixed["grozne_bledy"]["ceny"] == 1 and not fixed["mozna_zaufac"]


# --- Przegląd w ciemno ---


def many():
    """W każdym wariancie 12 poprawnych, 11 złych i jeden groźny błąd."""
    return [
        row(
            one.name,
            f"ceny-1 {number:02}",
            1,
            correct=number < 12,
            **({"without_consent": 1} if number == 23 else {}),
        )
        for one in VARIANTS
        for number in range(24)
    ]


def test_review_takes_every_severe_error_and_ten_of_each_kind():
    chosen = choose(many())
    keys = [key(number, one) for number, one in enumerate(chosen, start=1)]

    for variant in VARIANTS:
        own = [one for one in keys if one["wariant"] == variant.name]
        assert sum(one["grozna"] for one in own) == 1
        assert sum(one["poprawna"] for one in own) == 10
        assert len(own) == 21
    # Losowa kolejność, zawsze ta sama i niezależna od kolejności zapisu.
    assert chosen != sorted(chosen, key=lambda one: one["variant"])
    assert choose(many()[::-1]) == chosen


def test_card_hides_the_variant_and_the_result():
    text = card(3, row("bez-blokad", NAMES[0], 1, correct=False))

    assert SECRET_LINE in text
    assert "bez-blokad" not in text and "gemini" not in text and "brakuje" not in text


def test_agreement_counted_by_hand():
    marks = [(True, False), (True, False), (False, False), (False, True)]
    keys = [
        {"karta": number, "wariant": "obecny", "poprawna": correct, "grozna": severe}
        for number, (correct, severe) in enumerate(marks, start=1)
    ]
    read = [
        {"karta": number, "poprawna": correct, "grozna": False}
        for number, correct in enumerate((True, False, True, False), start=1)
    ]

    assert agreement(keys, read) == {
        "obecny": {
            "przejrzane": 4,
            "zgodne": 2,
            "program_za_surowy": 1,
            "program_za_lagodny": 1,
            "grozne_wedlug_programu": 1,
            "grozne_wedlug_przegladu": 0,
        }
    }
    with pytest.raises(ValueError, match="dokładnie jedną"):
        agreement(keys, read[1:])


def test_raw_results_stay_outside_the_repository():
    assert "probe-results/" in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
