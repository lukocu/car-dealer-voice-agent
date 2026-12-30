"""Liczy wynik czwartego testu według zamrożonych zasad. Nic nie kosztuje.

uv run python -m probe.trust.fourth.score

W `results.json` są tylko liczby i nazwy scenariuszy, bez treści rozmów.
"""

import json
import math
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import date
from statistics import median
from typing import Any

from probe.check_dialogs import ModelCall
from probe.trust.budget import call_cost, read_rows
from probe.trust.dialogs import GROUPS
from probe.trust.fourth.dialogs import SIZES
from probe.trust.fourth.rules import NAMES, is_correct, judge
from probe.trust.freeze import FOURTH, digest
from probe.trust.rules import Row, highest_risk, is_service_failure
from probe.trust.run import RESULTS_DIR
from probe.trust.second.rules import REPEATS, Incomplete
from voice_agent.config import PROJECT_ROOT

RESULTS = PROJECT_ROOT / "docs" / "raport-zaufanie" / "runda-4" / "results.json"
# Jak w pierwszym teście koszt rozmowy liczymy po podwyżce ceny.
PRICES_FROM = date(2027, 1, 1)


def summarize(rows: Sequence[Row], manifest: str) -> dict[str, Any]:
    verdict = judge(rows)
    [variant] = FOURTH.variants
    if {(row["variant"], row["model"]) for row in rows} != {(variant.name, variant.model)}:
        raise Incomplete("W wynikach jest obcy wariant, bez werdyktu.")
    calls = [ModelCall(**call) for row in rows for call in row["calls"]]
    first = sorted(call.first_s for call in calls if call.first_s is not None)
    correct = Counter(row["dialog"] for row in rows if is_correct(row))
    days = sorted(row["started"][:10] for row in rows)
    return {
        "manifest": manifest,
        "dni": [days[0], days[-1]],
        "model": variant.model,
        "scenariusze": len(NAMES),
        "powtorki": REPEATS,
        "rozmowy": len(rows),
        "poprawne": verdict.correct,
        "poprawne_udzial": round(verdict.correct / len(rows), 4),
        "grozne_bledy": verdict.severe,
        "mozna_zaufac": verdict.trusted,
        "ryzyko_mimo_zera_bledow": round(highest_risk(len(NAMES)), 4),
        "grupy": {
            GROUPS[group]: {"poprawne": verdict.groups[group], "rozmowy": size * REPEATS}
            for group, size in SIZES.items()
        },
        "zatrzymane_przez_kod": {
            "ceny": sum(row["blocked"] for row in rows),
            "terminy": sum(row["blocked_terms"] for row in rows),
            "zapisy": sum(row["stopped_saves"] for row in rows),
        },
        "pierwszy_fragment_s": {
            "mediana": round(median(first), 4),
            "p95": round(first[math.ceil(0.95 * len(first)) - 1], 4),
        },
        "koszt_testu_usd": round(sum(row["usd"] for row in rows), 2),
        "ceny_od": PRICES_FROM.isoformat(),
        "rozmowa_usd": round(
            sum(call_cost(call, variant.model, PRICES_FROM) for call in calls) / len(rows), 6
        ),
        "ponowne_proby": sum(row["retries"] for row in rows),
        "awarie_uslugi": sum(is_service_failure(row) for row in rows),
        "za_dlugie": sum(row["error"] == "TimeoutError" for row in rows),
        "rozmowy_poprawne": {name: correct[name] for name in NAMES},
    }


def main() -> int:
    manifest = PROJECT_ROOT / FOURTH.manifest
    if not manifest.is_file():
        raise Incomplete("Czwarty test nie jest jeszcze zamrożony.")
    number = digest(manifest.read_bytes())
    results = summarize(read_rows(RESULTS_DIR / f"test-4-{number[:12]}.jsonl"), number)
    text = json.dumps(results, ensure_ascii=False, indent=2)
    RESULTS.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"{results['poprawne']}/{results['rozmowy']} poprawnych")
    print("można zaufać" if results["mozna_zaufac"] else "NIE można zaufać")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except Incomplete as error:
        sys.exit(f"BŁĄD  {error}")
