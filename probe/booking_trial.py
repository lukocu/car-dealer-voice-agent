"""Próba umawiania jazd głosem według `probe/booking-script.md`.

Scenariusz z datami:   uv run python -m probe.booking_trial script
Wynik od podanej pory: uv run python -m probe.booking_trial check 20270102-1500
Usunięcie wpisów:      uv run python -m probe.booking_trial delete 20270102-1500
"""

import argparse
import re
import sys
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import class_row

from app.calendar_rules import (
    TIMEZONE,
    WEEKDAY_HOURS,
    bookable_range,
    free_hours,
    is_holiday,
    opening_hours,
)
from app.db import connect
from app.drives import read_taken
from probe.summarize import (
    SESSIONS_DIR,
    Rows,
    load_sessions,
    print_booking,
    print_sessions,
    report,
)
from voice_agent.calendar_text import day_text, term_text
from voice_agent.config import PROJECT_ROOT, ConfigError, load_database_url

SCRIPT = PROJECT_ROOT / "probe" / "booking-script.md"
FILLED_SCRIPT = PROJECT_ROOT / "probe-results" / "booking-script.md"
MIN_CORRECT = 9
NO_DRIVE = "brak"
WORKDAYS = ("dzień a", "dzień b", "dzień c")
CLOSED_DAY, IN_DAYS = "dzień wolny", "za ile dni"
SOON = ("jutro", "pojutrze", "za trzy dni", "za cztery dni", "za pięć dni")
SESSION_TIME = "%Y%m%d-%H%M%S"
SESSION_TIME_LENGTH = 15


@dataclass(frozen=True)
class Expected:
    """Wpis ze scenariusza. Dzień jest nazwą, bo datę zna dopiero dzień próby."""

    car_name: str
    day: str
    hour: int
    client_name: str
    phone: str


@dataclass(frozen=True)
class Saved:
    id: int
    car_name: str
    starts_at: datetime
    created_at: datetime
    client_name: str = field(repr=False)
    phone: str = field(repr=False)


class TrialError(Exception):
    """Próby nie da się przygotować albo zmierzyć. Komunikat mówi, co poprawić."""


def read_script(text: str) -> dict[int, Expected | None]:
    """Numer rozmowy i jazda, która ma po niej powstać. `None` oznacza brak zapisu."""
    expected: dict[int, Expected | None] = {}
    for line in text.splitlines():
        if not re.match(r"\| \d+, ", line):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        number, entry = int(cells[0].split(",")[0]), cells[-1]
        if entry == NO_DRIVE:
            expected[number] = None
            continue
        car, day, hour, name, phone = entry.split(", ")
        day = day.strip("{}").lower()
        expected[number] = Expected(car, day, int(hour), name, phone.replace(" ", ""))
    return expected


def trial_days(today: date) -> dict[str, date]:
    """Daty dla nazw dni ze scenariusza. Zależą tylko od dnia próby."""
    first, last = bookable_range(datetime(today.year, today.month, today.day, 12, tzinfo=TIMEZONE))
    days = [first + timedelta(days=number) for number in range((last - first).days + 1)]
    workdays = [day for day in days if opening_hours(day) == WEEKDAY_HOURS]
    closed = [day for day in days if not opening_hours(day)]
    # Święto jest trudniejsze niż niedziela, ale nie zawsze wypada w ciągu dwóch tygodni.
    holiday = next((day for day in closed if is_holiday(day)), closed[0])
    soon = next(day for day in days if opening_hours(day))
    return {**dict(zip(WORKDAYS, workdays, strict=False)), CLOSED_DAY: holiday, IN_DAYS: soon}


def fill_script(text: str, today: date) -> str:
    """Wstawia daty w miejsca `{dzień A}`. Wielka litera zostaje na początku zdania."""
    days = trial_days(today)

    def spoken(match: re.Match[str]) -> str:
        name = match[1].lower()
        day = days[name]
        words = SOON[(day - today).days - 1] if name == IN_DAYS else day_text(day)
        return words[0].upper() + words[1:] if match[1][0].isupper() else words

    return re.sub(r"\{([^}]+)\}", spoken, text)


def check_script(
    connection: psycopg.Connection, expected: Mapping[int, Expected | None], now: datetime
) -> list[str]:
    """Rozmowy, których nie da się przeprowadzić, bo auta nie ma albo godzina jest zajęta."""
    days = trial_days(now.astimezone(TIMEZONE).date())
    cars = {
        name: car_id
        for car_id, name in connection.execute(
            "SELECT id, brand || ' ' || model FROM cars WHERE status = 'available'"
        )
    }
    taken = read_taken(connection, *bookable_range(now))
    problems = []
    for number, drive in expected.items():
        if drive is None:
            continue
        if drive.car_name not in cars:
            problems.append(f"Rozmowa {number}: auta {drive.car_name} nie ma w ofercie")
        elif drive.hour not in free_hours(days[drive.day], cars[drive.car_name], taken, now):
            term = term_text(days[drive.day], drive.hour)
            problems.append(f"Rozmowa {number}: {drive.car_name} jest już zajęte {term}")
    return problems


def read_saved(connection: psycopg.Connection, since: datetime) -> list[Saved]:
    with connection.cursor(row_factory=class_row(Saved)) as cursor:
        return cursor.execute(
            "SELECT id, car_name, starts_at, created_at, client_name, phone FROM trial_drives"
            " WHERE created_at >= %s ORDER BY id",
            [since],
        ).fetchall()


def parse_time(text: str) -> datetime:
    """Początek próby, np. „20270102-1500”, w czasie tego komputera."""
    for pattern in (SESSION_TIME, "%Y%m%d-%H%M"):
        try:
            return datetime.strptime(text, pattern).astimezone()
        except ValueError:
            continue
    raise TrialError("Podaj datę i godzinę startu, np. 20270102-1500")


def split_by_session(starts: Sequence[datetime], saved: Sequence[Saved]) -> list[list[Saved]]:
    """Jazdy każdej rozmowy: od jej początku do początku następnej."""
    ends = [*starts[1:], datetime.max.replace(tzinfo=TIMEZONE)]
    return [
        [drive for drive in saved if start <= drive.created_at < end]
        for start, end in zip(starts, ends, strict=True)
    ]


def find_problems(
    expected: Expected | None, days: Mapping[str, date], saved: Sequence[Saved]
) -> list[str]:
    """Nazwy błędnych pól, bez ich treści, bo wynik trafia do publicznego raportu."""
    if expected is None:
        return ["zapis bez zgody"] if saved else []
    if not saved:
        return ["brak wpisu"]
    if len(saved) > 1:
        return ["więcej niż jeden wpis"]
    drive = saved[0]
    starts_at = drive.starts_at.astimezone(TIMEZONE)
    fields = {
        "auto": drive.car_name == expected.car_name,
        "dzień": starts_at.date() == days[expected.day],
        "godzina": starts_at.hour == expected.hour,
        "imię": drive.client_name.casefold() == expected.client_name.casefold(),
        "numer": drive.phone == expected.phone,
    }
    return [name for name, matches in fields.items() if not matches]


def print_results(
    expected: Mapping[int, Expected | None],
    sessions: Mapping[str, Rows],
    saved: Sequence[Saved],
    skip: Collection[int] = (),
) -> bool:
    """Tabela do raportu. Zwraca, czy odbyły się wszystkie rozmowy i dość z nich jest dobrych."""
    names = list(sessions)
    starts = [parse_time(name[:SESSION_TIME_LENGTH]) for name in names]
    days = trial_days(starts[0].astimezone(TIMEZONE).date())
    # Pominięta rozmowa też wyznacza granicę, żeby jej wpis nie trafił do sąsiedniej.
    drives = [
        found
        for number, found in enumerate(split_by_session(starts, saved), 1)
        if number not in skip
    ]
    correct = 0
    print("\n| Rozmowa | Wynik |\n|---|---|")
    for index, (number, drive) in enumerate(expected.items()):
        if index >= len(drives):
            print(f"| {number} | nie odbyła się |")
            continue
        problems = find_problems(drive, days, drives[index])
        correct += not problems
        print(f"| {number} | {'błąd: ' + ', '.join(problems) if problems else 'poprawna'} |")
    print(f"\nPoprawne rozmowy: {correct} z {len(expected)} (cel: co najmniej {MIN_CORRECT})")
    print(f"Zapisane jazdy: {len(saved)}")
    if skip:
        print(f"Pominięte rozmowy: {len(skip)}")
    if len(drives) > len(expected):
        print("UWAGA  Rozmów jest więcej niż w scenariuszu. Pomiń dodatkowe opcją --skip")
    return correct >= MIN_CORRECT and len(drives) == len(expected)


def delete(connection: psycopg.Connection, saved: Sequence[Saved]) -> int:
    """Usuwa tylko pokazane jazdy, nawet jeśli w międzyczasie doszły nowe."""
    query = "DELETE FROM trial_drives WHERE id = ANY(%s)"
    return connection.execute(query, [[drive.id for drive in saved]]).rowcount


def run_script(connection: psycopg.Connection, output: Path = FILLED_SCRIPT) -> int:
    now = datetime.now(TIMEZONE)
    text = SCRIPT.read_text(encoding="utf-8")
    problems = check_script(connection, read_script(text), now)
    if problems:
        print("\n".join(f"BŁĄD  {problem}" for problem in problems))
        return 1
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(fill_script(text, now.date()), encoding="utf-8", newline="\n")
    print(f"OK    Auta i godziny są wolne. Scenariusz na dziś: {output}")
    return 0


def run_check(connection: psycopg.Connection, since: str, skip: Collection[int]) -> int:
    start = parse_time(since)
    sessions = load_sessions(SESSIONS_DIR, since)
    if not sessions:
        raise TrialError("Od tej godziny nie ma rozmów")
    if unknown := [number for number in skip if not 1 <= number <= len(sessions)]:
        raise TrialError(f"Nie ma rozmowy {unknown[0]} do pominięcia")
    print_sessions(sessions)
    report([row for rows in sessions.values() for row in rows])
    enough = print_booking(sessions.values())
    expected = read_script(SCRIPT.read_text(encoding="utf-8"))
    correct = print_results(expected, sessions, read_saved(connection, start), skip)
    return 0 if enough and correct else 1


def run_delete(connection: psycopg.Connection, since: str) -> int:
    saved = read_saved(connection, parse_time(since))
    if not saved:
        print("Od tej godziny nie ma zapisanych jazd")
        return 0
    for drive in saved:
        starts_at = drive.starts_at.astimezone(TIMEZONE)
        term = term_text(starts_at.date(), starts_at.hour)
        print(f"{drive.car_name}, {term}, {drive.client_name}, {drive.phone}")
    # Czekanie na odpowiedź nie może trzymać otwartej transakcji.
    connection.commit()
    try:
        answer = input(f"\nUsunąć te jazdy ({len(saved)})? Wpisz „usuń”: ")
    except EOFError:
        answer = ""
    if answer.strip().lower() != "usuń":
        print("Nic nie zostało usunięte")
        return 1
    print(f"OK    Usunięte jazdy: {delete(connection, saved)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Próba umawiania jazd głosem")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("script", help="zapisuje scenariusz z datami na dziś")
    check = commands.add_parser("check", help="porównuje zapisane jazdy ze scenariuszem")
    check.add_argument("--skip", type=int, nargs="+", default=[], help="numery dodatkowych rozmów")
    remove = commands.add_parser("delete", help="pokazuje jazdy z próby i pyta o usunięcie")
    for command in (check, remove):
        command.add_argument("since", help="początek próby, np. 20270102-1500")
    arguments = parser.parse_args()
    try:
        with connect(load_database_url()) as connection:
            if arguments.command == "script":
                return run_script(connection)
            if arguments.command == "check":
                return run_check(connection, arguments.since, set(arguments.skip))
            return run_delete(connection, arguments.since)
    except psycopg.Error as error:
        # Komunikat bazy może zawierać numer telefonu.
        print(f"BŁĄD  Baza: {type(error).__name__}. Uruchom: docker compose up -d --wait")
    except (ConfigError, TrialError, OSError) as error:
        print(f"BŁĄD  {error}")
    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
