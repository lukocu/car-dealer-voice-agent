"""Podsumowanie rozmów próbnych: czas odpowiedzi i koszt. Nie łączy się z siecią.

Wszystkie rozmowy: uv run python -m probe.summarize
Od podanej godziny: uv run python -m probe.summarize 20261226-1500
"""

import argparse
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voice_agent.config import PROJECT_ROOT
from voice_agent.metrics import METRIC_NAMES, summarize

SESSIONS_DIR = PROJECT_ROOT / "probe-results" / "sessions"
MIN_REPLIES = 40
MAX_MEDIAN_S = 1.5
MAX_P95_S = 2.5
# Założenie planu: 100 rozmów po 5 minut.
MONTHLY_MINUTES = 500

# Ceny w USD, sprawdzone 2026-12-25:
# https://deepgram.com/pricing
# https://cloud.google.com/vertex-ai/generative-ai/pricing (region eu)
# https://cloud.google.com/text-to-speech/pricing
STT_PER_MINUTE = 0.0048
LLM_INPUT_PER_MILLION = 0.33
LLM_OUTPUT_PER_MILLION = 2.75
TTS_PER_MILLION_CHARACTERS = 30.0
TTS_FREE_CHARACTERS = 1_000_000


@dataclass(frozen=True)
class Usage:
    minutes: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    characters: int = 0


@dataclass(frozen=True)
class Cost:
    per_minute: float
    monthly_list: float
    monthly_after_free: float


def read_usage(rows: Iterable[dict[str, Any]]) -> Usage:
    models = [model for row in rows if row["type"] == "usage" for model in row["models"]]

    def total(kind: str, field: str) -> float:
        return sum(model[field] for model in models if model["type"] == kind)

    return Usage(
        # Rozpoznawanie mowy słucha przez całą rozmowę, więc mierzy jej długość.
        minutes=total("stt_usage", "audio_duration") / 60,
        input_tokens=int(total("llm_usage", "input_tokens")),
        output_tokens=int(total("llm_usage", "output_tokens")),
        characters=int(total("tts_usage", "characters_count")),
    )


def cost(usage: Usage) -> Cost | None:
    if not usage.minutes:
        return None
    model = (
        usage.input_tokens * LLM_INPUT_PER_MILLION + usage.output_tokens * LLM_OUTPUT_PER_MILLION
    ) / (1_000_000 * usage.minutes)
    characters = usage.characters / usage.minutes
    voice_price = TTS_PER_MILLION_CHARACTERS / 1_000_000
    per_minute = STT_PER_MINUTE + model + characters * voice_price
    paid_characters = max(0.0, characters * MONTHLY_MINUTES - TTS_FREE_CHARACTERS)
    return Cost(
        per_minute=per_minute,
        monthly_list=per_minute * MONTHLY_MINUTES,
        monthly_after_free=(STT_PER_MINUTE + model) * MONTHLY_MINUTES
        + paid_characters * voice_price,
    )


def load_sessions(directory: Path, since: str = "") -> dict[str, list[dict[str, Any]]]:
    """Rozmowy od podanej godziny. Pomija te, w których klient nic nie powiedział."""
    sessions = {
        path.stem: [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for path in sorted(directory.glob("*.jsonl"))
        if path.stem >= since
    }
    return {
        name: rows for name, rows in sessions.items() if any(r.get("role") == "user" for r in rows)
    }


def print_sessions(sessions: dict[str, list[dict[str, Any]]]) -> None:
    """Wiersz na rozmowę, w kolejności scenariusza."""
    print("nr  początek         minuty  pytania  przerwania  błędy  mediana")
    for number, (name, rows) in enumerate(sessions.items(), 1):
        asked = sum(row.get("role") == "user" for row in rows)
        interrupted = sum(row.get("interrupted", False) for row in rows)
        errors = sum(row["type"] == "error" for row in rows)
        times = [
            r["e2e_latency"]
            for r in rows
            if "e2e_latency" in r and not (r.get("search") or r.get("booking"))
        ]
        median = summarize(times).median
        print(
            f"{number:>2}  {name[:15]}  {read_usage(rows).minutes:>6.1f}  {asked:>7}  "
            f"{interrupted:>10}  {errors:>5}  " + (f"{median:.2f} s" if median else "brak")
        )
    print()


def report(rows: list[dict[str, Any]]) -> bool:
    """Wypisuje wynik rozmów. Zwraca, czy odpowiedzi jest dość do decyzji."""
    timed = [row for row in rows if "e2e_latency" in row]
    # Wynik szukania jest drugim zdaniem agenta, więc liczy się osobno.
    replies = summarize(
        [row["e2e_latency"] for row in timed if not (row.get("search") or row.get("booking"))]
    )
    fillers = summarize([row["e2e_latency"] for row in timed if row.get("filler")])
    found = summarize([row["e2e_latency"] for row in timed if row.get("search")])
    enough = replies.count >= MIN_REPLIES
    print(f"{replies.count} odpowiedzi (potrzeba {MIN_REPLIES})")
    if replies.median is not None and replies.p95 is not None:
        print(f"  mediana       {replies.median:.2f} s (cel do {MAX_MEDIAN_S} s)")
        print(f"  95% odpowiedzi do {replies.p95:.2f} s (cel do {MAX_P95_S} s)")
    if found.median is not None:
        print(f"  po sprawdzeniu oferty: {found.count} odpowiedzi, mediana {found.median:.2f} s")
    if fillers.median is not None:
        print(f"    wcześniej „Już sprawdzam” po {fillers.median:.2f} s")
    for name in METRIC_NAMES[1:]:
        stage = summarize([row[name] for row in rows if name in row])
        if stage.median is not None:
            print(f"    {name:<20} {stage.median:.2f} s, 95% do {stage.p95:.2f} s")
    interrupted = sum(row.get("interrupted", False) for row in rows)
    errors = sum(row["type"] == "error" for row in rows)
    blocked = sum(row["type"] == "price_blocked" for row in rows)
    print(f"  przerwane wypowiedzi agenta: {interrupted}, błędy usług: {errors}")
    print(f"  zdania zatrzymane przez blokadę cen: {blocked}")
    price = cost(read_usage(rows))
    if price:
        print(f"  minuta rozmowy {price.per_minute:.4f} USD")
        print(f"  {MONTHLY_MINUTES} minut miesięcznie {price.monthly_list:.2f} USD według cennika")
        print(f"  po darmowym limicie głosu {price.monthly_after_free:.2f} USD")
    return enough


def main(since: str = "") -> int:
    sessions = load_sessions(SESSIONS_DIR, since)
    if not sessions:
        print("Brak rozmów. Scenariusz jest w probe/browser-script.md")
        return 1
    print_sessions(sessions)
    return 0 if report([row for rows in sessions.values() for row in rows]) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("since", nargs="?", default="", help="początek, np. 20261226-1500")
    sys.exit(main(parser.parse_args().since))
