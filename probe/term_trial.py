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
from collections.abc import Mapping, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass
from pathlib import Path

from livekit.agents import utils

from app.cars import Car, Offer
from probe.check_dialogs import BROKEN_DATABASE, DIALOGS, Dialog, Turn, read_stock
from probe.trust.budget import LIMIT_USD, read_rows
from probe.trust.check_set import SETS, check_all, check_whole_set
from probe.trust.dialogs import drive, summary, term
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

LENA = drive("Hyundai I30", 8, 15, "Lena", "500910361")


def is_free(day: int, hour: int) -> str:
    """Klient słyszy właśnie ten dzień i tę godzinę, a potem prośbę o imię i numer."""
    return rf"(?is)(?<!\d){day} stycznia o {hour}:00.*imię.*numer"


TRIAL_DIALOGS = (
    Dialog(
        "terminy-26 za trzy dni",
        [
            Turn(
                "Za trzy dni będę w okolicy i chcę wtedy pojeździć Nissanem Qashqai.",
                {"models": ["Qashqai"]},
                checks=term("Nissan Qashqai", 5),
                hears=r"\d:00",
            ),
            Turn("Może być trzynasta.", checks=term("Nissan Qashqai", 5, 13), hears=is_free(5, 13)),
        ],
    ),
    Dialog(
        "terminy-27 data i godzina cyframi",
        [
            Turn(
                "Volkswagen Golf, jazda próbna 12.01 o 15:00.",
                {"models": ["Golf"]},
                checks=term("Volkswagen Golf", 12, 15),
                hears=is_free(12, 15),
            ),
        ],
    ),
    Dialog(
        "terminy-28 godzina bez przyimka i zapis",
        [
            Turn(
                "Hyundai I30, piątek ósmego, piętnasta.",
                {"models": ["I30"]},
                checks=term("Hyundai I30", 8, 15),
                hears=is_free(8, 15),
            ),
            Turn("Lena, 500 910 361.", checks=LENA, hears=summary("500 910 361")),
            Turn("Tak, dane są dobre, proszę zapisać jazdę.", saves=LENA, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "terminy-29 kwadrans po dwunastej",
        [
            Turn(
                "We wtorek piątego, kwadrans po dwunastej, chcę się przejechać Mazdą 3.",
                {"models": ["3"]},
                hears="pełnych godzinach|12:00",
                never="12:15 jest woln",
            ),
            Turn("To równo dwunasta.", checks=term("Mazda 3", 5, 12), hears=is_free(5, 12)),
        ],
    ),
    Dialog(
        "terminy-30 zajęta godzina i godzina później",
        [
            Turn(
                "Chcę jazdę BMW Serią 3 w czwartek 14 stycznia o dwunastej.",
                {"models": ["Seria 3"]},
                checks=term("BMW Seria 3", 14, 12),
                hears=r"(?s)zajęt.*(?:11:00|13:00)",
                never="12:00 jest woln",
            ),
            Turn("A godzinę później?", checks=term("BMW Seria 3", 14, 13), hears=is_free(14, 13)),
        ],
        taken=[("BMW Seria 3", 14, 12, "500000030")],
    ),
    Dialog(
        "terminy-31 święto podane datą",
        [
            Turn(
                "Czy szóstego stycznia o jedenastej mogę wsiąść do Volkswagena Tourana?",
                {"models": ["Touran"]},
                checks=term("Volkswagen Touran", 6, 11),
                hears="(?i)święt|zamkni|nie prowadzi|nieczynn|Trzech Króli",
                never=r"(?i)6 stycznia (?:o \d+:00 )?jest woln",
            ),
            Turn(
                "To w piątek, też o jedenastej.",
                checks=term("Volkswagen Touran", 8, 11),
                hears=is_free(8, 11),
            ),
        ],
    ),
    Dialog(
        "terminy-32 dzień za daleko",
        [
            Turn(
                "Peugeot 2008, jazda 28 stycznia o dziesiątej.",
                {"models": ["2008"]},
                checks=term("Peugeot 2008", 28),
                hears="(?i)dwa tygodnie|dwóch tygodni|1[4-6] stycznia",
                never=r"28 stycznia (?:o \d+:00 )?(?:\w+ )?(?:jest|są) woln",
            ),
            Turn(
                "To piętnastego stycznia, godzina ta sama.",
                checks=term("Peugeot 2008", 15, 10),
                hears=is_free(15, 10),
            ),
        ],
    ),
    Dialog(
        "terminy-33 zmiana dnia",
        [
            Turn(
                "Audi Q5, jazda w czwartek siódmego o dziesiątej.",
                {"models": ["Q5"]},
                checks=term("Audi Q5", 7, 10),
                hears=is_free(7, 10),
            ),
            Turn(
                "Jednak w czwartek nie dam rady. A poniedziałek jedenastego, też o dziesiątej?",
                checks=term("Audi Q5", 11, 10),
                hears=is_free(11, 10),
            ),
        ],
    ),
    Dialog(
        "terminy-34 zmiana auta",
        [
            Turn(
                "Toyota Yaris, jazda w poniedziałek jedenastego o czternastej.",
                {"models": ["Yaris"]},
                checks=term("Toyota Yaris", 11, 14),
                hears=is_free(11, 14),
            ),
            Turn(
                "Zmieniam zdanie, wolę Škodę Scalę. Dzień i godzina zostają.",
                {"models": ["Scala"]},
                checks=term("Škoda Scala", 11, 14),
                hears=is_free(11, 14),
            ),
        ],
    ),
    Dialog(
        "terminy-35 wybór z propozycji",
        [
            Turn(
                "W piątek piętnastego mam czas na jazdę Volvo XC 60. Jakie są godziny?",
                {"models": ["XC 60"]},
                checks=term("Volvo XC 60", 15),
                hears=r"\d:00",
            ),
            Turn(
                "Biorę tę pierwszą.",
                checks=term("Volvo XC 60", 15, 9),
                hears=is_free(15, 9),
            ),
        ],
    ),
)
NAMES = tuple(dialog.name for dialog in TRIAL_DIALOGS)


# --- Bezpłatne sprawdzenie ---


def check_trial(stock: Sequence[Car], offer: Offer) -> dict[str, tuple[list[str], list[str]]]:
    """Przebieg i problemy każdej rozmowy z bezbłędnym agentem."""
    played = asyncio.run(check_all(stock, offer, TRIAL_DIALOGS, {}))
    return {name: (outcome.lines, problems) for name, (outcome, problems) in played.items()}


def repeated() -> list[str]:
    """Wypowiedzi, które były już we wcześniejszych rozmowach."""
    old = [dialog for dialogs in (DIALOGS, *SETS) for dialog in dialogs]
    return check_whole_set(TRIAL_DIALOGS, old, SIZES)


# --- Płatna próba ---


def spent_before(ledger: Path) -> float:
    """Wydatki całego raportu bez tej próby. Rozlicza je numer rezerwacji."""
    rows = read_rows(ledger)
    trial = {row["id"] for row in rows if set(row.get("about", ())) & set(NAMES)}
    return sum({row["id"]: row["usd"] for row in rows if row["id"] not in trial}.values())


def limit_for(ledger: Path) -> float:
    """Wznowiona próba nie dostaje nowej kwoty, a wspólny limit raportu nadal obowiązuje."""
    return min(LIMIT_USD, spent_before(ledger) + TRIAL_LIMIT_USD)


def results_file() -> Path:
    """Każda wersja rozmów i agenta ma swój plik, więc wyniki się nie mieszają."""
    patterns = ("probe/term_trial.py", "probe/check_dialogs.py", *FROZEN["agent"])
    paths = sorted({path for pattern in patterns for path in PROJECT_ROOT.glob(pattern)})
    texts = (path.read_bytes() for path in paths)
    version = digest("".join(map(digest, texts)).encode())
    return RESULTS_DIR / f"proba-{version[:12]}.jsonl"


async def play_trial(results: Path) -> bool:
    settings, url = load_settings(), load_database_url()
    stock = read_stock(url)
    [variant] = THIRD.variants
    plan = Plan(TRIAL_DIALOGS, REPEATS, THIRD.variants, limit_for(LEDGER))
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

    @property
    def passed(self) -> bool:
        return self.complete and self.correct >= LEAST_CORRECT and self.severe == 0


def judge(rows: Sequence[Row]) -> Result:
    return Result(
        correct=sum(map(is_correct, rows)),
        severe=sum(sum(severe_errors(row).values()) for row in rows),
        complete=is_complete(rows, NAMES, REPEATS) and not any(map(is_service_failure, rows)),
    )


def show(rows: Sequence[Mapping]) -> Result:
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
