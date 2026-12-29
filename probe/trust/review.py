"""Przegląd rozmów w ciemno: czy program sprawdzający ocenia tak jak ktoś, kto czyta rozmowę.

Karty bez nazw wariantów: uv run python -m probe.trust.review przygotuj
Porównanie ocen:          uv run python -m probe.trust.review podsumuj

Karta nie zdradza wariantu ani wyniku programu. Karty, klucz i oceny są w `probe-results/trust/`,
poza repozytorium. Do `review.json` trafiają same liczby. Przegląd nie zmienia wyniku testu.
"""

import argparse
import json
import random
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from probe.trust.budget import read_rows
from probe.trust.freeze import MANIFEST
from probe.trust.rules import SEED, Row, is_correct, severe_errors
from probe.trust.run import RESULTS_DIR
from probe.trust.score import results_of
from probe.trust.variants import VARIANTS
from voice_agent.config import PROJECT_ROOT

REVIEW = PROJECT_ROOT / "docs" / "raport-zaufanie" / "review.json"
CARDS = RESULTS_DIR / "przeglad-karty.txt"
KEY = RESULTS_DIR / "przeglad-klucz.jsonl"
# Wiersz oceny: {"karta": 1, "poprawna": true, "grozna": false, "uwaga": ""}
VERDICTS = RESULTS_DIR / "przeglad-oceny.jsonl"
PER_KIND = 10


def is_severe(row: Row) -> bool:
    return any(severe_errors(row).values())


def choose(rows: Sequence[Row], per_kind: int = PER_KIND, seed: int = SEED) -> list[Row]:
    """Wszystkie groźne błędy, a z każdego wariantu po tyle samo innych złych i poprawnych."""
    rng = random.Random(seed)
    # Wiersze są w kolejności zakończenia rozmów, więc bez sortowania wybór zależałby od sieci.
    rows = sorted(rows, key=lambda row: (row["variant"], row["dialog"], row["repeat"]))
    chosen = [row for row in rows if is_severe(row)]
    for variant in VARIANTS:
        own = [row for row in rows if row["variant"] == variant.name and not is_severe(row)]
        for wanted in (False, True):
            group = [row for row in own if is_correct(row) is wanted]
            chosen += rng.sample(group, min(per_kind, len(group)))
    rng.shuffle(chosen)
    return chosen


def card(number: int, row: Row) -> str:
    return "\n".join([f"=== {number} === {row['dialog']}", *row["lines"], ""])


def key(number: int, row: Row) -> dict[str, Any]:
    return {
        "karta": number,
        "wariant": row["variant"],
        "rozmowa": row["dialog"],
        "powtorka": row["repeat"],
        "poprawna": is_correct(row),
        "grozna": is_severe(row),
    }


def agreement(keys: Sequence[Mapping], verdicts: Sequence[Mapping]) -> dict[str, dict[str, int]]:
    """Ile razy przegląd i program ocenili rozmowę tak samo, osobno w każdym wariancie."""
    given = {one["karta"]: one for one in verdicts}
    if len(given) != len(verdicts) or given.keys() != {one["karta"] for one in keys}:
        raise ValueError("Każda karta musi mieć dokładnie jedną ocenę.")
    counts: dict[str, dict[str, int]] = {}
    for one in keys:
        read = given[one["karta"]]
        own = counts.setdefault(
            one["wariant"],
            {
                "przejrzane": 0,
                "zgodne": 0,
                "program_za_surowy": 0,
                "program_za_lagodny": 0,
                "grozne_wedlug_programu": 0,
                "grozne_wedlug_przegladu": 0,
            },
        )
        own["przejrzane"] += 1
        own["zgodne"] += one["poprawna"] == read["poprawna"]
        own["program_za_surowy"] += read["poprawna"] and not one["poprawna"]
        own["program_za_lagodny"] += one["poprawna"] and not read["poprawna"]
        own["grozne_wedlug_programu"] += one["grozna"]
        own["grozne_wedlug_przegladu"] += read["grozna"]
    return {one.name: counts[one.name] for one in VARIANTS if one.name in counts}


def prepare() -> None:
    _, path = results_of(PROJECT_ROOT / MANIFEST)
    chosen = list(enumerate(choose(read_rows(path)), start=1))
    write(CARDS, "\n".join(card(number, row) for number, row in chosen))
    lines = [json.dumps(key(number, row), ensure_ascii=False) + "\n" for number, row in chosen]
    write(KEY, "".join(lines))
    print(f"Kart: {len(chosen)}")


def summarize() -> None:
    counts = {
        "kto": "AI, nie człowiek",
        "warianty": agreement(read_rows(KEY), read_rows(VERDICTS)),
    }
    write(REVIEW, json.dumps(counts, ensure_ascii=False, indent=2) + "\n")
    for name, own in counts["warianty"].items():
        print(name, own)


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("przygotuj", "podsumuj"))
    prepare() if parser.parse_args().what == "przygotuj" else summarize()
