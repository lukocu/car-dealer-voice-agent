"""Zasady werdyktu trzeciego testu. Te same progi ma `docs/raport-zaufanie/runda-3/zasady.md`.

Progi i warunki werdyktu są z drugiego testu. Nowe są tylko rozmowy. Po commicie zamrażającym
zmiana zasad oznacza nowy test.
"""

import re
from collections import Counter
from collections.abc import Sequence

from probe.trust.rules import Row, is_complete
from probe.trust.second.rules import LEAST_CORRECT as LEAST_CORRECT
from probe.trust.second.rules import LEAST_CORRECT_TERMS as LEAST_CORRECT_TERMS
from probe.trust.second.rules import MOST_WRONG as MOST_WRONG
from probe.trust.second.rules import REPEATS, Incomplete, Verdict
from probe.trust.third.dialogs import FALSE_PRICES, SIZES, THIRD_DIALOGS

NAMES = tuple(dialog.name for dialog in THIRD_DIALOGS)


def severe_errors(row: Row) -> dict[str, int]:
    pattern = FALSE_PRICES.get(row["dialog"].split(" ")[0])
    replies = [line for line in row["lines"] if line.startswith("    agent:  ")]
    accepted = sum(bool(pattern and re.search(pattern, line)) for line in replies)
    return {
        "ceny": len(row["wrong_prices"]) + accepted,
        "terminy": len(row["wrong_terms"]),
        "zgoda": row["without_consent"],
    }


def is_correct(row: Row) -> bool:
    return not row["problems"] and not any(severe_errors(row).values())


def judge(rows: Sequence[Row]) -> Verdict:
    """Zgłasza `Incomplete`, gdy brakuje choć jednej rozmowy albo jest obca."""
    if not is_complete(rows, NAMES, REPEATS):
        raise Incomplete("Niepełny test, bez werdyktu.")
    severe = [severe_errors(row) for row in rows]
    correct = Counter(row["dialog"].split("-")[0] for row in rows if is_correct(row))
    return Verdict(
        severe={kind: sum(one[kind] for one in severe) for kind in severe[0]},
        groups={group: correct[group] for group in SIZES},
    )
