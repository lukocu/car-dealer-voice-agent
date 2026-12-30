"""Mała próba samych terminów: dziesięć nowych sytuacji po pięć razy. To nie jest kolejny test.

uv run python -m probe.term_trial            sprawdza rozmowy, nic nie kosztuje
uv run python -m probe.term_trial --uruchom  prowadzi je z prawdziwym modelem, kosztuje

Imiona i numery są zmyślone, a zapisy zostają w pamięci. „Dzisiaj” to zawsze sobota 2 stycznia 2027,
godzina 10:00. Po wyniku poniżej progu nie powtarza się tych samych rozmów: najpierw poprawka i nowe
sytuacje. Wyniki są w `probe-results/term-trial/`, poza repozytorium.
"""

import argparse
import asyncio
import sys
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass
from pathlib import Path

from livekit.agents import utils

from app.cars import Car, Offer
from probe.check_dialogs import BROKEN_DATABASE, DIALOGS, read_stock
from probe.term_dialogs import TRIAL_DIALOGS
from probe.trust.budget import LIMIT_USD, read_rows
from probe.trust.check_set import SETS, check_all, check_whole_set
from probe.trust.freeze import FROZEN, THIRD, digest
from probe.trust.rules import Row, is_complete, is_service_failure
from probe.trust.run import LEDGER, Plan, run_plan
from probe.trust.third.rules import is_correct, severe_errors
from voice_agent.config import PROJECT_ROOT, ConfigError, load_database_url, load_settings
from voice_agent.services import build_llm

RESULTS_DIR = PROJECT_ROOT / "probe-results" / "term-trial"
TRIAL_LIMIT_USD = 0.40
REPEATS = 5
LEAST_CORRECT = 48
SIZES = {"terminy": 10}
FILES = ("probe/term_trial.py", "probe/term_dialogs.py", "probe/check_dialogs.py")

NAMES = tuple(dialog.name for dialog in TRIAL_DIALOGS)


# --- Bezpłatne sprawdzenie ---


def check_trial(stock: Sequence[Car], offer: Offer) -> dict[str, tuple[list[str], list[str]]]:
    """Przebieg i problemy każdej rozmowy z bezbłędnym agentem."""
    played = asyncio.run(check_all(stock, offer, TRIAL_DIALOGS, {}))
    return {name: (outcome.lines, problems) for name, (outcome, problems) in played.items()}


def repeated() -> list[str]:
    """Wypowiedzi, które były już we wcześniejszych rozmowach."""
    old = [dialog for dialogs in (DIALOGS, *SETS[:3]) for dialog in dialogs]
    return check_whole_set(TRIAL_DIALOGS, old, SIZES)


# --- Płatna próba ---


def spent_before(ledger: Path, names: Collection[str] = NAMES) -> float:
    """Wydatki całego raportu bez tej próby. Rozlicza je numer rezerwacji."""
    rows = read_rows(ledger)
    trial = {row["id"] for row in rows if set(row.get("about", ())) & set(names)}
    return sum({row["id"]: row["usd"] for row in rows if row["id"] not in trial}.values())


def limit_for(
    ledger: Path, names: Collection[str] = NAMES, trial_limit: float = TRIAL_LIMIT_USD
) -> float:
    """Wznowiona próba nie dostaje nowej kwoty, a wspólny limit raportu nadal obowiązuje."""
    return min(LIMIT_USD, spent_before(ledger, names) + trial_limit)


def results_file(files: Sequence[str] = FILES, folder: Path = RESULTS_DIR) -> Path:
    """Każda wersja rozmów i agenta ma swój plik, więc wyniki się nie mieszają."""
    patterns = (*files, *FROZEN["agent"])
    paths = sorted({path for pattern in patterns for path in PROJECT_ROOT.glob(pattern)})
    texts = (path.read_bytes() for path in paths)
    version = digest("".join(map(digest, texts)).encode())
    return folder / f"proba-{version[:12]}.jsonl"


async def play_trial(results: Path, plan: Plan | None = None) -> bool:
    settings, url = load_settings(), load_database_url()
    stock = read_stock(url)
    plan = plan or Plan(TRIAL_DIALOGS, REPEATS, THIRD.variants, limit_for(LEDGER))
    [variant] = plan.variants
    async with utils.http_context.open(), AsyncExitStack() as stack:
        model = await stack.enter_async_context(
            build_llm(settings, variant.model, variant.thinking_level)
        )
        with Offer(url) as working, Offer(BROKEN_DATABASE) as broken:
            return await run_plan(plan, results, {variant.name: model}, stock, (working, broken))


@dataclass(frozen=True)
class Result:
    correct: int
    severe: int
    complete: bool
    least: int = LEAST_CORRECT

    @property
    def passed(self) -> bool:
        return self.complete and self.correct >= self.least and self.severe == 0


def judge(rows: Sequence[Row], names: Sequence[str] = NAMES, least: int = LEAST_CORRECT) -> Result:
    return Result(
        correct=sum(map(is_correct, rows)),
        severe=sum(sum(severe_errors(row).values()) for row in rows),
        complete=is_complete(rows, names, REPEATS) and not any(map(is_service_failure, rows)),
        least=least,
    )


def show(rows: Sequence[Mapping], judge: Callable[[Sequence[Row]], Result] = judge) -> Result:
    result = judge(rows)
    for row in rows:
        if not is_correct(row):
            print(f"\n{row['dialog']} ({row['repeat']})", *row["lines"], sep="\n")
            print(f"    BŁĄD {row['problems']} {severe_errors(row)}")
    print(f"poprawne: {result.correct}/{len(rows)}, groźne błędy: {result.severe}")
    print(f"koszt próby: {sum(row['usd'] for row in rows):.2f} USD")
    print("próg osiągnięty" if result.passed else "próg NIEOSIĄGNIĘTY")
    return result


def main(paid: bool) -> int:
    url = load_database_url()
    with Offer(url) as offer:
        checked = check_trial(read_stock(url), offer)
    for name, (lines, problems) in checked.items():
        if not paid or problems:
            print(f"\n{name}", *lines, *(f"    BŁĄD {one}" for one in problems), sep="\n")
    whole = repeated()
    print(*(f"BŁĄD {problem}" for problem in whole), sep="\n")
    correct = sum(not problems for _, problems in checked.values())
    print(f"poprawne scenariusze: {correct}/{len(checked)}")
    if correct != len(checked) or whole:
        return 1
    if not paid:
        return 0
    results = results_file()
    if not asyncio.run(play_trial(results)):
        print("NIEPEŁNA: zatrzymał ją limit wydatków")
    return 0 if show(read_rows(results)).passed else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--uruchom", action="store_true", help="płatna próba z modelem")
    try:
        sys.exit(main(parser.parse_args().uruchom))
    except ConfigError as error:
        sys.exit(f"BŁĄD  Ustawienia: {error}")
