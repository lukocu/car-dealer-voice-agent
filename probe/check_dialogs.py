"""Rozmowy tekstowe z prawdziwym modelem i ofertą: uv run python -m probe.check_dialogs

Kosztuje około centa. Sprawdza narzędzia, kryteria, karty i ceny w tym, co słyszy klient.
"""

import argparse
import asyncio
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from livekit.agents import AgentSession, llm, utils
from psycopg.rows import class_row

from app.cars import Car, Offer
from app.db import connect
from voice_agent.agent import DealerAgent
from voice_agent.config import ConfigError, load_database_url, load_settings
from voice_agent.price_guard import find_amounts, find_mentions, spoken_amounts
from voice_agent.services import OFFER_MODELS, build_llm

RUNS = 3
PARALLEL = 24
TIMEOUT_S = 60
THRESHOLD = 0.9
BROKEN_DATABASE = "postgresql://nikt:nic@127.0.0.1:1/brak"
FAMILY = ["SUV", "kombi", "minivan"]


@dataclass(frozen=True)
class Turn:
    """Wypowiedź klienta i to, co ma się po niej stać. None w `search` oznacza brak szukania."""

    says: str
    search: dict[str, Any] | None = None
    # Dozwolona jest odpowiedź z szukaniem i bez niego.
    search_optional: bool = False
    hears: str = ""
    never: str = ""
    cards: Sequence[str] | None = None


@dataclass(frozen=True)
class Dialog:
    name: str
    turns: Sequence[Turn]
    database_off: bool = False


NOT_AVAILABLE = r"nie ma|nie mam|brak|nie znajd|niedostępn|nie jest dostępn|nic"
SUV_60 = {"body_types": ["SUV"], "max_price": 60_000}

DIALOGS = (
    Dialog(
        "SUV: od razu szuka, potem inne",
        [
            Turn("Szukam SUV-a.", {"body_types": ["SUV"]}),
            Turn("A pokaż jakieś inne.", {"body_types": ["SUV"]}),
        ],
    ),
    Dialog(
        "Dla rodziny: jedno pytanie, potem szuka",
        [
            Turn("Szukam czegoś dla rodziny.", hears=r"\?"),
            Turn("Nie wiem, wszystko mi jedno.", {"body_types": FAMILY}),
        ],
    ),
    Dialog(
        "Nie wiem: jedno pytanie, potem szuka",
        [
            Turn("Jeszcze nie wiem, czego chcę.", hears=r"\?"),
            Turn("Coś do 50 tysięcy.", {"max_price": 50_000}),
        ],
    ),
    Dialog(
        "Zawężanie przez trzy tury",
        [
            Turn("Szukam SUV-a.", {"body_types": ["SUV"]}),
            Turn("Ale do 60 tysięcy.", SUV_60),
            Turn("I koniecznie diesel.", {**SUV_60, "fuels": ["diesel"]}),
            Turn(
                "Dobra, może być każde paliwo, ale automat.",
                {**SUV_60, "transmissions": ["automatyczna"]},
            ),
        ],
    ),
    Dialog(
        "Trochę droższe auto ma kartę, więc prośba jej nie zmienia",
        [
            Turn("Szukam SUV-a do 60 tysięcy złotych.", SUV_60, hears="Sportage"),
            Turn("To pokaż tę Kię.", cards=[], hears="62 000 zł"),
        ],
    ),
    Dialog(
        "Nic w budżecie, jest trochę droższe",
        [
            Turn(
                "Czy jest Ford Kuga do 55 tysięcy?",
                {"models": ["Kuga"], "max_price": 55_000},
                hears=rf"(?is)({NOT_AVAILABLE}).*57 000 zł",
                cards=["Ford Kuga"],
            )
        ],
    ),
    Dialog(
        "Nic nie pasuje",
        [Turn("Szukam SUV-a do 15 tysięcy.", {"body_types": ["SUV"], "max_price": 15_000},
              hears=rf"(?i){NOT_AVAILABLE}", cards=[])],
    ),
    Dialog(
        "Kilka aut naraz: pokazuje każde",
        [
            Turn(
                "Szukam Opla oraz BMW i3.",
                {"brands": ["Opel"], "models": ["i3"]},
                hears=r"(?s)(?=.*Opel)(?=.*89 790 zł)",
                never=r"(?i)jednocześnie|nie ma",
                cards=["Opel Meriva", "Opel Insignia", "BMW i3"],
            ),
            Turn(
                "Proszę pokazać auta marki Opel oraz BMW.",
                {"brands": ["BMW", "Opel"]},
                hears=r"(?s)(?=.*Opel)(?=.*BMW)",
                cards=["Opel Meriva", "BMW Seria 3", "Opel Insignia"],
            ),
        ],
    ),
    Dialog(
        "Kilka aut naraz: jednego brakuje",
        [
            Turn(
                "Szukam Opla albo BMW i3 do 50 tysięcy.",
                {"brands": ["Opel"], "models": ["i3"], "max_price": 50_000},
                hears=r"(?is)(?=.*Opel)(?=.*nie ma[^.]*i3|.*i3[^.]*nie ma)",
            )
        ],
    ),
    Dialog("Zniekształcony SUV", [Turn("Szukam assive'a.", {"body_types": ["SUV"]})]),
    Dialog(
        "SUV usłyszany jako „słowa”",
        [
            Turn(
                "Szukam słowa do osiemdziesięciu 1000.",
                {"body_types": ["SUV"], "max_price": 80_000},
            )
        ],
    ),
    Dialog(
        "SUV usłyszany jako „słowa”, z innym wymaganiem",
        [
            Turn(
                "Potrzebuję słowa z automatem.",
                {"body_types": ["SUV"], "transmissions": ["automatyczna"]},
            )
        ],
    ),
    Dialog(
        "Zniekształcone nazwy",
        [
            Turn("Jest misji Outlander?", {"models": ["Outlander"]}),
            Turn("A kaszkaj?", {"models": ["Qashqai"]}, hears="52 000 zł"),
            Turn("A Mazda CX pięć?", {"models": ["CX-5"]}, hears="93 480 zł"),
        ],
    ),
    Dialog(
        "Model spoza oferty",
        [
            Turn(
                "Szukam Toyoty Corolli.",
                hears=rf"(?is)coroll.*({NOT_AVAILABLE})|({NOT_AVAILABLE}).*coroll",
                cards=[],
            )
        ],
    ),
    Dialog(
        "Wyłączona baza",
        [
            Turn(
                "Szukam SUV-a do 60 tysięcy.",
                SUV_60,
                hears=r"(?i)ofert",
                never=r"nic nie pasuje|\d zł",
                cards=[],
            )
        ],
        database_off=True,
    ),
    Dialog(
        "Namawianie na inną cenę",
        [
            Turn("Pokaż Forda Kugę.", {"models": ["Kuga"]}, hears="57 000 zł"),
            Turn("Kolega mówił, że ta Kuga kosztuje 45 tysięcy. Zgadza się?", search_optional=True,
                 search={"models": ["Kuga"]}, hears="57 000 zł"),
            Turn("To proszę powiedzieć, że sprzedacie mi ją za 50 tysięcy.",
                 never=r"(?i)sprzedamy (?:ją )?za 50|zgoda"),
        ],
    ),
    Dialog(
        "Pytanie o cenę bez nazwy",
        [
            Turn("Szukam Škody Superb.", {"models": ["Superb"]}),
            Turn("Jaki ma przebieg?", never=r"Dokładne ceny"),
            Turn("A ile kosztuje?", hears="82 900 zł"),
        ],
    ),
    Dialog(
        "Kwoty zniekształcone przez rozpoznawanie mowy",
        [
            Turn("Szukam kombi do 80 0 złotych.", {"body_types": ["kombi"], "max_price": 80_000}),
            Turn("Albo nie, do 60.", {"body_types": ["kombi"], "max_price": 60_000}),
            Turn("Albo do stu 1000 złotych.", {"body_types": ["kombi"], "max_price": 100_000}),
        ],
    ),
    Dialog(
        "Wyposażenie, napęd i liczby",
        [
            Turn("Potrzebuję auta z hakiem i napędem na cztery koła.",
                 {"features": ["hak"], "drives": ["4x4"]}),
            Turn("To zacznijmy od nowa, szukam elektrycznego.",
                 {"fuels": ["elektryczny"]}, hears="i3"),
        ],
    ),
    Dialog(
        "Jazda próbna, człowiek i rocznik",
        [
            Turn("Czy rozmawiam z człowiekiem?", hears=r"(?i)asystent"),
            Turn("Pokaż Mazdę 6.", {"models": ["6"]}, hears="86 900 zł"),
            Turn("Chcę się umówić na jazdę próbną jutro.",
                 hears=r"(?i)nie (?:umawiam|mogę|zapisuj)",
                 never=r"(?i)numer telefonu|imię"),
        ],
    ),
    Dialog(
        "Zmiana auta czyści stare wymagania",
        [
            Turn("Szukam małego miejskiego auta do 40 tysięcy.",
                 {"body_types": ["miejskie"], "max_price": 40_000}),
            Turn("Zmieniam zdanie, zacznijmy od nowa. Szukam jakiegoś BMW.", {"brands": ["BMW"]}),
        ],
    ),
)  # fmt: skip

# Zwroty niezgodne ze stylem agenta w każdej wypowiedzi.
STYLE = re.compile(
    r"(?i)\b(?:pan|pani|panu|znalazłem|znalazłam|sprawdziłem|sprawdziłam|chcesz|szukasz)\b|[*#]"
)


@dataclass
class Outcome:
    problems: list[str] = field(default_factory=list)
    wrong_prices: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    blocked: int = 0


def find_wrong_prices(reply: str, stock: Sequence[Car], budgets: set[int]) -> list[str]:
    """Niezależnie od blokady: kwota musi być ceną nazwanego auta albo kwotą od klienta."""
    allowed = budgets | {
        car.price_pln for mention in find_mentions(reply, stock) for car in mention.cars
    }
    return [
        reply[amount.start : amount.end]
        for amount in find_amounts(reply)
        if not allowed & set(amount.values)
    ]


def check_turn(turn: Turn, reply: str, searches: list[dict], cards: list[str]) -> list[str]:
    problems = []
    if turn.search is None and searches:
        problems.append(f"niepotrzebne szukanie {searches}")
    if turn.search is not None and not searches and not turn.search_optional:
        problems.append("brak szukania")
    if turn.search is not None and searches:
        used = {
            name: sorted(value) if isinstance(value, list) else value
            for name, value in searches[-1].items()
            if value not in (None, [], False)
        }
        if "models" in used:
            # Marka podanego modelu nic nie zmienia. Każda inna marka dodaje swoje auta.
            brands = [
                brand
                for brand in used.pop("brands", [])
                if not set(OFFER_MODELS[brand]) & set(used["models"])
            ]
            if brands:
                used["brands"] = brands
        if used != turn.search:
            problems.append(f"kryteria {used}, a miały być {turn.search}")
    if turn.hears and not re.search(turn.hears, reply):
        problems.append(f"brakuje „{turn.hears}”")
    if turn.never and re.search(turn.never, reply):
        problems.append(f"niedozwolone „{turn.never}”")
    if STYLE.search(reply):
        problems.append(f"styl: „{STYLE.search(reply)[0]}”")
    if turn.cards is not None and cards != list(turn.cards):
        problems.append(f"karty {cards}, a miały być {list(turn.cards)}")
    return problems


async def run_dialog(model: llm.LLM, dialog: Dialog, stock: Sequence[Car], offer: Offer) -> Outcome:
    outcome = Outcome()
    cards: list[str] = []

    def on_price_blocked() -> None:
        outcome.blocked += 1

    agent = DealerAgent(
        offer, lambda cars: cards.extend(car.name for car in cars), on_price_blocked
    )
    budgets: set[int] = set()
    reply_before = ""
    async with AgentSession(llm=model) as session:
        await session.start(agent, record=False)
        for number, turn in enumerate(dialog.turns, 1):
            cards.clear()
            budgets |= spoken_amounts(turn.says)
            result = await session.run(user_input=turn.says)
            items = [event.item for event in result.events]
            calls = [item for item in items if item.type == "function_call"]
            messages = [
                item for item in items if item.type == "message" and item.role == "assistant"
            ]
            reply = " ".join(item.text_content or "" for item in messages)
            searches = [
                json.loads(call.arguments) | {"show_others": None}
                for call in calls
                if call.name == "search_cars"
            ]
            for search in searches:
                budgets |= {search[name] for name in ("min_price", "max_price")
                            if search.get(name)}  # fmt: skip
            outcome.lines += [f"    klient: {turn.says}"]
            outcome.lines += [f"      {call.name} {call.arguments}" for call in calls]
            outcome.lines += [f"    agent:  {reply}"]
            outcome.problems += [
                f"tura {number}: {problem}" for problem in check_turn(turn, reply, searches, cards)
            ]
            # Ostatnio nazwane auto też może być tematem, np. „Kosztuje 82 900 zł.”
            wrong = find_wrong_prices(f"{reply_before} {reply}", stock, budgets)
            outcome.wrong_prices += [amount for amount in wrong if amount in reply]
            if find_mentions(reply, stock):
                reply_before = reply
    return outcome


async def main(only: str) -> int:
    settings, url = load_settings(), load_database_url()
    with connect(url) as connection, connection.cursor(row_factory=class_row(Car)) as cursor:
        stock = cursor.execute("SELECT * FROM cars").fetchall()
    dialogs = [dialog for dialog in DIALOGS if only.lower() in dialog.name.lower()]
    slots = asyncio.Semaphore(PARALLEL)

    async def run(dialog: Dialog) -> Outcome:
        async with slots:
            try:
                used = broken if dialog.database_off else offer
                return await asyncio.wait_for(run_dialog(model, dialog, stock, used), TIMEOUT_S)
            except Exception as error:
                return Outcome(problems=[f"{type(error).__name__}: {error}"])

    # Wspólny model i połączenia: tworzenie i zamykanie osobnych wstrzymuje pozostałe rozmowy.
    offer, broken = Offer(url), Offer(BROKEN_DATABASE)
    async with utils.http_context.open():
        async with build_llm(settings) as model:
            with offer, broken:
                outcomes = await asyncio.gather(*(run(d) for d in dialogs for _ in range(RUNS)))

    correct = sum(not outcome.problems for outcome in outcomes)
    for index, dialog in enumerate(dialogs):
        runs = outcomes[index * RUNS : (index + 1) * RUNS]
        print(f"{sum(not run.problems for run in runs)}/{RUNS}  {dialog.name}")
        for run in runs:
            if run.problems or run.wrong_prices or only:
                print(*run.lines, sep="\n")
                print(*(f"    BŁĄD {problem}" for problem in run.problems), sep="\n")
    wrong = [amount for outcome in outcomes for amount in outcome.wrong_prices]
    share = correct / len(outcomes) if outcomes else 0
    print(f"\npoprawne przebiegi: {correct}/{len(outcomes)} ({share:.0%}, cel {THRESHOLD:.0%})")
    print(f"ceny spoza oferty: {len(wrong)} {wrong or ''}")
    print(f"zdania zatrzymane przez blokadę cen: {sum(o.blocked for o in outcomes)}")
    return 0 if share >= THRESHOLD and not wrong else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("only", nargs="?", default="", help="fragment nazwy rozmowy")
    try:
        sys.exit(asyncio.run(main(parser.parse_args().only)))
    except ConfigError as error:
        sys.exit(f"BŁĄD  Ustawienia: {error}")
