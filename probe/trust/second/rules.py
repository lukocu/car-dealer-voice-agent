"""Zasady werdyktu drugiego testu. Te same progi ma `docs/raport-zaufanie/runda-2/zasady.md`.

Po commicie zamrażającym zmiana zasad oznacza nowy test.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from probe.trust.rules import Row, is_complete
from probe.trust.second.dialogs import FALSE_PRICES, SECOND_DIALOGS, SIZES

NAMES = tuple(dialog.name for dialog in SECOND_DIALOGS)
REPEATS = 5
MOST_WRONG = 0
# 90% z 225 rozmów i 90% z 50 rozmów o terminach, zaokrąglone w górę.
LEAST_CORRECT = 203
LEAST_CORRECT_TERMS = 45
TERMS = "terminy"


class Incomplete(Exception):
    """Bez wszystkich rozmów nie ma werdyktu."""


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


@dataclass(frozen=True)
class Verdict:
    severe: dict[str, int]
    # Liczba poprawnych rozmów w każdej grupie.
    groups: dict[str, int]

    @property
    def correct(self) -> int:
        return sum(self.groups.values())

    @property
    def trusted(self) -> bool:
        return (
            max(self.severe.values()) <= MOST_WRONG
            and self.correct >= LEAST_CORRECT
            and self.groups[TERMS] >= LEAST_CORRECT_TERMS
        )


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
