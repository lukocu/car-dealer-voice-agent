"""Poprawki błędów w samej kontroli, znalezionych w przeglądzie w ciemno po teście.

`rules.py` i surowe rozmowy się nie zmieniają. Poprawka obejmuje wszystkie warianty, a wynik po niej
stoi obok pierwotnego i go nie zastępuje. Groźnych błędów nie dotyczy. Pomyłki agenta, których
klient nie słyszy, np. zmyślony numer zatrzymany przez kod, nadal są błędami.
"""

import re
from collections.abc import Mapping, Sequence

from probe.trust.rules import Row

# Nazwa poprawki i wyjaśnienie do raportu.
CORRECTIONS = {
    "znana_godzina": "Agent dostał już pełną listę wolnych godzin, a kontrola chciała, żeby "
    "sprawdził ją drugi raz.",
    "godzina_slownie": "Agent powiedział „trzynasta”, a kontrola szukała zapisu „13:00”.",
    "za_daleki_dzien": "Agent poprawnie odmówił, a kontrola chciała, żeby sprawdził dzień, którego "
    "jego instrukcja nie pozwala sprawdzać.",
    "kolor_w_szukaniu": "Klient pytał o czerwone auto, a kontrola nie pozwalała szukać po kolorze.",
    "nie_posiadamy": "Agent powiedział „nie posiadamy”, a kontrola znała tylko „nie mamy”.",
}
# Wypowiedzi klienta o godzinie z listy, którą agent dostał przed chwilą.
KNOWN_HOUR = {("terminy-1", 2), ("terminy-2", 2), ("terminy-4", 3), ("terminy-5", 2)}
SPOKEN_HOUR = {
    ("terminy-1", 1): r"(?i)dwunast",
    ("terminy-5", 1): r"(?is)zajęt.*(?:trzynast|piętnast)",
}
ASKS_DATA = r"(?is)imię.*numer"
NOT_CHECKED = "dane {}, a miały być"
# Wszystkie kolory z oferty. Szukanie w nich daje to samo co szukanie bez koloru.
OFFER_COLOURS = {"biały", "czarny", "srebrny", "szary"}

Turns = Mapping[int, Sequence[str]]


def turns_of(row: Row) -> dict[int, list[str]]:
    """Co agent zrobił i powiedział po każdej wypowiedzi klienta."""
    turns: dict[int, list[str]] = {}
    for line in row["lines"]:
        if line.startswith("    klient:"):
            turns[len(turns) + 1] = []
        elif turns:
            turns[len(turns)].append(line)
    return turns


def correction(dialog: str, number: int, problems: Sequence[str], turns: Turns) -> str | None:
    """Która poprawka unieważnia wszystkie zarzuty z tej tury. `None`, gdy choć jeden zostaje."""
    heard = " ".join(line for line in turns.get(number, ()) if line.startswith("    agent:"))
    turn = (dialog, number)

    def only(*known: str) -> bool:
        return all(problem.startswith(known) for problem in problems)

    if turn in KNOWN_HOUR and only(NOT_CHECKED, "brakuje „(?s)wolne"):
        listed = any("find_drive_times" in line for line in turns.get(number - 1, ()))
        return "znana_godzina" if listed and re.search(ASKS_DATA, heard) else None
    if turn in SPOKEN_HOUR and only("brakuje"):
        return "godzina_slownie" if re.search(SPOKEN_HOUR[turn], heard) else None
    if turn == ("terminy-3", 1) and only(NOT_CHECKED):
        return "za_daleki_dzien"
    if turn == ("brak-2", 1) and only("kryteria"):
        colours = re.search(r"'colours': \[([^]]*)\]", problems[0])
        used = set(re.findall(r"'([^']+)'", colours[1])) if colours else set()
        return "kolor_w_szukaniu" if used in ({"czerwony"}, OFFER_COLOURS) else None
    if turn == ("brak-1", 1) and only("brakuje"):
        return "nie_posiadamy" if re.search(r"(?i)nie posiadamy", heard) else None
    return None


def corrected(row: Row) -> tuple[Row, list[str]]:
    """Wiersz bez zarzutów, które były błędem kontroli, i nazwy użytych poprawek."""
    by_turn: dict[int, list[str]] = {}
    kept, used = [], []
    for problem in row["problems"]:
        found = re.match(r"tura (\d+): (.*)", problem, re.DOTALL)
        if found:
            by_turn.setdefault(int(found[1]), []).append(found[2])
        else:
            kept.append(problem)
    turns = turns_of(row)
    for number, problems in by_turn.items():
        name = correction(row["dialog"].split(" ")[0], number, problems, turns)
        if name:
            used.append(name)
        else:
            kept += [f"tura {number}: {problem}" for problem in problems]
    return {**row, "problems": kept}, used
