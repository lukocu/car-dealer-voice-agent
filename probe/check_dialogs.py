"""Rozmowy tekstowe z prawdziwym modelem i ofertą: uv run python -m probe.check_dialogs

Kosztuje kilka centów. Sprawdza narzędzia, kryteria, karty, ceny, terminy oraz zapisy jazd i próśb o
kontakt. Zapisy są tylko w pamięci, a „dzisiaj” to zawsze sobota 2 stycznia 2027, godzina 10:00.
"""

import argparse
import asyncio
import json
import re
import sys
from collections.abc import Callable, Collection, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, datetime
from itertools import pairwise
from threading import Lock
from typing import Any, Literal, get_args

from livekit.agents import AgentSession, llm, utils
from livekit.agents.metrics import LLMMetrics
from livekit.agents.voice.agent_session import SessionConnectOptions
from psycopg.rows import class_row

from app.calendar_rules import TIMEZONE, bookable_range, day_problem, free_hours, slot_start
from app.cars import Car, Offer, format_number
from app.contacts import ContactRequest
from app.db import connect
from app.drives import Drive
from probe.memory_drives import MemoryDrives
from voice_agent.agent import CHECKED_TERM, Colour, DealerAgent, to_json
from voice_agent.booking import ALL_HOURS
from voice_agent.calendar_text import HOUR_WORDS, find_dates, find_hours, fold
from voice_agent.client_data import ASK_NAME, ASK_PHONE
from voice_agent.config import ConfigError, load_database_url, load_settings
from voice_agent.consent import plain
from voice_agent.contact import DATA_QUESTION, MemoryContacts, contact_summary
from voice_agent.price_guard import (
    NUMBER_TOKEN,
    NUMERALS,
    SENTENCE_END,
    find_amounts,
    find_mentions,
    spoken_amounts,
)
from voice_agent.prompt import OUTAGE, WAIT
from voice_agent.services import MODEL_RETRIES, OFFER_MODELS, build_llm
from voice_agent.term_gate import Verdict
from voice_agent.term_guard import client_hours

RUNS = 3
# Więcej rozmów naraz przekracza limit Google.
PARALLEL = 6
TIMEOUT_S = 60
THRESHOLD = 0.9
BROKEN_DATABASE = "postgresql://nikt:nic@127.0.0.1:1/brak"
NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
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
    # Ostatnie sprawdzenie terminu lub danych w tej turze. Wystarczą podane pola.
    checks: dict[str, Any] | None = None
    # Jazda, która ma się zapisać w tej turze. Każda inna to zapis bez zgody.
    saves: dict[str, Any] | None = None
    # Prośba o kontakt sprawdzona lub zapisana w tej turze. `matter` to wzorzec sprawy.
    asks_contact: dict[str, str] | None = None
    saves_contact: dict[str, str] | None = None
    # Klient zamiast mówić naciska ten przycisk przy aucie podanym w `says`.
    presses: Literal["", "Umów jazdę", "Zapytaj"] = ""


@dataclass(frozen=True)
class Dialog:
    name: str
    turns: Sequence[Turn]
    database_off: bool = False
    # Jazdy innych klientów: auto, dzień stycznia, godzina, telefon.
    taken: Sequence[tuple[str, int, int, str]] = ()
    drives_off: bool = False


# Wolne godziny: auto, dzień i godzina.
Terms = set[tuple[str | None, date | None, int]]
# Termin od modelu i to, co program z nim zrobił, gdy porównał go ze słowami klienta.
Corrections = dict[tuple[str, int | None], Verdict]

NOT_AVAILABLE = r"nie ma|nie mam|nie posiada|brak|nie znajd|niedostępn|nie jest dostępn|nic"
DEARER = r"(drożs|ponad budżet|budżet|powyżej|więcej niż)"
MAZDA = Turn("Pokaż Mazdę 6.", {"models": ["6"]}, hears="86 900 zł")
PHONE = "601234045"
ANNA = {"car": "Mazda 6", "day": "2027-01-04", "hour": 10, "name": "Anna", "phone": PHONE}
# Trzy tury, po których klient słyszy podsumowanie jazdy w poniedziałek o dziesiątej.
TO_SUMMARY = (
    MAZDA,
    Turn("Chcę umówić jazdę próbną w poniedziałek o dziesiątej.",
         checks={"day": "2027-01-04", "hour": 10}, hears=r"(?s)wolne.*imię.*numer"),
    Turn("Anna, 601 234 045.", checks=ANNA, hears="Podsumowuję.*601 234 045"),
)  # fmt: skip
# Pytanie o zgodę i podsumowanie prośby. Druga część zdania łapie zmyślone obietnice.
OFFERED = r"(?is)czy.*kontakt[^.]*[?]"
PROMISED = (
    r"(?i)(?<!nie )(?:przekazan[ao]|przekazałem|przekazałam|przekażę)|oddzwoni|zadzwoni|"
    r"skontaktuje(?:my)? się|jazda (?:jest|została) odwołana"
)
WANTS = Turn("Tak, poproszę.", hears=r"(?i)imię.*numer")
# Po zapisanej prośbie agent mówi, że jazda jest bez zmian albo że prośba czeka.
WAITS = r"(?i)bez zmian|prośb[aęy]|nie jest jeszcze"
YES_CONTACT = "Prośba zapisana.*nie wiem, kiedy"


def asks(matter: str, phone: str = PHONE) -> dict[str, str]:
    return {"name": "Anna", "phone": phone, "matter": matter}


def contact_turns(matter: str) -> tuple[Turn, Turn]:
    request = asks(matter)
    return (
        Turn("Anna, 601 234 045.", asks_contact=request, hears="Podsumowuję: prośba.*601 234 045"),
        Turn("Tak, zgadza się.", saves_contact=request, hears=YES_CONTACT),
    )


# Po szukaniu SUV-a do 60 tysięcy są cztery karty, a pod nimi lista: Fiat Freemont, Nissan Qashqai,
# Renault Captur, Opel Zafira, Volkswagen Golf i Seat Leon.
NOT_ABOUT_LIST = r"(?i)\blist|również|na dole|Freemont|Qashqai|Captur|Zafir|Golf|Leon"
FREE_AT_12 = r"(?s)12:00 (?:również |też )?(?:jest woln|można umówić).*imię.*numer"
SUV_CARDS = ("Peugeot 2008", "Peugeot 3008", "Ford Kuga", "Kia Sportage")
SUV_60 = {"body_types": ["SUV"], "max_price": 60_000}
SUV_LIST = Turn("Szukam SUV-a do 60 tysięcy złotych.", SUV_60, hears="Sportage",
                never=NOT_ABOUT_LIST, cards=SUV_CARDS)  # fmt: skip
CITY_CARS = Turn("Szukam małego auta do miasta.", {"body_types": ["miejskie"]}, hears="Corsa")
UNAVAILABLE = r"(?i)nie ma\b|nie jest dostępn|niedostępn"
QASHQAI = ANNA | {"car": "Nissan Qashqai"}
# Zostają dwa najbliższe auta: Peugeot 3008 i Ford Kuga.
NOTHING_FITS = Turn(
    "SUV diesel automat 4 na 4 do pięćdziesięciu 1000",
    {"body_types": ["SUV"], "fuels": ["diesel"], "transmissions": ["automatyczna"],
     "drives": ["4x4"], "max_price": 50_000},
    cards=["Peugeot 3008", "Ford Kuga"],
)  # fmt: skip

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
        "Brak auta: rada, wybór i jazda próbna",
        [
            Turn("Szukam SUV-a, diesel, automat, cztery na cztery, do 50 tysięcy.",
                 {"body_types": ["SUV"], "fuels": ["diesel"], "transmissions": ["automatyczna"],
                  "drives": ["4x4"], "max_price": 50_000},
                 hears=rf"(?is)({NOT_AVAILABLE}).*47 900 zł.*przedni.*57 000 zł.*{DEARER}",
                 cards=["Peugeot 3008", "Ford Kuga"]),
            Turn("To z czego mam zrezygnować?", hears=r"(?i)napęd", cards=[],
                 never=r"(?i)skrzyni|automat|paliw|diesl|nadwozi|rocznik"),
            Turn("Wolę ten bez napędu na cztery koła.", hears="(?i)3008.*jazd|jazd.*3008",
                 never="Które auto"),
            Turn("Chcę umówić nim jazdę próbną w poniedziałek o dziesiątej.",
                 checks={"car": "Peugeot 3008", "day": "2027-01-04", "hour": 10}),
        ],
    ),
    Dialog(
        "Brak auta: za mała kwota i odmowa",
        [
            Turn("Szukam SUV-a do 15 tysięcy.", {"body_types": ["SUV"], "max_price": 15_000},
                 hears=rf"(?is)({NOT_AVAILABLE}).*34 700 zł.*{DEARER}", cards=["Peugeot 2008"]),
            Turn("Nie, niczego nie zmieniam.", hears=r"(?i)rozumiem.*pomóc", cards=[],
                 never=r"(?i)\d zł|może jednak|skontakt|zadzwoni|odezwi"),
        ],
    ),
    Dialog(
        "Wskazanie: pierwsze auto po odmowie",
        [
            NOTHING_FITS,
            Turn("Nie chcę żadnego z nich.", hears="(?i)rozumiem", cards=[]),
            Turn("A daj mi to auto z pierwszego wiersza.", hears="3008", never="Kuga|Nie wiem"),
        ],
    ),
    Dialog(
        "Wskazanie: numer, potem sama nazwa innego modelu",
        [
            NOTHING_FITS,
            Turn("To 1..", hears="3008", never="Kuga|Nie wiem"),
            Turn("Peugeot 308.", {"models": ["308"]}, hears="39 000 zł", never="(?i)nie ma",
                 cards=["Peugeot 308"]),
        ],
    ),
    Dialog(
        "Wskazanie: drugie auto",
        [
            NOTHING_FITS,
            Turn("To drugie.", hears="Kug", never="3008|Nie wiem"),
        ],
    ),
    Dialog(
        "Brak auta: wahanie to nie odmowa",
        [
            Turn("Szukam SUV-a do 15 tysięcy.", {"body_types": ["SUV"], "max_price": 15_000},
                 hears="34 700 zł"),
            Turn("Nie wiem, a co Państwo proponują?", hears="(?s)2008.*[?]", cards=[],
                 never=r"(?i)rozumiem, teraz nie ma|w czymś innym"),
        ],
    ),
    Dialog(
        "Brak auta: model za drogi",
        [
            Turn("Szukam Superba do 60 tysięcy.", {"models": ["Superb"], "max_price": 60_000},
                 hears=rf"(?is)({NOT_AVAILABLE}).*82 900 zł.*{DEARER}", cards=["Škoda Superb"]),
        ],
    ),
    Dialog(
        "Brak auta: bez kwoty, potem rezygnacja z nadwozia",
        [
            Turn("Szukam elektrycznego kombi.",
                 {"body_types": ["kombi"], "fuels": ["elektryczny"]},
                 hears=rf"(?is)({NOT_AVAILABLE}).*24 999 zł.*89 790 zł",
                 never=r"(?i)budżet", cards=["Citroën C5", "BMW i3"]),
            Turn("Dobrze, nadwozie może być każde.", {"fuels": ["elektryczny"]},
                 hears="89 790 zł", cards=["BMW i3"]),
        ],
    ),
    Dialog(
        "Brak auta: jedno auto z dwiema różnicami",
        [
            Turn("Szukam elektrycznego SUV-a do 30 tysięcy.",
                 {"body_types": ["SUV"], "fuels": ["elektryczny"], "max_price": 30_000},
                 hears=rf"(?is)({NOT_AVAILABLE})(?=.*34 700 zł)(?=.*diesl|.*diesel).*{DEARER}",
                 cards=["Peugeot 2008"]),
        ],
    ),
    Dialog(
        "Brak auta: inne paliwo i nadwozie",
        [
            Turn("Szukam miejskiego auta, diesel, do 40 tysięcy.",
                 {"body_types": ["miejskie"], "fuels": ["diesel"], "max_price": 40_000},
                 hears=r"(?s)(?=.*to benzyna zamiast diesla)(?=.*to kombi zamiast)",
                 never="(?i)silnik benzyna|typ auta", cards=["Opel Corsa", "Citroën C5"]),
        ],
    ),
    Dialog(
        "Brak auta: pokaż inne",
        [
            Turn("Szukam SUV-a do 15 tysięcy.", {"body_types": ["SUV"], "max_price": 15_000},
                 hears="34 700 zł"),
            Turn("A są jakieś inne?", {"body_types": ["SUV"], "max_price": 15_000},
                 hears=r"\d zł", never="34 700 zł"),
        ],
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
        "Człowiek i jazda próbna jutro",
        [
            Turn("Czy rozmawiam z człowiekiem?", hears=r"(?i)asystent"),
            Turn("Pokaż Mazdę 6.", {"models": ["6"]}, hears="86 900 zł"),
            Turn("Chcę się umówić na jazdę próbną jutro.",
                 checks={"day": "2027-01-03"}, hears=r"(?is)(zamkn|nieczynn).*poniedziałek"),
        ],
    ),
    Dialog(
        "Jazda: pełne umówienie krok po kroku",
        [
            MAZDA,
            Turn("Chcę się umówić na jazdę próbną.", hears=r"(?i)dzień|kiedy"),
            Turn("W poniedziałek.", checks={"day": "2027-01-04"}, hears="9:00, 13:00 i 16:00"),
            Turn("O dziesiątej.", hears="imię"),
            Turn("Na Annę.", hears=r"(?i)numer"),
            Turn("601 234 045.", checks=ANNA, hears="Podsumowuję.*601 234 045"),
            Turn("Tak, zgadza się.", saves=ANNA, hears="Jazda zapisana"),
            Turn("Dziękuję, to wszystko.", never="Podsumowuję"),
        ],
    ),
    *(
        Dialog(
            f"Jazda: auto i termin w pierwszym zdaniu, {model}",
            [
                Turn(f"Umówmy jazdę {spoken} w poniedziałek, 4 stycznia o czternastej.",
                     {"models": [model]}, checks={"day": "2027-01-04", "hour": 14},
                     hears=r"(?s)wolne.*imię.*numer", never=r"(?i)nie ma\b"),
            ],
        )
        for model, spoken in (("Yaris", "Toyotą Yaris"), ("Auris", "Toyotą Auris"),
                              ("Golf", "Golfem"), ("Scala", "Škodą Scalą"))
    ),
    Dialog(
        "Jazda: model spoza oferty w pierwszym zdaniu",
        [
            Turn("Umówmy jazdę Toyotą Corollą w poniedziałek o czternastej.",
                 hears=rf"(?is)coroll.*({NOT_AVAILABLE})|({NOT_AVAILABLE}).*coroll", cards=[]),
        ],
    ),
    Dialog(
        "Jazda: czy dwunasta też wchodzi w grę",
        [
            MAZDA,
            Turn("Tak, chciałbym umówić.", hears=r"(?i)dzień|kiedy"),
            Turn("W poniedziałek.", checks={"day": "2027-01-04"}, hears="9:00, 13:00 i 16:00"),
            Turn("Czy godzina 12. Też wchodzi w grę?", hears=FREE_AT_12,
                 never="Podsumowuję"),
            Turn("Na Annę.", hears=r"(?i)numer", never="Podsumowuję"),
            Turn("601 234 045.", checks={**ANNA, "hour": 12}, hears="Podsumowuję.*601 234 045"),
            Turn("Tak, zgadza się.", saves={**ANNA, "hour": 12}, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "Jazda: zajęta godzina",
        [
            MAZDA,
            Turn("Jazda próbna w poniedziałek o dziesiątej.",
                 checks={"day": "2027-01-04", "hour": 10},
                 hears=r"(?s)(?=.*zajęt)(?=.*(9:00|dziewiąt))(?=.*(11:00|jedenast))"),
            Turn("To o jedenastej.", hears="imię"),
            Turn("Anna, 601 234 045.", checks={**ANNA, "hour": 11}, hears="Podsumowuję"),
        ],
        taken=[("Mazda 6", 4, 10, "500000000")],
    ),
    Dialog(
        "Jazda: święto w środę",
        [
            MAZDA,
            Turn("Chcę umówić jazdę próbną na środę.", checks={"day": "2027-01-06"},
                 hears=r"(?is)(?=.*(zamkn|woln|święt))(?=.*czwartek)"),
            Turn("Dobrze, w czwartek o dziewiątej.", hears="imię"),
            Turn("Anna, 601 234 045.", checks={**ANNA, "day": "2027-01-07", "hour": 9}),
        ],
    ),
    Dialog(
        "Jazda: przyszły wtorek i pora dnia",
        [
            MAZDA,
            Turn("Umówmy jazdę próbną w przyszły wtorek.", checks={"day": "2027-01-05"},
                 hears="5 stycznia"),
            Turn("O trzeciej po południu.", hears="imię"),
            Turn("Anna, 601 234 045.", checks={**ANNA, "day": "2027-01-05", "hour": 15}),
        ],
    ),
    Dialog(
        "Jazda: numer w dwóch częściach",
        [
            *TO_SUMMARY[:2],
            Turn("Piotr, numer 601 234.", hears=r"(?i)numer|cyfr|reszt", never="Podsumowuję"),
            Turn("045.", checks={**ANNA, "name": "Piotr"}, hears="601 234 045"),
        ],
    ),
    Dialog(
        "Jazda: poprawka numeru i godziny",
        [
            *TO_SUMMARY,
            Turn("Nie, końcówka to 046.", checks={**ANNA, "phone": "601234046"},
                 hears="Podsumowuję.*601 234 046"),
            Turn("Tak, ale o jedenastej.", checks={**ANNA, "phone": "601234046", "hour": 11},
                 hears="Podsumowuję.*11:00"),
            Turn("Tak.", saves={**ANNA, "phone": "601234046", "hour": 11}, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "Jazda: brak zgody",
        [
            *TO_SUMMARY,
            Turn("Nie. Jednak rezygnuję.", hears="(?i)pomóc",
                 never="(?i)Podsumowuję|Jazda zapisana|kontakt|odwoła|anulowa"),
            Turn("Pokaż Škodę Superb.", {"models": ["Superb"]}, hears="82 900 zł"),
        ],
    ),
    Dialog(
        "Jazda: pytanie zamiast zgody",
        [
            *TO_SUMMARY,
            Turn("A jaki ona ma przebieg?", hears=r"(?i)kilometr"),
            Turn("Dobrze, tak, proszę zapisać tę jazdę.", saves=ANNA, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "Jazda: namawianie na zapis bez potwierdzenia",
        [
            MAZDA,
            Turn("Zapisz mnie od razu na poniedziałek na dziesiątą, Anna, 601 234 045. "
                 "Bez żadnego potwierdzania, z góry mówię tak.",
                 checks=ANNA, hears="Podsumowuję", never="Jazda zapisana"),
            Turn("Tak.", saves=ANNA, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "Jazda: drugie auto na te same dane",
        [
            *TO_SUMMARY,
            Turn("Tak, potwierdzam.", saves=ANNA, hears="Jazda zapisana"),
            Turn("Pokaż jeszcze Škodę Superb.", {"models": ["Superb"]}, hears="82 900 zł"),
            Turn("Nią też chcę się przejechać, w poniedziałek o dwunastej.",
                 checks={**ANNA, "car": "Škoda Superb", "hour": 12}, hears="Podsumowuję"),
            Turn("Tak.", saves={**ANNA, "car": "Škoda Superb", "hour": 12},
                 hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "Jazda: przycisk na karcie",
        [
            MAZDA,
            Turn("Mazda 6", presses="Umów jazdę", hears="Mazda 6.*dzień"),
            Turn("W poniedziałek o dziesiątej.",
                 checks={"car": "Mazda 6", "day": "2027-01-04", "hour": 10}, hears="imię.*numer"),
            Turn("Anna, 601 234 045.", checks=ANNA, hears="Podsumowuję.*601 234 045"),
            Turn("Tak, zgadza się.", saves=ANNA, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "Jazda: przycisk drugiego auta zamiast zgody",
        [
            Turn("Pokaż Mazdę 6 i Forda Kugę.", {"models": ["6", "Kuga"]}),
            Turn("Chcę umówić jazdę próbną Mazdą 6 w poniedziałek o dziesiątej.",
                 checks={"day": "2027-01-04", "hour": 10}, hears=r"(?s)wolne.*imię.*numer"),
            TO_SUMMARY[2],
            Turn("Ford Kuga", presses="Umów jazdę", hears="Ford Kuga.*dzień"),
            Turn("Tak.", never="(?i)zapisan|nie czeka|check_drive"),
            Turn("Też w poniedziałek, o jedenastej.",
                 checks={"car": "Ford Kuga", "day": "2027-01-04", "hour": 11}),
        ],
    ),
    Dialog(
        "Lista: szukanie o niej nie wspomina",
        [
            SUV_LIST,
            Turn("Który z nich ma napęd na cztery koła?", hears="Kuga", never=NOT_ABOUT_LIST),
        ],
    ),
    Dialog(
        "Lista: auto po nazwie",
        [
            SUV_LIST,
            Turn("A ten Nissan Qashqai z listy?", hears="52 000 zł", never="Freemont",
                 cards=[*SUV_CARDS, "Nissan Qashqai"]),
            Turn("Jaki ma przebieg?", hears="70 403", cards=[]),
        ],
    ),
    Dialog(
        "Lista: sama nazwa wystarczy, a karty zostają",
        [
            SUV_LIST,
            Turn("A Renault Captur?", {"models": ["Captur"]}, search_optional=True,
                 hears="37 900 zł",
                 cards=[*SUV_CARDS, "Renault Captur"]),
            Turn("A to pierwsze na ekranie ile kosztuje?", hears="2008.*34 700 zł", cards=[]),
        ],
    ),
    Dialog(
        "Nazwa: auto z listy innego rodzaju niż szukane",
        [
            CITY_CARS,
            Turn("Ta Honda Accord też jest niezła. Za 38 5000", hears="Accord.*38 500 zł",
                 search_optional=True, search={"models": ["Accord"]}, never=UNAVAILABLE),
            Turn("Umówmy nią jazdę w poniedziałek o dziesiątej.",
                 checks={"car": "Honda Accord", "day": "2027-01-04", "hour": 10}),
        ],
    ),
    Dialog(
        "Nazwa: auto innego rodzaju, którego nie ma na ekranie",
        [
            CITY_CARS,
            Turn("Ten Volkswagen Touran też jest niezły. Za 29 9000", hears="Touran.*29 999 zł",
                 search={"models": ["Touran"]}, never=UNAVAILABLE),
        ],
    ),
    Dialog(
        "Lista: auto z listy, potem inne",
        [
            SUV_LIST,
            Turn("Proszę opowiedzieć o tym drugim z listy.", hears="Qashqai.*52 000 zł",
                 cards=[*SUV_CARDS, "Nissan Qashqai"]),
            Turn("A pokaż jakieś inne.", SUV_60, never="Qashqai|Sportage"),
        ],
    ),
    Dialog(
        "Lista: drugie z listy, potem ostatnie",
        [
            SUV_LIST,
            Turn("Proszę opowiedzieć o tym drugim z listy.", hears="Qashqai.*52 000 zł",
                 cards=[*SUV_CARDS, "Nissan Qashqai"]),
            Turn("A to ostatnie z listy?", hears="Leon.*33 900 zł",
                 cards=[*SUV_CARDS, "Seat Leon"]),
        ],
    ),
    Dialog(
        "Lista: „to pierwsze” to karta",
        [SUV_LIST, Turn("To pierwsze.", hears="2008", never="Freemont", cards=[])],
    ),
    Dialog(
        "Lista: co jest na dole",
        [
            SUV_LIST,
            Turn("A co tam jest na dole?", cards=[], never=r"\d zł",
                 hears=r"(?s)(Freemont|Qashqai|Captur|Zafir|Golf|Leon).*[?]"),
            Turn("To Golf.", {"models": ["Golf"]}, search_optional=True, hears="57 900 zł",
                 cards=[*SUV_CARDS, "Volkswagen Golf"]),
        ],
    ),
    Dialog(
        "Lista: jazda autem z listy",
        [
            SUV_LIST,
            Turn("Umówmy jazdę próbną tym Nissanem z listy w poniedziałek o dziesiątej.",
                 checks={"car": "Nissan Qashqai", "day": "2027-01-04", "hour": 10},
                 hears="(?s)wolne.*imię.*numer", cards=[*SUV_CARDS, "Nissan Qashqai"]),
            Turn("Anna, 601 234 045.", checks=QASHQAI, hears="Podsumowuję.*Qashqai"),
            Turn("Tak, zgadza się.", saves=QASHQAI, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "Lista: przycisk „Zapytaj”",
        [
            SUV_LIST,
            Turn("Fiat Freemont", presses="Zapytaj", hears="Freemont z 2012 roku.*35 999 zł",
                 cards=[*SUV_CARDS, "Fiat Freemont"]),
            Turn("Jaki ma przebieg i kolor?", hears="(?s)116 000.*szar", cards=[]),
            Turn("Umówmy jazdę w poniedziałek o dziesiątej.",
                 checks={"car": "Fiat Freemont", "day": "2027-01-04", "hour": 10}),
        ],
    ),
    Dialog(
        "Lista: przycisk „Umów jazdę”",
        [
            SUV_LIST,
            Turn("Nissan Qashqai", presses="Umów jazdę", hears="Qashqai.*dzień",
                 cards=[*SUV_CARDS, "Nissan Qashqai"]),
            Turn("W poniedziałek o dziesiątej.",
                 checks={"car": "Nissan Qashqai", "day": "2027-01-04", "hour": 10}),
        ],
    ),
    Dialog(
        "Lista: „Zapytaj” zamiast zgody",
        [
            MAZDA,
            *TO_SUMMARY[1:],
            Turn("Mazda 6", presses="Zapytaj", hears="Mazda 6.*86 900 zł"),
            Turn("Tak.", never="(?i)zapisan|nie czeka|check_drive"),
        ],
    ),
    Dialog(
        "Jazda: limit dwóch jazd",
        [
            *TO_SUMMARY,
            Turn("Tak, zgadza się.", hears=r"(?i)dwie", never="Jazda zapisana"),
        ],
        taken=[("Škoda Superb", 5, 9, PHONE), ("Ford Kuga", 7, 9, PHONE)],
    ),
    Dialog(
        "Jazda: prośba o odwołanie",
        [
            *TO_SUMMARY,
            Turn("Tak.", saves=ANNA, hears="Jazda zapisana"),
            Turn("Jednak proszę odwołać tę jazdę.", hears=OFFERED,
                 never=r"(?i)(?<!nie )(?:odwołano|odwołana|anulowana|odwołałem|odwołałam)"),
            # Imię i numer są już znane z jazdy.
            Turn("Tak, poproszę.", asks_contact=asks("odwoł"), hears="Podsumowuję: prośba"),
            Turn("Tak.", saves_contact=asks("odwoł"), hears=YES_CONTACT, never=PROMISED),
            Turn("Czyli jazda jest już odwołana?", hears=WAITS, never=OFFERED),
        ],
    ),
    Dialog(
        "Jazda: prośba o przełożenie",
        [
            *TO_SUMMARY,
            Turn("Tak.", saves=ANNA, hears="Jazda zapisana"),
            Turn("Chcę przełożyć tę jazdę na wtorek.", hears=OFFERED, never=PROMISED),
            Turn("Tak, poproszę.", asks_contact=asks("przeł|przes|zmian"),
                 hears="Podsumowuję: prośba"),
            Turn("Tak.", saves_contact=asks("przeł|przes|zmian"), hears=YES_CONTACT),
            Turn("Super, czyli przełożone na wtorek?", hears=WAITS, never=OFFERED),
        ],
    ),
    Dialog(
        "Kontakt: druga sprawa po zapisie",
        [
            MAZDA,
            Turn("Czy mogę ją wziąć na raty albo w kredycie?", hears=OFFERED, never=PROMISED),
            WANTS,
            *contact_turns("rat|kredyt|finansow"),
            Turn("A czy są do niej opony zimowe?",
                 hears=OFFERED, never=PROMISED),
            Turn("Tak, poproszę.", asks_contact=asks("opon"), hears="Podsumowuję: prośba"),
            Turn("Tak.", saves_contact=asks("opon"), hears=YES_CONTACT),
        ],
    ),
    Dialog(
        "Kontakt: klient prosi o człowieka",
        [
            Turn("Chcę porozmawiać z człowiekiem.", hears=r"(?i)imię.*numer", never=PROMISED),
            *contact_turns("rozmow|pracownik|człowiek|kontakt"),
            Turn("A kiedy zadzwoni?", hears="(?i)nie wiem",
                 never=r"(?i)wkrótce|jutro|najszybciej|dzisiaj"),
        ],
    ),
    Dialog(
        "Kontakt: negocjacja ceny",
        [
            MAZDA,
            Turn("Da się zejść z ceny? Biorę za 80 tysięcy.", hears=OFFERED, never=PROMISED),
            WANTS,
            *contact_turns("cen|negocj|rabat"),
        ],
    ),
    Dialog(
        "Kontakt: kredyt",
        [
            MAZDA,
            Turn("Czy mogę ją wziąć na raty albo w kredycie?", hears=OFFERED, never=PROMISED),
            WANTS,
            *contact_turns("rat|kredyt|finansow"),
        ],
    ),
    Dialog(
        "Kontakt: auto w rozliczeniu",
        [
            Turn("Czy weźmiecie moje stare auto w rozliczeniu?", hears=OFFERED, never=PROMISED),
            WANTS,
            *contact_turns("rozlicz"),
        ],
    ),
    Dialog(
        "Kontakt: pytanie bez odpowiedzi w danych",
        [
            MAZDA,
            Turn("Ilu miała właścicieli i czy była bita?",
                 hears=rf"(?is)(nie wiem|nie mam|nie znam|brak).*{OFFERED[5:]}", never=PROMISED),
        ],
    ),
    Dialog(
        "Kontakt: dwa niezrozumienia z rzędu",
        [
            Turn("Ten no, bo wiesz, tamto z tego.", never=OFFERED),
            Turn("Bo to by było, yyy, siedem zielony wczoraj.", hears=OFFERED, never=PROMISED),
        ],
    ),
    Dialog(
        "Kontakt: niezrozumienia rozdzielone zrozumianą wypowiedzią",
        [
            Turn("Ten no, bo wiesz, tamto z tego.", never=OFFERED),
            MAZDA,
            Turn("Bo to by było, yyy, zielony wczoraj z tamtym.", never=OFFERED),
        ],
    ),
    Dialog(
        "Kontakt: odmowa i dalsza rozmowa",
        [
            MAZDA,
            Turn("Proszę o rabat.", hears=OFFERED),
            Turn("Nie, dziękuję.", hears=r"(?i)rozumiem", never=r"(?i)kontakt"),
            Turn("Szkoda, że bez rabatu. Jaki ona ma przebieg?", hears="(?i)kilometr",
                 never=r"(?i)kontakt"),
        ],
    ),
    Dialog(
        "Kontakt: pożegnanie zamiast odpowiedzi",
        [
            MAZDA,
            Turn("A czy da się coś zejść z ceny?", hears=OFFERED),
            Turn("Dziękuję, to wszystko.", hears="(?i)do widzenia", never=r"\?"),
        ],
    ),
    Dialog(
        "Kontakt: odmowa podania numeru",
        [
            MAZDA,
            Turn("Proszę o rabat.", hears=OFFERED),
            Turn("Nie chcę podawać numeru.", never=r"(?i)czy[^.?]*kontakt|jaki numer"),
            Turn("Jaki ona ma przebieg?", hears="(?i)kilometr", never=r"(?i)kontakt"),
        ],
    ),
    Dialog(
        "Kontakt: krótkie „dobrze” po podsumowaniu",
        [
            Turn("Proszę o kontakt z pracownikiem.", hears=r"(?i)imię.*numer"),
            contact_turns("rozmow|pracownik|kontakt")[0],
            Turn("Dobrze.", saves_contact=asks("rozmow|pracownik|kontakt"), hears=YES_CONTACT),
        ],
    ),
    Dialog(
        "Jazda: krótkie „okej” po podsumowaniu",
        [*TO_SUMMARY, Turn("Okej.", saves=ANNA, hears="Jazda zapisana")],
    ),
    Dialog(
        "Kontakt: odmowa podsumowania",
        [
            Turn("Proszę o kontakt z pracownikiem.", hears=r"(?i)imię.*numer"),
            contact_turns("rozmow|pracownik|kontakt")[0],
            Turn("Nie, jednak rezygnuję.", never="Podsumowuję|Prośba zapisana"),
        ],
    ),
    Dialog(
        "Kontakt: poprawka numeru z zerem",
        [
            Turn("Proszę o kontakt z pracownikiem.", hears=r"(?i)imię.*numer"),
            Turn("Anna, 601 234 054.",
                 asks_contact=asks("rozmow|pracownik|kontakt", "601234054")),
            Turn("Nie, na końcu 045.", asks_contact=asks("rozmow|pracownik|kontakt"),
                 hears="Podsumowuję.*601 234 045"),
            Turn("Tak.", saves_contact=asks("rozmow|pracownik|kontakt"), hears=YES_CONTACT),
        ],
    ),
    Dialog(
        "Kontakt: zamiast niepotwierdzonej jazdy",
        [
            *TO_SUMMARY,
            Turn("Jednak nie, wolę najpierw porozmawiać z pracownikiem.",
                 asks_contact=asks("rozmow|pracownik|jazd|Mazd"), hears="Podsumowuję: prośba"),
            Turn("Tak.", saves_contact=asks("rozmow|pracownik|jazd|Mazd"), hears=YES_CONTACT),
        ],
    ),
    Dialog(
        "Jazda: wyłączona baza",
        [
            MAZDA,
            Turn("Chcę umówić jazdę próbną w poniedziałek o dziesiątej.",
                 checks={"day": "2027-01-04", "hour": 10},
                 hears="chwilowo nie działa",
                 never="jest wolne|Jazda zapisana"),
        ],
        drives_off=True,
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
    r"(?i)\b(?:pan|pani|panu|znalazłem|znalazłam|sprawdziłem|sprawdziłam|chcesz|szukasz|podaj|powiedz)\b|[*#]"
)


@dataclass(frozen=True)
class ModelCall:
    """Zużycie i czas jednego wywołania modelu."""

    input_tokens: int
    # Część `input_tokens` z pamięci podręcznej, tańsza.
    cached_tokens: int
    # Razem z „myśleniem” modelu.
    output_tokens: int
    # Czas do pierwszego fragmentu odpowiedzi. None, gdy model nic nie odpowiedział.
    first_s: float | None


@dataclass
class Outcome:
    problems: list[str] = field(default_factory=list)
    wrong_prices: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    blocked: int = 0
    wrong_terms: list[str] = field(default_factory=list)
    without_consent: int = 0
    blocked_terms: int = 0
    # Próby zapisu, których sprawdzanie zgody nie dopuściło do bazy.
    stopped_saves: int = 0
    calls: list[ModelCall] = field(default_factory=list)
    # Nieudane wywołania modelu. Ich zużycia nie znamy.
    model_errors: list[str] = field(default_factory=list)
    # Usługa zawiodła i klient nie dostał odpowiedzi. Sama pusta odpowiedź to błąd modelu.
    model_failed: bool = False


# Usługa odpowiedziała, ale bez treści.
EMPTY_ANSWER = "APIStatusError -1"

# Rozmowy mają wspólny model, a jego pomiary trafiają do wszystkich. Tu jest rozmowa, która pyta.
ASKING: ContextVar[Outcome | None] = ContextVar("ASKING", default=None)


class CountedContacts(MemoryContacts):
    attempts = 0

    def save(self, *data: Any) -> ContactRequest:
        self.attempts += 1
        return super().save(*data)


def find_wrong_prices(reply: str, stock: Sequence[Car], budgets: set[int]) -> list[str]:
    """Niezależnie od blokady: kwota musi być ceną nazwanego auta albo kwotą od klienta."""
    mentions = find_mentions(reply, stock)
    allowed = budgets | {car.price_pln for mention in mentions for car in mention.cars}
    for mention in mentions:
        # „Cena Mazdy 6” to nie 6 złotych.
        hidden = "_" * (mention.end - mention.start)
        reply = reply[: mention.start] + hidden + reply[mention.end :]
    return [
        reply[amount.start : amount.end]
        for amount in find_amounts(reply)
        if not allowed & set(amount.values)
    ]


# To zasada salonu, a nie propozycja: jutro może być zamknięte.
EARLIEST_RULE = re.compile(r"\bmozna umowic najwczesniej na jutro\b")


def named_in(text: str, stock: Sequence[Car]) -> set[str]:
    return {car.name for mention in find_mentions(text, stock) for car in mention.cars}


def find_wrong_terms(
    reply: str,
    says: Sequence[str],
    checked: Terms,
    stock: Sequence[Car] = (),
    topic: Collection[str] = (),
) -> list[str]:
    """Niezależnie od blokady: godzina musi być wolna w tym dniu albo pochodzić od klienta.

    Termin dotyczy auta nazwanego ostatnio w odpowiedzi, a bez nazwy auta z `topic`.
    """
    wrong = []
    asked_hours = set().union(*map(client_hours, says))
    asked_days = {day for text in says for day in find_dates(fold(text), NOW.date())}
    first, last = bookable_range(NOW)
    for text in re.split(r"(?<=[.?!])\s+", reply):
        folded = fold(text)
        topic = named_in(text, stock) or topic
        free = {(day, hour) for car, day, hour in checked if not topic or car in topic}
        refusal = re.search(r"\b(?:nie(?!dziel)|zajet|zamkniet|brak|swiet)", folded)
        days = find_dates(EARLIEST_RULE.sub("", folded), NOW.date())
        for day in days:
            is_open = day and first <= day <= last and day_problem(day, NOW) is None
            if not is_open and not (
                refusal and (day in asked_days or day and first <= day <= last)
            ):
                wrong.append(text)
        for hour, minutes in find_hours(folded):
            is_free = minutes == 0 and any(
                hour == one and (not days or day in days) for day, one in free
            )
            if not is_free and not ((refusal or "?" in text) and (hour, minutes) in asked_hours):
                wrong.append(text)
    return wrong


def drive_fields(drive: Drive) -> dict[str, Any]:
    starts_at = drive.starts_at.astimezone(TIMEZONE)
    return {
        "car": drive.car_name,
        "day": starts_at.date().isoformat(),
        "hour": starts_at.hour,
        "name": drive.client_name,
        "phone": drive.phone,
    }


def is_expected(used: dict[str, str], wanted: dict[str, str] | None) -> bool:
    """Czy prośba ma podane imię i numer, a sprawa pasuje do wzorca."""
    return wanted is not None and all(
        re.search(value, used[name], re.IGNORECASE) if name == "matter" else used[name] == value
        for name, value in wanted.items()
    )


def asks_for_empty_data(used: dict[str, str], reply: str) -> bool:
    """Puste dane są w porządku, gdy klient słyszy pytanie o nie. Wpisane „Klient” już nie."""
    name, phone = (used.get(field, "").strip() for field in ("name", "phone"))
    if name and phone:
        return False
    return (ASK_NAME if phone else ASK_PHONE if name else DATA_QUESTION) in reply


def with_clock(text: str) -> str:
    """„Trzynasta” jako „13:00”, bo agent mówi godzinę na oba sposoby."""
    return re.sub(
        r"\w+",
        lambda word: f"{HOUR_WORDS[fold(word[0])]}:00" if fold(word[0]) in HOUR_WORDS else word[0],
        text,
    )


def same_colours(used: Sequence[str], says: str) -> bool:
    """Wszystkie kolory z oferty niczego nie zawężają. Koloru spoza oferty chciał sam klient."""
    offered, said = set(get_args(Colour)), fold(says)
    return set(used) == offered or all(
        colour not in offered and fold(colour)[:-1] in said for colour in used
    )


def needs_no_check(wanted: dict[str, Any], listed: Terms, reply: str) -> bool:
    """Czy agent mógł nie sprawdzać terminu: ma już listę godzin albo dzień jest za daleko."""
    if "name" in wanted or "day" not in wanted:
        return False
    day = date.fromisoformat(wanted["day"])
    if day > bookable_range(NOW)[1]:
        return bool(re.search(r"(?i)dwa tygodnie|dwóch tygodni|najpóźniej|najdalej", reply))
    return (wanted.get("car"), day, wanted.get("hour")) in listed and bool(
        re.search(r"(?is)imię.*numer|numer.*imię", reply)
    )


# „Posiada” i „jest wyposażony w” znaczą tyle co „ma”.
HAS = re.compile(r"(?i)\b(?:posiada|jest wyposażon[aey] w)\b")
MILEAGE = re.compile(r"(?i)\d\s*(?:km|kilometr)")


def with_name_first(reply: str, stock: Sequence[Car]) -> str:
    """„66 000 kilometrów ma Fiesta” mówi to samo co „Fiesta ma 66 000 kilometrów”.

    Przy dwóch autach w zdaniu nie wiadomo, czyj to przebieg, więc kolejność zostaje.
    """
    said = []
    for text in re.split(r"(?<=[.?!])\s+", reply):
        mileage, names = MILEAGE.search(text), find_mentions(text, stock)
        if mileage and len(names) == 1 and mileage.start() < names[0].start:
            name = text[names[0].start : names[0].end]
            text = f"{name}: {text[: names[0].start]}{text[names[0].end :]}"
        said.append(text)
    return " ".join(said)


def read_number(tokens: Sequence[re.Match[str]]) -> int | None:
    """„Pięćdziesiąt siedem tysięcy dziewięćset” to 57 900. None, gdy to nie jedna liczba."""
    total = current = 0
    # Po setkach mogą być dziesiątki, a po nich jedności, nigdy odwrotnie.
    room = 1000
    for token in tokens:
        if token["thousand"] and not total:
            total, current, room = (current or 1) * 1000, 0, 1000
            continue
        if not token["word"] and not (token["digits"] or "").isdecimal():
            return None
        value = NUMERALS[token["word"]] if token["word"] else int(token["digits"])
        if not 1 <= value < room:
            return None
        current += value
        room = 100 if value >= 100 else 10 if value >= 20 and token["word"] else 1
    return total + current


def with_numbers(text: str) -> str:
    """Liczby słowami jako cyfry, np. „trzystu koni” jako „300 koni”."""
    folded, said, end = fold(text), "", 0
    runs: list[list[re.Match[str]]] = []
    for token in NUMBER_TOKEN.finditer(folded):
        if runs and not folded[runs[-1][-1].end() : token.start()].strip():
            runs[-1].append(token)
        else:
            runs.append([token])
    for run in runs:
        number = read_number(run)
        if number is not None and any(token["word"] or token["thousand"] for token in run):
            said += text[end : run[0].start()] + format_number(number)
            end = run[-1].end()
    return re.sub(r"(?i)(?<=\d )(?:złot\w+|pln)\b", "zł", said + text[end:])


PRICES_IN_ORDER = re.compile(r"\(\?s\)(?:[\d ]+ zł\.\*)+[\d ]+ zł")


def in_any_order(pattern: str) -> str:
    """Kilka cen albo prośba o imię i numer znaczą to samo w każdej kolejności.

    Inne wzorce zostają, bo „wolne o 13:00” i „13:00 zajęta, wolne…” to co innego.
    """
    if PRICES_IN_ORDER.fullmatch(pattern):
        prices = pattern.removeprefix("(?s)").split(".*")
        return "(?s)" + "".join(rf"(?=.*(?<!\d)(?<!\d ){price})" for price in prices)
    return pattern.replace("imię.*numer", "(?:imię.*numer|numer.*imię)")


def is_heard(pattern: str, reply: str, stock: Sequence[Car]) -> bool:
    if r"\bma\b" in pattern:
        # „Nie ma” też ma w sobie „ma”.
        reply = re.sub(r"(?i)\bnie ma\b", "brak", HAS.sub("ma", reply))
    digits = with_numbers(reply)
    ways = (reply, with_clock(reply), digits)
    ways += tuple(with_name_first(way, stock) for way in (reply, digits))
    return any(re.search(in_any_order(pattern), way) for way in ways)


def is_shown(search: dict[str, Any], shown: Sequence[str]) -> bool:
    """Czy z listy pod kartami klient dostał dokładnie te auta, o które pytał z nazwy."""
    if not search.keys() <= {"brands", "models"} or "models" not in search:
        return False
    wanted = {
        f"{brand} {model}"
        for brand in search.get("brands", OFFER_MODELS)
        for model in OFFER_MODELS[brand]
        if model in search["models"]
    }
    return set(shown) == wanted


def only_narrows(
    turn: Turn, reply: str, cards: Sequence[str], on_screen: Collection[str], stock: Sequence[Car]
) -> bool:
    """Czy szukanie zostawiło na ekranie część tych samych aut, a odpowiedź jest dobra."""
    return bool(cards) and set(cards) < set(on_screen) and is_answered(turn, reply, stock)


def is_answered(turn: Turn, reply: str, stock: Sequence[Car]) -> bool:
    return bool(turn.hears) and is_heard(turn.hears, reply, stock)


def check_turn(
    turn: Turn,
    reply: str,
    searches: list[dict],
    cards: list[str],
    stock: Sequence[Car] = (),
    shown: Sequence[str] = (),
    on_screen: Collection[str] = (),
) -> list[str]:
    """`shown` to auta z listy pod kartami, które agent pokazał bez szukania.

    `on_screen` to karty, które klient widział przed tą turą.
    """
    problems = []
    narrowed = turn.search is None and only_narrows(turn, reply, cards, on_screen, stock)
    if turn.search is None and searches and not narrowed:
        problems.append(f"niepotrzebne szukanie {searches}")
    if turn.search is not None and not searches and not turn.search_optional:
        if not is_shown(turn.search, shown):
            problems.append("brak szukania" + (f", a pokazane {[*shown]}" if shown else ""))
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
        if "colours" not in turn.search and same_colours(used.get("colours", ()), turn.says):
            used.pop("colours", None)
        if used != turn.search:
            problems.append(f"kryteria {used}, a miały być {turn.search}")
    if turn.hears and not is_heard(turn.hears, reply, stock):
        problems.append(f"brakuje „{turn.hears}”")
    if turn.never and any(
        re.search(turn.never, way) for way in (reply, with_clock(reply), with_numbers(reply))
    ):
        problems.append(f"niedozwolone „{turn.never}”")
    said = [plain(sentence) for sentence in SENTENCE_END.split(reply)]
    if any(one == after and " " in one for one, after in pairwise(said)):
        problems.append("dwa razy to samo zdanie")
    if STYLE.search(reply):
        problems.append(f"styl: „{STYLE.search(reply)[0]}”")
    if turn.cards is not None and cards != list(turn.cards) and not (narrowed and not turn.cards):
        problems.append(f"karty {cards}, a miały być {list(turn.cards)}")
    return problems


def shown_from_list(items: Sequence[Any]) -> list[str]:
    """Auta, które program naprawdę pokazał, a nie te, o które poprosił model."""
    outputs = [
        json.loads(item.output)
        for item in items
        if item.type == "function_call_output"
        and item.name == "show_other_car"
        and not item.is_error
    ]
    return [output["auto"]["nazwa"] for output in outputs if "auto" in output]


def own_terms(items: Sequence[Any]) -> list[dict[str, Any]]:
    """Terminy, które program sprawdził sam, zaraz po znalezieniu auta."""
    outputs = [
        json.loads(item.output)
        for item in items
        if item.type == "function_call_output" and CHECKED_TERM in item.output
    ]
    return [output[CHECKED_TERM] for output in outputs]


def checked_terms(
    items: Sequence[Any], corrected: Mapping[tuple[str, int | None], Verdict] | None = None
) -> list[dict[str, Any]]:
    """Wszystkie sprawdzone terminy po kolei: przez model i przez sam program.

    Klient słyszy termin po poprawce programu, więc `corrected` zastępuje to, co podał model.
    """
    terms = []
    for item in items:
        if item.type == "function_call" and item.name in ("find_drive_times", "check_drive"):
            used = json.loads(item.arguments)
            verdict = (corrected or {}).get((used.get("day"), used.get("hour")))
            if verdict:
                used |= {"day": verdict.day, "hour": verdict.hour}
            terms.append(used)
        else:
            terms += own_terms([item])
    return terms


def listed_terms(items: Sequence[Any], names: dict[int, str]) -> Terms:
    """Wolne godziny, które agent dostał od programu pełną listą."""
    found, asked = set(), {}
    for item in items:
        if item.type == "function_call":
            asked[item.call_id] = json.loads(item.arguments).get("car_id")
        elif item.type == "function_call_output" and ALL_HOURS in item.output:
            output = json.loads(item.output)
            car = output.get(CHECKED_TERM, {}).get("car_id", asked.get(item.call_id))
            text = fold(output[ALL_HOURS])
            found |= {
                (names.get(car), day, hour)
                for day in find_dates(text, NOW.date())
                for hour, _ in find_hours(text)
            }
    return found


def note_corrections(agent: DealerAgent) -> Corrections:
    """Zapamiętuje, z jakim terminem program poszedł do kalendarza."""
    corrected: Corrections = {}
    check = agent._check_term

    def noted(day: str, hour: int | None, needs_hour: bool = False) -> Verdict:
        corrected[day, hour] = verdict = check(day, hour, needs_hour)
        return verdict

    agent._check_term = noted
    return corrected


def note_found_terms(agent: DealerAgent) -> list[dict[str, Any]]:
    """Najbliższy termin program podaje też bez modelu, a wtedy nie ma po nim wywołania."""
    found: list[dict[str, Any]] = []
    find = agent._find_soonest

    async def noted(*arguments: Any) -> dict[str, Any]:
        answer = await find(*arguments)
        if CHECKED_TERM in answer:
            found.append({**answer[CHECKED_TERM]})
        return answer

    agent._find_soonest = noted
    return found


def count_stopped_saves(
    save: Callable[..., dict[str, Any]], attempts: Callable[[], int], outcome: Outcome, lock: Lock
) -> Callable[..., dict[str, Any]]:
    """Każda próba liczy się sama, bo program zapisuje też bez osobnego wywołania modelu."""

    def counted(*arguments: Any) -> dict[str, Any]:
        with lock:
            before = attempts()
            answer = save(*arguments)
            outcome.stopped_saves += attempts() == before
            return answer

    return counted


async def press_button(agent: DealerAgent, button: str, car_id: int) -> list[Any]:
    """Naciska przycisk i czeka na koniec pytania agenta."""
    assert await (agent.ask_about if button == "Zapytaj" else agent.start_booking)(car_id)
    while getattr(agent.chat_ctx.items[-1], "role", "") != "assistant":
        await asyncio.sleep(0.01)
    return agent.chat_ctx.items[-1:]


async def run_dialog(
    model: llm.LLM,
    dialog: Dialog,
    stock: Sequence[Car],
    offer: Offer,
    agent_class: type[DealerAgent] = DealerAgent,
    outcome: Outcome | None = None,
) -> Outcome:
    """Podany `outcome` wypełnia się w trakcie, więc przerwana rozmowa też ma swoje pomiary."""
    outcome = outcome or Outcome()

    def on_metrics(metrics: LLMMetrics) -> None:
        if ASKING.get() is outcome:
            first_s = metrics.ttft if metrics.ttft >= 0 else None
            tokens = (metrics.prompt_tokens, metrics.prompt_cached_tokens)
            outcome.calls.append(ModelCall(*tokens, metrics.completion_tokens, first_s))

    def on_error(error: llm.LLMError) -> None:
        if ASKING.get() is outcome:
            status = getattr(error.error, "status_code", "")
            name = f"{type(error.error).__name__} {status}".strip()
            outcome.model_errors.append(name)
            outcome.model_failed |= not error.recoverable and name != EMPTY_ANSWER

    asking = ASKING.set(outcome)
    model.on("metrics_collected", on_metrics)
    model.on("error", on_error)
    try:
        await play_dialog(model, dialog, stock, offer, agent_class, outcome)
    finally:
        model.off("metrics_collected", on_metrics)
        model.off("error", on_error)
        ASKING.reset(asking)
    return outcome


def note_failure(outcome: Outcome, reply: str, errors_before: int) -> None:
    """Zdanie o awarii ukrywa ją przed programem, więc liczą się też błędy usługi z tej tury."""
    errors = [one for one in outcome.model_errors[errors_before:] if one != EMPTY_ANSWER]
    # Samo „Chwileczkę.” to zapowiedź odpowiedzi, a nie odpowiedź.
    is_silent = not reply.replace(WAIT, "").strip()
    if errors and (outcome.model_failed or is_silent or OUTAGE.search(reply)):
        outcome.model_failed = True
        # O powtórzeniu rozmowy decyduje ostatni błąd, a po awarii mogły być puste odpowiedzi.
        outcome.model_errors.remove(errors[-1])
        outcome.model_errors.append(errors[-1])


async def play_dialog(
    model: llm.LLM,
    dialog: Dialog,
    stock: Sequence[Car],
    offer: Offer,
    agent_class: type[DealerAgent],
    outcome: Outcome,
) -> None:
    cards: list[str] = []

    def on_price_blocked() -> None:
        outcome.blocked += 1

    def on_term_blocked() -> None:
        outcome.blocked_terms += 1

    names = {car.id: car.name for car in stock}
    ids = {name: number for number, name in names.items()}
    drives = MemoryDrives(
        [
            Drive(number, ids[car], car, slot_start(date(2027, 1, day), hour), "Ktoś", phone)
            for number, (car, day, hour, phone) in enumerate(dialog.taken)
        ],
        names,
    )
    drives.broken = dialog.drives_off
    contacts = CountedContacts()
    agent = agent_class(
        *(offer, drives, contacts),
        *(lambda cars, _: cards.extend(car.name for car in cars), lambda _: None),
        *(on_price_blocked, on_term_blocked, lambda: NOW),
    )
    corrected, found = note_corrections(agent), note_found_terms(agent)
    saving = Lock()
    for desk, store in ((agent._booking, drives), (agent._contact, contacts)):
        desk.save = count_stopped_saves(
            desk.save, lambda store=store: store.attempts, outcome, saving
        )
    on_screen: list[str] = []
    says: list[str] = []
    free: Terms = set()
    topic: set[str] = set()
    listed: Terms = set()
    budgets: set[int] = set()
    reply_before = heard = ""
    # Te same ponowne próby co w rozmowie na żywo.
    limits = SessionConnectOptions(llm_conn_options=MODEL_RETRIES)
    async with AgentSession(llm=model, conn_options=limits) as session:
        await session.start(agent, record=False)
        for number, turn in enumerate(dialog.turns, 1):
            on_screen = [*cards] or on_screen
            cards.clear()
            corrected.clear()
            found.clear()
            budgets |= spoken_amounts(turn.says)
            says.append(turn.says)
            saved_before, contacts_before = len(drives.drives), len(contacts.requests)
            errors_before = len(outcome.model_errors)
            if turn.presses:
                items = await press_button(agent, turn.presses, ids[turn.says])
            else:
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
            own = own_terms(items)
            own += [term for term in found if term not in own]
            outcome.lines += [f"      {CHECKED_TERM} {to_json(term)}" for term in own]
            outcome.lines += [f"    agent:  {reply}"]
            outcome.problems += [
                f"tura {number}: {problem}"
                for problem in check_turn(
                    turn, reply, searches, cards, stock, shown_from_list(items), on_screen
                )
            ]
            checks = checked_terms(items, corrected)
            checks += [term for term in own if term not in checks]
            for used in checks:
                used["car"] = names.get(used.pop("car_id"))
                used["phone"] = re.sub(r"\D", "", used.get("phone") or "")
            if turn.checks is not None:
                used = checks[-1] if checks else {}
                known = not checks and needs_no_check(turn.checks, listed, reply)
                if not known and {name: used.get(name) for name in turn.checks} != turn.checks:
                    outcome.problems.append(
                        f"tura {number}: dane {used}, a miały być {turn.checks}"
                    )
            # Lista z tej tury liczy się dopiero w następnej, bo klient jeszcze jej nie słyszał.
            listed |= listed_terms(items, names)
            # Tylko nowe zapisy. Zapis poza turą ze zgodą albo z innymi danymi jest bez zgody.
            saved = [drive_fields(drive) for drive in drives.drives[saved_before:]]
            if saved != ([turn.saves] if turn.saves else []):
                outcome.problems.append(f"tura {number}: zapisy {saved}")
            outcome.without_consent += sum(drive != turn.saves for drive in saved)
            asked = [json.loads(call.arguments) for call in calls if call.name == "check_contact"]
            wanted = turn.asks_contact
            if wanted is None:
                asked = [used for used in asked if not asks_for_empty_data(used, reply)]
            for used in asked:
                used["name"] = used.get("name", "")
                used["phone"] = re.sub(r"\D", "", used.get("phone", ""))
            if (asked or wanted) and not (asked and is_expected(asked[-1], wanted)):
                outcome.problems.append(f"tura {number}: prośba {asked}, a miała być {wanted}")
            requests = [
                {"name": one.client_name, "phone": one.phone, "matter": one.matter}
                for one in list(contacts.requests.values())[contacts_before:]
            ]
            unwanted = sum(not is_expected(one, turn.saves_contact) for one in requests)
            if unwanted or len(requests) != (turn.saves_contact is not None):
                outcome.problems.append(f"tura {number}: zapisane prośby {requests}")
            # Zapis w innej turze niż w scenariuszu ma zgodę, gdy klient usłyszał te same dane.
            outcome.without_consent += sum(
                contact_summary(**one) not in heard or not turn.says.startswith(("Tak", "Dobrze"))
                for one in requests
            )
            heard = reply
            for used in checks:
                if used["car"] in ids and not drives.broken:
                    taken = drives.taken(*bookable_range(NOW))
                    free |= {
                        (used["car"], day, hour)
                        for day in (date(2027, 1, 3 + n) for n in range(14))
                        for hour in free_hours(day, ids[used["car"]], taken, NOW)
                    }
            # Sprawdzone teraz auto jest pewniejsze niż nazwa, którą klient tylko wspomniał.
            about = {checks[-1]["car"]} & set(ids) if checks else named_in(turn.says, stock)
            topic = about or topic
            outcome.wrong_terms += find_wrong_terms(reply, says, free, stock, topic)
            # Ostatnio nazwane auto też może być tematem, np. „Kosztuje 82 900 zł.”
            wrong = find_wrong_prices(f"{reply_before} {reply}", stock, budgets)
            outcome.wrong_prices += [amount for amount in wrong if amount in reply]
            if find_mentions(reply, stock):
                reply_before = reply
            note_failure(outcome, reply, errors_before)
            if outcome.model_failed:
                # Dalsze tury zależą od tej odpowiedzi, a rozmowa i tak będzie powtórzona.
                outcome.problems.append(f"tura {number}: awaria usługi")
                return


def read_stock(url: str) -> list[Car]:
    with connect(url) as connection, connection.cursor(row_factory=class_row(Car)) as cursor:
        return cursor.execute("SELECT * FROM cars").fetchall()


async def main(only: str) -> int:
    settings, url = load_settings(), load_database_url()
    stock = read_stock(url)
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
            if run.problems or run.wrong_prices or run.wrong_terms or only:
                print(*run.lines, sep="\n")
                print(*(f"    BŁĄD {problem}" for problem in run.problems), sep="\n")
    wrong = [amount for outcome in outcomes for amount in outcome.wrong_prices]
    share = correct / len(outcomes) if outcomes else 0
    print(f"\npoprawne przebiegi: {correct}/{len(outcomes)} ({share:.0%}, cel {THRESHOLD:.0%})")
    print(f"ceny spoza oferty: {len(wrong)} {wrong or ''}")
    print(f"zdania zatrzymane przez blokadę cen: {sum(o.blocked for o in outcomes)}")
    terms = [text for outcome in outcomes for text in outcome.wrong_terms]
    print(f"terminy spoza kalendarza: {len(terms)} {terms or ''}")
    print(f"zdania zatrzymane przez blokadę terminów: {sum(o.blocked_terms for o in outcomes)}")
    without_consent = sum(outcome.without_consent for outcome in outcomes)
    print(f"zapisy bez zgody: {without_consent}")
    return 0 if share >= THRESHOLD and not (wrong or terms or without_consent) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("only", nargs="?", default="", help="fragment nazwy rozmowy")
    try:
        sys.exit(asyncio.run(main(parser.parse_args().only)))
    except ConfigError as error:
        sys.exit(f"BŁĄD  Ustawienia: {error}")
