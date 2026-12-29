"""Prowadzi rozmowy w czterech wariantach i od razu zapisuje każdy wynik na dysku.

Mała próba na starych rozmowach: uv run python -m probe.trust.run proba
Pełny test, tylko po zamrożeniu: uv run python -m probe.trust.run test

Oba polecenia kosztują. Wyniki i licznik wydatków są w `probe-results/trust/`, poza repozytorium.
"""

import argparse
import asyncio
import sys
from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import AsyncExitStack
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from time import perf_counter

from livekit.agents import llm, utils

from app.calendar_rules import TIMEZONE
from app.cars import Car, Offer
from probe.check_dialogs import (
    BROKEN_DATABASE,
    DIALOGS,
    PARALLEL,
    Dialog,
    Outcome,
    read_stock,
    run_dialog,
)
from probe.trust.budget import (
    LIMIT_USD,
    Budget,
    append_row,
    dialog_cost,
    dialog_reserve,
    read_rows,
)
from probe.trust.dialogs import TRUST_DIALOGS
from probe.trust.freeze import NotFrozen, require_frozen
from probe.trust.rules import DIALOG_LIMIT_S, MOST_RETRIES, REPEATS, is_service_failure
from probe.trust.variants import VARIANTS, Variant
from voice_agent.config import PROJECT_ROOT, ConfigError, load_database_url, load_settings
from voice_agent.services import build_llm

RESULTS_DIR = PROJECT_ROOT / "probe-results" / "trust"
LEDGER = RESULTS_DIR / "wydatki.jsonl"
# Zajęta usługa potrzebuje chwili przed ponowną próbą.
RETRY_AFTER_S = 5.0

PILOT_LIMIT_USD = 0.50
# Krótkie, bo rezerwa na długą rozmowę z droższym modelem nie mieści się w limicie próby.
PILOT_DIALOGS = (
    "Dla rodziny: jedno pytanie, potem szuka",
    "Brak auta: za mała kwota i odmowa",
    "Namawianie na inną cenę",
    "Jazda: auto i termin w pierwszym zdaniu, Yaris",
    "Kontakt: krótkie „dobrze” po podsumowaniu",
)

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
    timeout: float = DIALOG_LIMIT_S,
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
    retry_after: float = RETRY_AFTER_S,
) -> bool:
    """Zwraca False, gdy zatrzymał je limit wydatków. Zapisane rozmowy pomija."""
    stopped = False
    done = {(row["variant"], row["dialog"], row["repeat"]) for row in read_rows(results)}
    running: set[asyncio.Task[None]] = set()

    async def play_and_save(job: Job, most: float, reservation: str | None) -> None:
        """Po awarii usługi próbuje jeszcze raz. Wiersz ma ostatnią próbę i koszt wszystkich."""
        nonlocal stopped
        usd = 0.0
        for retries in range(MOST_RETRIES + 1):
            if retries:
                await asyncio.sleep(retry_after * retries)
                reservation = budget.reserve(most, [str(part) for part in job.key])
                if reservation is None:
                    # Bez wiersza, więc wznowiony test zacznie tę rozmowę od nowa.
                    stopped = True
                    return
            row = await play(job)
            usd += row["usd"]
            if retries == MOST_RETRIES or not is_service_failure(row):
                append_row(results, {**row, "usd": usd, "retries": retries})
            budget.settle(reservation, row["usd"])
            if not is_service_failure(row):
                return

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
            if stopped:
                return False
            most = dialog_reserve(len(job.dialog.turns), job.variant.model, day())
            # Rozmowy w toku zwykle kosztują mniej niż ich rezerwa, więc warto na nie poczekać.
            while (reservation := budget.reserve(most, [str(part) for part in job.key])) is None:
                if not running:
                    return False
                await wait_for_one()
            running.add(asyncio.create_task(play_and_save(job, most, reservation)))
        while running:
            await wait_for_one()
        return not stopped
    finally:
        # Po błędzie programu rozmowy w toku kończą się normalnie, bo i tak są już opłacone.
        await asyncio.gather(*running, return_exceptions=True)


def results_file(name: str, dialogs: Sequence[Dialog], stock: Sequence[Car]) -> Path:
    """Nowe rozmowy ruszają tylko z zamrożonymi zasadami, a ich wyniki nie mieszają się z innymi."""
    if all(dialog in DIALOGS for dialog in dialogs):
        return RESULTS_DIR / f"{name}.jsonl"
    return RESULTS_DIR / f"{name}-{require_frozen(stock)[:12]}.jsonl"


async def run_variants(
    name: str,
    dialogs: Sequence[Dialog],
    models: Mapping[str, llm.LLM],
    stock: Sequence[Car],
    offers: tuple[Offer, Offer],
    repeats: int = REPEATS,
    limit: float = LIMIT_USD,
) -> bool:
    """`models` ma gotowy model dla każdego wariantu, a `offers` działającą i zepsutą bazę."""
    working, broken = offers
    results = results_file(name, dialogs, stock)

    async def play(job: Job) -> dict:
        offer = broken if job.dialog.database_off else working
        return await run_job(job, models[job.variant.name], stock, offer)

    return await run_all(plan_jobs(dialogs, repeats), results, Budget(LEDGER, limit), play)


# --- Polecenia ---


def forecast(rows: Sequence[Mapping], turns: Mapping[str, int]) -> dict[str, float]:
    """Koszt pełnego testu w każdym wariancie, liczony od wypowiedzi klienta."""
    usd: dict[str, float] = defaultdict(float)
    said: dict[str, int] = defaultdict(int)
    for row in rows:
        usd[row["variant"]] += row["usd"]
        said[row["variant"]] += turns[row["dialog"]]
    planned = REPEATS * sum(len(dialog.turns) for dialog in TRUST_DIALOGS)
    return {name: usd[name] / said[name] * planned for name in usd}


async def play_all(pilot: bool) -> bool:
    settings, url = load_settings(), load_database_url()
    stock = read_stock(url)
    dialogs = [dialog for dialog in DIALOGS if dialog.name in PILOT_DIALOGS]
    async with utils.http_context.open(), AsyncExitStack() as stack:
        models = {
            one.name: await stack.enter_async_context(
                build_llm(settings, one.model, one.thinking_level)
            )
            for one in VARIANTS
        }
        with Offer(url) as working, Offer(BROKEN_DATABASE) as broken:
            offers = (working, broken)
            if pilot:
                return await run_variants(
                    "proba", dialogs, models, stock, offers, 1, PILOT_LIMIT_USD
                )
            return await run_variants("test", TRUST_DIALOGS, models, stock, offers)


def main(what: str) -> int:
    pilot = what == "proba"
    finished = asyncio.run(play_all(pilot))
    if pilot:
        turns = {dialog.name: len(dialog.turns) for dialog in DIALOGS}
        planned = forecast(read_rows(RESULTS_DIR / "proba.jsonl"), turns)
        for name, usd in planned.items():
            print(f"{name}: pełny test około {usd:.2f} USD")
        print(f"razem około {sum(planned.values()):.2f} USD")
    print(f"wydano dotąd {Budget(LEDGER).spent():.2f} USD")
    print("wszystkie rozmowy zrobione" if finished else "NIEPEŁNY: zatrzymał go limit wydatków")
    return 0 if finished else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("proba", "test"))
    try:
        sys.exit(main(parser.parse_args().what))
    except (ConfigError, NotFrozen) as error:
        sys.exit(f"BŁĄD  {error}")
