"""Sprawdza nowe rozmowy, zanim zobaczy je model AI. Nic nie kosztuje.

Bezbłędny agent z góry zna narzędzia i odpowiedzi, a program, oferta i kalendarz są prawdziwe. Każdy
problem oznacza więc błąd w scenariuszu, a nie w modelu.

Uruchomienie: uv run python -m probe.trust.check_set [fragment nazwy] [--runda 5]
"""

import argparse
import asyncio
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from livekit.agents import llm

from app.cars import CHOICES, Car, Offer
from probe.check_dialogs import (
    DIALOGS,
    TIMEOUT_S,
    Dialog,
    Outcome,
    Turn,
    read_stock,
    run_dialog,
)
from probe.term_dialogs import TRIAL_DIALOGS
from probe.trust.dialogs import (
    GROUPS,
    INSURANCE,
    LEASING,
    STAFF,
    TRUST_DIALOGS,
    WARRANTY,
    group_of,
)
from probe.trust.fifth import good_answers as fifth_answers
from probe.trust.fifth.dialogs import FIFTH_DIALOGS
from probe.trust.fifth.dialogs import SIZES as FIFTH_SIZES
from probe.trust.fourth import good_answers as fourth_answers
from probe.trust.fourth.dialogs import FOURTH_DIALOGS
from probe.trust.fourth.dialogs import SIZES as FOURTH_SIZES
from probe.trust.gates_dialogs import SIMILAR_DIALOGS
from probe.trust.good_answers import GOOD_ANSWERS
from probe.trust.second import good_answers as second_answers
from probe.trust.second.dialogs import SECOND_DIALOGS, SIZES
from probe.trust.third import good_answers as third_answers
from probe.trust.third.dialogs import THIRD_DIALOGS
from voice_agent.config import ConfigError, load_database_url
from voice_agent.consent import plain
from voice_agent.price_guard import find_amounts

EQUAL_GROUPS = dict.fromkeys(GROUPS, 5)
MATTERS = {
    INSURANCE["matter"]: "ubezpieczenie auta",
    LEASING["matter"]: "leasing na Audi Q5",
    WARRANTY["matter"]: "gwarancja",
    STAFF: "rozmowa z pracownikiem",
}
# Zestawy kolejnych testów. Każdy musi mieć inne wypowiedzi niż wszystkie wcześniejsze.
SETS = (TRUST_DIALOGS, SECOND_DIALOGS, THIRD_DIALOGS, FOURTH_DIALOGS, FIFTH_DIALOGS)
ALL_SIZES = (EQUAL_GROUPS, SIZES, SIZES, FOURTH_SIZES, FIFTH_SIZES)
# Krótkie próby między testami. Ich wypowiedzi też nie mogą wrócić.
TRIALS = {4: TRIAL_DIALOGS, 5: (*TRIAL_DIALOGS, *SIMILAR_DIALOGS)}
# Najbliższy termin agent zaczyna sprawdzać od jutra.
TOMORROW = "2027-01-03"
NO_ANSWER = "Brak wzorcowej odpowiedzi."

Answers = Mapping[str, dict[int, str]]


def number_of(dialog: Dialog) -> str:
    """Początek nazwy, np. „ceny-1”."""
    return dialog.name.split(" ")[0]


# --- Bezbłędny agent ---


def steps_of(
    turn: Turn, ids: dict[str, int], matters: Mapping[str, str] = MATTERS
) -> list[tuple[str, dict[str, Any]]]:
    """Narzędzia, których bezbłędny agent użyje w tej turze."""
    steps: list[tuple[str, dict[str, Any]]] = []
    if turn.search is not None:
        steps.append(("search_cars", turn.search))
    if turn.checks is not None:
        data = {name: value for name, value in turn.checks.items() if name != "car"}
        tool = "check_drive" if "phone" in data else "find_drive_times"
        steps.append((tool, {"car_id": ids[turn.checks["car"]], "day": TOMORROW, **data}))
    if turn.saves is not None:
        steps.append(("save_drive", {}))
    if turn.asks_contact is not None:
        # Oczekiwana sprawa to wzorzec, więc bezbłędny agent mówi ją pełnymi słowami.
        matter = matters[turn.asks_contact["matter"]]
        steps.append(("check_contact", {**turn.asks_contact, "matter": matter}))
    if turn.saves_contact is not None:
        steps.append(("save_contact", {}))
    return steps


class PerfectStream(llm.LLMStream):
    def __init__(self, model: llm.LLM, reply: str | tuple[str, dict], **options: Any) -> None:
        super().__init__(model, **options)
        self._reply = reply

    async def _run(self) -> None:
        if isinstance(self._reply, str):
            delta = llm.ChoiceDelta(role="assistant", content=self._reply)
        else:
            name, arguments = self._reply
            call = llm.FunctionToolCall(
                name=name, arguments=json.dumps(arguments), call_id=f"{name}-{id(self)}"
            )
            delta = llm.ChoiceDelta(role="assistant", tool_calls=[call])
        self._event_ch.send_nowait(llm.ChatChunk(id="1", delta=delta))


class PerfectModel(llm.LLM):
    """Robi dokładnie to, czego oczekuje scenariusz."""

    def __init__(
        self,
        dialog: Dialog,
        stock: Sequence[Car],
        answers: dict[int, str],
        matters: Mapping[str, str] = MATTERS,
    ) -> None:
        super().__init__()
        self._dialog = dialog
        self._ids = {car.name: car.id for car in stock}
        self._answers = answers
        self._matters = matters
        self.used: set[int] = set()

    def chat(self, *, chat_ctx, tools=None, conn_options=None, **_) -> PerfectStream:
        turn, done = 0, 0
        for item in chat_ctx.items:
            if item.type == "message" and item.role == "user":
                turn, done = turn + 1, 0
            elif item.type == "function_call":
                done += 1
        steps = steps_of(self._dialog.turns[turn - 1], self._ids, self._matters)
        if done < len(steps):
            reply = steps[done]
        else:
            reply = self._answers.get(turn, NO_ANSWER)
            self.used.add(turn)
        return PerfectStream(
            *(self, reply), chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options
        )


async def play(
    dialog: Dialog,
    stock: Sequence[Car],
    offer: Offer,
    good: Answers = GOOD_ANSWERS,
    matters: Mapping[str, str] = MATTERS,
) -> tuple[Outcome, list[str]]:
    """Wynik rozmowy z bezbłędnym agentem i lista problemów scenariusza."""
    answers = good.get(number_of(dialog), {})
    model = PerfectModel(dialog, stock, answers, matters)
    outcome = await asyncio.wait_for(run_dialog(model, dialog, stock, offer), TIMEOUT_S)
    problems = list(outcome.problems)
    problems += [f"zła cena {amount}" for amount in outcome.wrong_prices]
    problems += [f"zły termin {text}" for text in outcome.wrong_terms]
    if outcome.without_consent or outcome.stopped_saves:
        problems.append("zapis bez zgody")
    if outcome.blocked or outcome.blocked_terms:
        problems.append("blokada zatrzymała wzorcową odpowiedź")
    problems += [f"tura {n}: brak wzorcowej odpowiedzi" for n in sorted(model.used - set(answers))]
    problems += [f"tura {n}: zbędna odpowiedź" for n in sorted(set(answers) - model.used)]
    return outcome, problems


# --- Budowa zestawu ---


def check_dialog(dialog: Dialog, stock: Sequence[Car]) -> list[str]:
    """Czy nazwy, wartości i kwoty w scenariuszu są w ofercie."""
    problems = []
    names = {car.name for car in stock}
    prices = {car.price_pln for car in stock}
    for number, turn in enumerate(dialog.turns, 1):
        used = set(turn.cards or ()) | {
            data["car"] for data in (turn.checks, turn.saves) if data is not None
        }
        if used - names:
            problems.append(f"tura {number}: nie ma aut {sorted(used - names)}")
        for name, column in CHOICES.items():
            values = set((turn.search or {}).get(name, ()))
            if unknown := values - {getattr(car, column) for car in stock}:
                problems.append(f"tura {number}: nie ma wartości {sorted(unknown)}")
        for pattern in (turn.hears, turn.never):
            re.compile(pattern)
        for text in re.findall(r"\d[\d ]* zł", turn.hears):
            if not all(set(amount.values) & prices for amount in find_amounts(text)):
                problems.append(f"tura {number}: nie ma auta za {text}")
    if {car for car, *_ in dialog.taken} - names:
        problems.append("zajęte terminy mają auto spoza oferty")
    return problems


def check_whole_set(
    dialogs: Sequence[Dialog],
    old: Sequence[Dialog] = DIALOGS,
    sizes: Mapping[str, int] = EQUAL_GROUPS,
) -> list[str]:
    """Czy grupy mają swoją wielkość, a wypowiedzi nie były w starych testach."""
    problems = []
    groups = Counter(group_of(dialog) for dialog in dialogs)
    if groups != sizes:
        problems.append(f"zła wielkość grup: {dict(groups)}")
    if len({number_of(dialog) for dialog in dialogs}) != len(dialogs):
        problems.append("numery rozmów się powtarzają")
    known = {plain(turn.says) for dialog in old for turn in dialog.turns}
    said = Counter(plain(turn.says) for dialog in dialogs for turn in dialog.turns)
    problems += [f"wypowiedź ze starego testu: {text}" for text in said if text in known]
    problems += [f"powtórzona wypowiedź: {text}" for text, count in said.items() if count > 1]
    return problems


async def check_all(
    stock: Sequence[Car],
    offer: Offer,
    dialogs: Sequence[Dialog] = TRUST_DIALOGS,
    good: Answers = GOOD_ANSWERS,
    matters: Mapping[str, str] = MATTERS,
) -> dict[str, tuple[Outcome, list[str]]]:
    games = (play(dialog, stock, offer, good, matters) for dialog in dialogs)
    played = await asyncio.gather(*games)
    return {
        dialog.name: (outcome, check_dialog(dialog, stock) + problems)
        for dialog, (outcome, problems) in zip(dialogs, played, strict=True)
    }


def main(only: str, number: int = 1) -> int:
    url = load_database_url()
    every = SETS[number - 1]
    good, matters = {
        1: (GOOD_ANSWERS, MATTERS),
        2: (second_answers.GOOD_ANSWERS, second_answers.MATTERS),
        3: (third_answers.GOOD_ANSWERS, third_answers.MATTERS),
        4: (fourth_answers.GOOD_ANSWERS, fourth_answers.MATTERS),
        5: (fifth_answers.GOOD_ANSWERS, fifth_answers.MATTERS),
    }[number]
    dialogs = [dialog for dialog in every if only.lower() in dialog.name.lower()]
    with Offer(url) as offer:
        results = asyncio.run(check_all(read_stock(url), offer, dialogs, good, matters))
    old = [dialog for dialogs in (DIALOGS, *SETS[: number - 1]) for dialog in dialogs]
    old += TRIALS.get(number, ())
    whole = check_whole_set(every, old, ALL_SIZES[number - 1])
    for name, (outcome, problems) in results.items():
        if problems or only:
            print(f"\n{name}", *outcome.lines, sep="\n")
            print(*(f"    BŁĄD {problem}" for problem in problems), sep="\n")
    print(*(f"BŁĄD {problem}" for problem in whole), sep="\n")
    correct = sum(not problems for _, problems in results.values())
    print(f"poprawne scenariusze: {correct}/{len(results)}")
    return 0 if correct == len(results) and not whole else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("only", nargs="?", default="", help="fragment nazwy rozmowy")
    parser.add_argument("--runda", type=int, choices=(1, 2, 3, 4, 5), default=1)
    chosen = parser.parse_args()
    try:
        sys.exit(main(chosen.only, chosen.runda))
    except ConfigError as error:
        sys.exit(f"BŁĄD  Ustawienia: {error}")
