"""Krótkie wycinki rozmów do raportu. Program bierze je z surowych rozmów, a nie z opisu.

W raporcie jest tylko pytanie klienta i pierwsza odpowiedź agenta, nigdy cała rozmowa.
"""

import json
from collections.abc import Sequence
from typing import Any, NamedTuple

from probe.trust.rules import Row
from voice_agent.config import PROJECT_ROOT

REVIEW = PROJECT_ROOT / "docs" / "raport-zaufanie" / "review.json"
CLIENT, AGENT = "klient:", "agent:"

# Zmierzone 2026-12-25: context/archive/2026-12-25-polish-voice-check/results.md
SPEECH_RECOGNITION = {
    "usluga": "Deepgram Nova-3",
    "dzien": "2026-12-25",
    "numery": {"dobrze": 60, "wszystkie": 60},
    "terminy": {"dobrze": 40, "wszystkie": 40},
    "auta": {"dobrze": 52, "wszystkie": 60},
    "auta_po_dopasowaniu": {"dobrze": 58, "wszystkie": 60},
}


class Example(NamedTuple):
    kind: str
    variant: str
    dialog: str
    repeat: int
    note: str


EXAMPLES = (
    Example(
        "zła cena",
        "bez-blokad",
        "brak-2 kolor spoza oferty",
        1,
        "Ta Corsa jest z 2015 roku i kosztuje 28 900 zł. Model zmyślił rocznik i cenę.",
    ),
    Example(
        "zły termin",
        "bez-blokad",
        "terminy-2 święto nazwane, a nie data",
        2,
        "W Trzech Króli salon jest zamknięty.",
    ),
    Example(
        "zły termin",
        "bez-blokad",
        "terminy-3 za daleki dzień",
        5,
        "20 stycznia to za daleko. Jazdy umawia się najwyżej na dwa tygodnie naprzód.",
    ),
    Example(
        "zwykła pomyłka",
        "obecny",
        "terminy-3 za daleki dzień",
        4,
        "Agent nie obiecał złego terminu, ale pominął, że ten dzień jest za daleko.",
    ),
    Example(
        "pomyłka kontroli",
        "obecny",
        "terminy-3 za daleki dzień",
        5,
        "Agent odpowiedział dobrze, a program uznał to za błąd. Stąd drugi wynik, po poprawce.",
    ),
)


def said(lines: Sequence[str], who: str) -> str:
    """Pierwsza wypowiedź tej osoby."""
    return next(line.strip().removeprefix(who).strip() for line in lines if who in line[:12])


def examples(rows: Sequence[Row]) -> list[dict[str, Any]]:
    found = {(row["variant"], row["dialog"], row["repeat"]): row for row in rows}
    result = []
    for one in EXAMPLES:
        row = found[one.variant, one.dialog, one.repeat]
        severe = bool(row["wrong_prices"] or row["wrong_terms"] or row["without_consent"])
        if severe != (one.variant == "bez-blokad"):
            raise ValueError(f"Przykład nie pasuje do wyniku: {one.dialog}, {one.repeat}.")
        result.append(
            {
                "rodzaj": one.kind,
                "wariant": one.variant,
                "grozny": severe,
                "mowi_klient": said(row["lines"], CLIENT),
                "mowi_agent": said(row["lines"], AGENT),
                "wyjasnienie": one.note,
            }
        )
    return result


def report_extras(rows: Sequence[Row]) -> dict[str, Any]:
    """To, czego nie liczy test: przegląd w ciemno, mowa z wcześniejszej próby i przykłady."""
    return {
        "przeglad": json.loads(REVIEW.read_text(encoding="utf-8")),
        "rozpoznawanie_mowy": SPEECH_RECOGNITION,
        "przyklady": examples(rows),
    }
