"""Liczy wynik pełnego testu według zamrożonych zasad. Nic nie kosztuje.

uv run python -m probe.trust.score

Te same surowe rozmowy zawsze dają identyczny `results.json`. Są w nim tylko krótkie
wycinki rozmów z `probe/trust/examples.py`.
"""

import argparse
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from statistics import fmean, median
from typing import Any

from probe.trust.budget import read_rows
from probe.trust.corrections import CORRECTIONS, corrected
from probe.trust.dialogs import GROUPS, TRUST_DIALOGS
from probe.trust.examples import report_extras
from probe.trust.freeze import MANIFEST, digest
from probe.trust.rules import (
    MONTHLY_LIMIT_USD,
    MONTHLY_MINUTES,
    REPEATS,
    Row,
    compare,
    difference_range,
    highest_risk,
    is_complete,
    is_correct,
    is_service_failure,
    monthly_bill,
    score,
)
from probe.trust.run import RESULTS_DIR
from probe.trust.variants import VARIANTS
from probe.trust.voices import voice_results
from voice_agent.config import PROJECT_ROOT

RESULTS = PROJECT_ROOT / "docs" / "raport-zaufanie" / "results.json"
CURRENT = "obecny"
# Pokazuje, ile daje blokada, więc nie jest propozycją zmiany.
NOT_AN_OFFER = "bez-blokad"
# Rachunek miesięczny liczymy po podwyżce ceny.
PRICES_FROM = date(2027, 1, 1)
NAMES = tuple(dialog.name for dialog in TRUST_DIALOGS)


class Incomplete(Exception):
    """Bez wszystkich rozmów nie ma werdyktu."""


def percentile(values: Sequence[float], share: float) -> float:
    """Najmniejsza wartość, której nie przekracza podana część pomiarów."""
    return sorted(values)[math.ceil(share * len(values)) - 1]


def by_group(rows: Sequence[Row]) -> dict[str, float]:
    return {
        title: rounded(
            fmean(is_correct(row) for row in rows if row["dialog"].split("-")[0] == group)
        )
        for group, title in GROUPS.items()
        if any(row["dialog"].split("-")[0] == group for row in rows)
    }


def rounded(value: float) -> float:
    return round(value, 4)


def describe(rows: Sequence[Row], old: Sequence[Row], names: Sequence[str]) -> dict[str, Any]:
    """Wszystko, co raport mówi o jednym wariancie."""
    model = rows[0]["model"]
    result = score(rows, model, PRICES_FROM)
    before = score(old, old[0]["model"], PRICES_FROM)
    first = [call["first_s"] for row in rows for call in row["calls"]]
    first = [seconds for seconds in first if seconds is not None]
    correct = Counter(row["dialog"] for row in rows if is_correct(row))
    return {
        "model": model,
        "rozmowy": len(rows),
        "poprawne": sum(correct.values()),
        "poprawne_udzial": rounded(result.correct),
        "grozne_bledy": result.severe,
        "mozna_zaufac": result.trusted,
        "pierwszy_fragment_s": {
            "mediana": rounded(median(first)),
            "p95": rounded(percentile(first, 0.95)),
        },
        "rozmowa_usd": round(result.model_usd, 6),
        "miesiac_usd": round(monthly_bill(result, before), 2),
        "zatrzymane_przez_kod": {
            "ceny": sum(row["blocked"] for row in rows),
            "terminy": sum(row["blocked_terms"] for row in rows),
            "zapisy": sum(row["stopped_saves"] for row in rows),
        },
        "ponowne_proby": sum(row["retries"] for row in rows),
        "awarie_uslugi": sum(is_service_failure(row) for row in rows),
        "za_dlugie": sum(row["error"] == "TimeoutError" for row in rows),
        "grupy": by_group(rows),
        "rozmowy_poprawne": {name: correct[name] for name in names},
    }


def decide(new: Sequence[Row], old: Sequence[Row]) -> dict[str, Any]:
    change = compare(
        score(new, new[0]["model"], PRICES_FROM),
        score(old, old[0]["model"], PRICES_FROM),
        difference_range(new, old),
    )
    return {
        "roznica_poprawnych": rounded(change.gain),
        "przedzial_95": [rounded(end) for end in change.gain_range],
        "miesiac_usd": round(change.monthly_usd, 2),
        "wolniej_s": rounded(change.slower_s),
        "wyraznie_lepszy": change.better,
        "wyraznie_tanszy": change.cheaper,
        "zalecany": change.recommended,
    }


def changes_of(variants: Mapping[str, Sequence[Row]]) -> dict[str, Any]:
    return {
        name: decide(own, variants[CURRENT])
        for name, own in variants.items()
        if name not in (CURRENT, NOT_AN_OFFER)
    }


def after_corrections(
    variants: Mapping[str, Sequence[Row]], names: Sequence[str]
) -> dict[str, Any]:
    """Drugi wynik, bez zarzutów, które były błędem samej kontroli."""
    pairs = {name: [corrected(row) for row in own] for name, own in variants.items()}
    fixed = {name: [row for row, _ in own] for name, own in pairs.items()}
    results = {}
    for name, own in fixed.items():
        whole = describe(own, fixed[CURRENT], names)
        # Koszt i czas są te same co w pierwotnym wyniku.
        keep = ("poprawne", "poprawne_udzial", "grozne_bledy", "mozna_zaufac", "grupy")
        used = Counter(correction for _, found in pairs[name] for correction in found)
        results[name] = {key: whole[key] for key in keep} | {
            "poprawki": {key: used[key] for key in CORRECTIONS}
        }
    return {
        "opis": CORRECTIONS,
        "warianty": results,
        "zmiana_modelu": changes_of(fixed),
    }


def summarize(
    rows: Sequence[Row], manifest: str, names: Sequence[str] = NAMES, repeats: int = REPEATS
) -> dict[str, Any]:
    variants: Mapping[str, list[Row]] = {
        one.name: [row for row in rows if row["variant"] == one.name] for one in VARIANTS
    }
    missing = [name for name, own in variants.items() if not is_complete(own, names, repeats)]
    if missing or len(rows) != sum(map(len, variants.values())):
        raise Incomplete(f"Niepełny test, bez werdyktu: {', '.join(missing) or 'obcy wariant'}.")
    old = variants[CURRENT]
    days = sorted(row["started"][:10] for row in rows)
    return {
        "manifest": manifest,
        "dni": [days[0], days[-1]],
        "scenariusze": len(names),
        "powtorki": repeats,
        "koszt_testu_usd": round(sum(row["usd"] for row in rows), 2),
        "ceny_od": PRICES_FROM.isoformat(),
        "minuty_miesiecznie": MONTHLY_MINUTES,
        "limit_miesieczny_usd": MONTHLY_LIMIT_USD,
        "ryzyko_mimo_zera_bledow": rounded(highest_risk(len(names))),
        "warianty": {name: describe(own, old, names) for name, own in variants.items()},
        "zmiana_modelu": changes_of(variants),
        "po_poprawce_kontroli": after_corrections(variants, names),
    }


def as_text(results: Mapping[str, Any]) -> str:
    return json.dumps(results, ensure_ascii=False, indent=2) + "\n"


def results_of(manifest: Path) -> tuple[str, Path]:
    """Surowe rozmowy z testu, który ruszył z tym manifestem."""
    number = digest(manifest.read_bytes())
    return number, RESULTS_DIR / f"test-{number[:12]}.jsonl"


def main() -> int:
    number, path = results_of(PROJECT_ROOT / MANIFEST)
    rows = read_rows(path)
    results = summarize(rows, number) | {"glosy": voice_results()} | report_extras(rows)
    RESULTS.write_text(as_text(results), encoding="utf-8", newline="\n")
    fixed = results["po_poprawce_kontroli"]
    for title, part in (("Wynik", results), ("Po poprawce kontroli", fixed)):
        print(title)
        for name, one in part["warianty"].items():
            severe = sum(one["grozne_bledy"].values())
            verdict = "można zaufać" if one["mozna_zaufac"] else "NIE można zaufać"
            print(f"  {name}: {one['poprawne']} poprawnych, groźne błędy {severe}, {verdict}")
        for name, change in part["zmiana_modelu"].items():
            print(f"  {name}: {'zalecany' if change['zalecany'] else 'niezalecany'} {change}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        sys.exit(main())
    except Incomplete as error:
        sys.exit(f"BŁĄD  {error}")
