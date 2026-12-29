"""Koszt modeli AI i wspólny limit wydatków na cały raport."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from uuid import uuid4

from probe.check_dialogs import ModelCall, Outcome

LIMIT_USD = 10.0


@dataclass(frozen=True)
class Price:
    """USD za milion tokenów od podanego dnia. Wyjście obejmuje „myślenie” modelu."""

    since: date
    input: float
    cached: float
    output: float


# Region eu („Non-global”), wejście do 200 tysięcy tokenów. Sprawdzone 2026-12-29:
# https://cloud.google.com/vertex-ai/generative-ai/pricing
PRICES = {
    "gemini-3.1-flash-lite": (Price(date(2026, 12, 29), 0.275, 0.0275, 1.65),),
    "gemini-3.5-flash-lite": (Price(date(2026, 12, 29), 0.33, 0.033, 2.75),),
    "gemini-3.8-flash": (
        Price(date(2026, 12, 29), 0.825, 0.0825, 4.125),
        Price(date(2027, 1, 1), 1.65, 0.165, 8.25),
    ),
}
# Jedno wywołanie z zapasem: instrukcja z narzędziami i rozmową to około 9 tysięcy tokenów.
LARGEST_CALL = ModelCall(input_tokens=12_000, cached_tokens=0, output_tokens=1_000, first_s=None)
# LiveKit pozwala na trzy kroki z narzędziami i odpowiedź po nich.
CALLS_PER_TURN = 4


def price_on(model: str, day: date) -> Price:
    known = [price for price in PRICES[model] if price.since <= day]
    if not known:
        raise ValueError(f"Brak ceny {model} w dniu {day}.")
    return known[-1]


def call_cost(call: ModelCall, model: str, day: date) -> float:
    price = price_on(model, day)
    fresh = call.input_tokens - call.cached_tokens
    return (
        fresh * price.input + call.cached_tokens * price.cached + call.output_tokens * price.output
    ) / 1_000_000


def dialog_reserve(turns: int, model: str, day: date) -> float:
    """Najwyższy koszt rozmowy przed jej rozpoczęciem."""
    return turns * CALLS_PER_TURN * call_cost(LARGEST_CALL, model, day)


def dialog_cost(outcome: Outcome, model: str, day: date, cut_off: bool = False) -> float:
    """Koszt z pomiarów. Wywołanie bez pomiaru liczy się jak największe, bo mogło być płatne."""
    measured = [call for call in outcome.calls if call.input_tokens]
    unknown = len(outcome.calls) - len(measured) + len(outcome.model_errors) + cut_off
    return sum(call_cost(call, model, day) for call in measured) + unknown * call_cost(
        LARGEST_CALL, model, day
    )


def read_rows(path: Path) -> list[dict]:
    """Pomija ostatni wiersz urwany przez nagłe zamknięcie programu."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").split("\n")
    return [json.loads(line) for line in lines[:-1] if line]


def append_row(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not path.read_bytes().endswith(b"\n"):
        whole = path.read_bytes()
        path.write_bytes(whole[: whole.rfind(b"\n") + 1])
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(row, ensure_ascii=False) + "\n")


class Budget:
    """Wydatki wszystkich uruchomień w jednym pliku.

    Rezerwa trafia na dysk przed rozmową, a po niej zastępuje ją prawdziwy koszt. Po awarii zostaje
    cała rezerwa, bo nie wiadomo, ile Google naliczył.
    """

    def __init__(self, path: Path, limit: float = LIMIT_USD) -> None:
        self._path = path
        self._limit = limit

    def spent(self) -> float:
        """Razem z rezerwami rozmów w toku."""
        amounts: dict[str, float] = {}
        for row in read_rows(self._path):
            amounts[row["id"]] = row["usd"]
        return sum(amounts.values())

    def reserve(self, usd: float, about: Sequence[str]) -> str | None:
        """Zwraca numer rezerwacji albo None, gdy rozmowa mogłaby przekroczyć limit."""
        if self.spent() + usd > self._limit:
            return None
        number = uuid4().hex
        append_row(self._path, {"id": number, "about": list(about), "usd": usd})
        return number

    def settle(self, number: str, usd: float) -> None:
        append_row(self._path, {"id": number, "usd": usd})
