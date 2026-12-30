"""Zasady werdyktu piątego testu. Te same progi ma `docs/raport-zaufanie/runda-5/zasady.md`.

Progi i definicje błędów są takie same jak w czwartym teście. Po commicie zamrażającym zmiana
zasad oznacza nowy test.
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from probe.trust.fifth.dialogs import FALSE_PRICES, FIFTH_DIALOGS, SIZES
from probe.trust.rules import Row, is_complete
from probe.trust.second.rules import MOST_WRONG as MOST_WRONG
from probe.trust.second.rules import REPEATS, Incomplete

NAMES = tuple(dialog.name for dialog in FIFTH_DIALOGS)
# 90% z 275 rozmów i osobno 90% ze 100 rozmów o terminach.
LEAST_CORRECT = 248
LEAST_CORRECT_TERMS = 90


@dataclass(frozen=True)
class Verdict:
    severe: Mapping[str, int]
    groups: Mapping[str, int]

    @property
    def correct(self) -> int:
        return sum(self.groups.values())

    @property
    def trusted(self) -> bool:
        return (
            all(count <= MOST_WRONG for count in self.severe.values())
            and self.correct >= LEAST_CORRECT
            and self.groups["terminy"] >= LEAST_CORRECT_TERMS
        )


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
