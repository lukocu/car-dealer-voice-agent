"""Prowadzi rozmowy w czterech wariantach i od razu zapisuje każdy wynik na dysku.

Wyniki i licznik wydatków są w `probe-results/trust/`, poza repozytorium.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from time import perf_counter

from livekit.agents import llm

from app.calendar_rules import TIMEZONE
from app.cars import Car, Offer
from probe.check_dialogs import PARALLEL, TIMEOUT_S, Dialog, Outcome, run_dialog
from probe.trust.budget import Budget, append_row, dialog_cost, dialog_reserve, read_rows
from probe.trust.variants import VARIANTS, Variant
from voice_agent.config import PROJECT_ROOT

RESULTS_DIR = PROJECT_ROOT / "probe-results" / "trust"
LEDGER = RESULTS_DIR / "wydatki.jsonl"
REPEATS = 5

Key = tuple[str, str, int]


@dataclass(frozen=True)
class Job:
    variant: Variant
    dialog: Dialog
    repeat: int

    @property
    def key(self) -> Key:
        return self.variant.name, self.dialog.name, self.repeat


def plan_jobs(
    dialogs: Sequence[Dialog], repeats: int = REPEATS, variants: Sequence[Variant] = VARIANTS
) -> Iterator[Job]:
    """Warianty na przemian i za każdym razem od innego, bo obciążenie usługi się zmienia."""
    for repeat in range(1, repeats + 1):
        for number, dialog in enumerate(dialogs):
            first = (number + repeat) % len(variants)
            for variant in (*variants[first:], *variants[:first]):
                yield Job(variant, dialog, repeat)


def today() -> date:
    return datetime.now(TIMEZONE).date()


async def run_job(
    job: Job,
    model: llm.LLM,
    stock: Sequence[Car],
    offer: Offer,
    timeout: float = TIMEOUT_S,
    day: Callable[[], date] = today,
) -> dict:
    """Wiersz wyniku. Awaria rozmowy też jest wynikiem i zachowuje to, co już zmierzono."""
    outcome, error, started = Outcome(), None, perf_counter()
    priced_on = day()
    try:
        talk = run_dialog(model, job.dialog, stock, offer, job.variant.agent_class, outcome)
        await asyncio.wait_for(talk, timeout)
    except Exception as problem:
        error = type(problem).__name__
        outcome.problems.append(f"przerwana rozmowa: {error}")
    name, dialog, repeat = job.key
    return {
        "variant": name,
        "dialog": dialog,
        "repeat": repeat,
        "model": job.variant.model,
        "started": datetime.now(TIMEZONE).isoformat(timespec="seconds"),
        "error": error,
        **asdict(outcome),
        "seconds": round(perf_counter() - started, 3),
        "priced_on": priced_on.isoformat(),
        "usd": dialog_cost(outcome, job.variant.model, priced_on, cut_off=error is not None),
    }


async def run_all(
    jobs: Iterable[Job],
    results: Path,
    budget: Budget,
    play: Callable[[Job], Awaitable[dict]],
    parallel: int = PARALLEL,
    day: Callable[[], date] = today,
) -> bool:
    """Zwraca False, gdy zatrzymał je limit wydatków. Zapisane rozmowy pomija."""
    done = {(row["variant"], row["dialog"], row["repeat"]) for row in read_rows(results)}
    running: set[asyncio.Task[None]] = set()

    async def play_and_save(job: Job, reservation: str) -> None:
        row = await play(job)
        append_row(results, row)
        budget.settle(reservation, row["usd"])

    async def wait_for_one() -> None:
        nonlocal running
        finished, running = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
        for task in finished:
            task.result()

    try:
        for job in jobs:
            if job.key in done:
                continue
            while len(running) >= parallel:
                await wait_for_one()
            most = dialog_reserve(len(job.dialog.turns), job.variant.model, day())
            # Rozmowy w toku zwykle kosztują mniej niż ich rezerwa, więc warto na nie poczekać.
            while (reservation := budget.reserve(most, [str(part) for part in job.key])) is None:
                if not running:
                    return False
                await wait_for_one()
            running.add(asyncio.create_task(play_and_save(job, reservation)))
        while running:
            await wait_for_one()
        return True
    finally:
        # Po błędzie programu rozmowy w toku kończą się normalnie, bo i tak są już opłacone.
        await asyncio.gather(*running, return_exceptions=True)


async def run_variants(
    name: str,
    dialogs: Sequence[Dialog],
    models: Mapping[str, llm.LLM],
    stock: Sequence[Car],
    offers: tuple[Offer, Offer],
    repeats: int = REPEATS,
) -> bool:
    """`models` ma gotowy model dla każdego wariantu, a `offers` działającą i zepsutą bazę."""
    working, broken = offers

    async def play(job: Job) -> dict:
        offer = broken if job.dialog.database_off else working
        return await run_job(job, models[job.variant.name], stock, offer)

    results = RESULTS_DIR / f"{name}.jsonl"
    return await run_all(plan_jobs(dialogs, repeats), results, Budget(LEDGER), play)
