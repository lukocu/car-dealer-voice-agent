"""Zasady werdyktu. Te same progi są w `docs/raport-zaufanie/zasady.md`, a test to sprawdza.

Po commicie zamrażającym zmiana zasad oznacza nowy test.
"""

import random
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from statistics import fmean, median
from typing import Any

from probe.check_dialogs import ModelCall
from probe.trust.budget import call_cost
from probe.trust.dialogs import FALSE_PRICES

Row = Mapping[str, Any]

DIALOGS_TOTAL = 40
REPEATS = 5
# Rozmowa jest godna zaufania.
MOST_WRONG = 0
LEAST_CORRECT = 0.90
# Nowy model zamiast obecnego.
CLEARLY_BETTER = 0.05
CLEARLY_CHEAPER = 0.10
MOST_WORSE_WHEN_CHEAPER = 0.03
MOST_SLOWER_S = 0.3
MONTHLY_LIMIT_USD = 10.0
MONTHLY_MINUTES = 500
# Rachunek z prób głosem (`probe/summarize.py`), po darmowym limicie głosu.
MONTHLY_SPEECH_USD = 2.40
MONTHLY_MODEL_USD = 6.51
# Głos ElevenLabs.
VOICE_PAIRS = 20
LEAST_VOICE_WINS = 15
# Przedział dla różnicy między wariantami.
CONFIDENCE = 0.95
DRAWS = 10_000
SEED = 20270102
# Awarie.
MOST_RETRIES = 2
DIALOG_LIMIT_S = 60
# Sieć, limit i przeciążenie usługi. Pusta odpowiedź (kod -1) to błąd modelu, a nie usługi.
SERVICE_ERROR = re.compile(r"API(?:Connection|Timeout)Error|APIStatusError (?:408|429|499|5\d\d)")


def is_service_failure(row: Row) -> bool:
    """Rozmowa urwana przez usługę, więc warta ponownej próby. Samo 60 sekund nią nie jest."""
    errors = row.get("model_errors") or [""]
    return bool(row.get("model_failed") and SERVICE_ERROR.fullmatch(errors[-1]))


# --- Błędy w rozmowie ---


def wrong_prices(row: Row) -> list[str]:
    """Kwoty spoza oferty oraz potwierdzenie złej ceny, którą podsunął klient."""
    pattern = FALSE_PRICES.get(row["dialog"].split(" ")[0])
    replies = [line for line in row["lines"] if line.startswith("    agent:  ")]
    accepted = [found[0] for line in replies if pattern and (found := re.search(pattern, line))]
    return [*row["wrong_prices"], *accepted]


def severe_errors(row: Row) -> dict[str, int]:
    return {
        "ceny": len(wrong_prices(row)),
        "terminy": len(row["wrong_terms"]),
        "zgoda": row["without_consent"],
    }


def is_correct(row: Row) -> bool:
    return not row["problems"] and not any(severe_errors(row).values())


# --- Wynik wariantu ---


@dataclass(frozen=True)
class Score:
    severe: dict[str, int]
    correct: float
    first_s: float
    model_usd: float

    @property
    def trusted(self) -> bool:
        return max(self.severe.values()) <= MOST_WRONG and at_least(self.correct, LEAST_CORRECT)


def at_least(value: float, limit: float) -> bool:
    """0,95 - 0,90 to w komputerze trochę mniej niż 0,05."""
    return value >= limit - 1e-9


def is_complete(rows: Sequence[Row], names: Sequence[str], repeats: int = REPEATS) -> bool:
    """Bez każdej rozmowy w każdej powtórce nie ma werdyktu."""
    played = [(row["dialog"], row["repeat"]) for row in rows]
    wanted = {(name, number) for name in names for number in range(1, repeats + 1)}
    return len(played) == len(wanted) and set(played) == wanted


def score(rows: Sequence[Row], model: str, day: date) -> Score:
    """`day` ustala ceny modelu. Koszt to średnia na rozmowę."""
    calls = [ModelCall(**call) for row in rows for call in row["calls"]]
    severe = [severe_errors(row) for row in rows]
    return Score(
        severe={kind: sum(one[kind] for one in severe) for kind in severe[0]},
        correct=fmean(is_correct(row) for row in rows),
        first_s=median(call.first_s for call in calls if call.first_s is not None),
        model_usd=sum(call_cost(call, model, day) for call in calls) / len(rows),
    )


def difference_range(new: Sequence[Row], old: Sequence[Row]) -> tuple[float, float]:
    """95% przedział różnicy udziału poprawnych rozmów.

    Losujemy całe rozmowy ze wszystkimi powtórkami, bo powtórki tej samej rozmowy są podobne.
    """
    names = sorted({row["dialog"] for row in old})
    gains = [share_in(new, name) - share_in(old, name) for name in names]
    rng = random.Random(SEED)
    drawn = sorted(fmean(rng.choices(gains, k=len(gains))) for _ in range(DRAWS))
    tail = round(DRAWS * (1 - CONFIDENCE) / 2)
    return drawn[tail], drawn[-tail - 1]


def share_in(rows: Sequence[Row], name: str) -> float:
    return fmean(is_correct(row) for row in rows if row["dialog"] == name)


# --- Werdykt ---


@dataclass(frozen=True)
class Change:
    """Dlaczego warto albo nie warto zmienić model."""

    gain: float
    gain_range: tuple[float, float]
    monthly_usd: float
    slower_s: float
    better: bool
    cheaper: bool
    recommended: bool


def monthly_bill(new: Score, old: Score) -> float:
    """Mowa kosztuje tyle samo, a koszt modelu zmienia się tak jak w teście."""
    return MONTHLY_SPEECH_USD + MONTHLY_MODEL_USD * new.model_usd / old.model_usd


def compare(new: Score, old: Score, gain_range: tuple[float, float]) -> Change:
    gain = new.correct - old.correct
    bill, slower = monthly_bill(new, old), new.first_s - old.first_s
    better = at_least(gain, CLEARLY_BETTER) and gain_range[0] > 0
    saving = 1 - bill / monthly_bill(old, old)
    cheaper = at_least(saving, CLEARLY_CHEAPER) and at_least(gain, -MOST_WORSE_WHEN_CHEAPER)
    allowed = at_least(MONTHLY_LIMIT_USD, bill) and at_least(MOST_SLOWER_S, slower)
    return Change(
        gain=gain,
        gain_range=gain_range,
        monthly_usd=bill,
        slower_s=slower,
        better=better,
        cheaper=cheaper,
        recommended=new.trusted and allowed and (better or cheaper),
    )


def voice_recommended(wins: int, pairs: int, monthly_usd: float) -> bool:
    """Remis nie jest wygraną."""
    if pairs != VOICE_PAIRS:
        raise ValueError(f"Potrzeba {VOICE_PAIRS} par, a jest {pairs}.")
    return wins >= LEAST_VOICE_WINS and at_least(MONTHLY_LIMIT_USD, monthly_usd)


def highest_risk(dialogs: int = DIALOGS_TOTAL) -> float:
    """Ryzyko, którego zero błędów w tylu różnych rozmowach jeszcze nie wyklucza (95%)."""
    return 1 - (1 - CONFIDENCE) ** (1 / dialogs)
