"""Baza aut: uv run python -m app.db migrate oraz uv run python -m app.db seed <plik.csv>"""

import argparse
import csv
import logging
import sys
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from voice_agent.config import PROJECT_ROOT, ConfigError, load_database_url

MIGRATIONS_DIR = PROJECT_ROOT / "db"
CONNECT_TIMEOUT_S = 5
# Dowolna stała liczba: dwa polecenia naraz nie zmienią układu tabel równocześnie.
MIGRATION_LOCK = 20261225

TEXT_COLUMNS = (
    "brand",
    "model",
    "version",
    "fuel",
    "transmission",
    "drive",
    "body_type",
    "colour",
)
NUMBER_COLUMNS = (
    "id",
    "source_index",
    "year",
    "price_pln",
    "mileage_km",
    "power_hp",
    "doors",
)
CAR_COLUMNS = (*NUMBER_COLUMNS, *TEXT_COLUMNS, "engine_cm3", "features", "status")

logger = logging.getLogger(__name__)


class OfferError(Exception):
    """Plik z ofertą jest niepoprawny. Komunikat mówi, co poprawić."""


def connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url, connect_timeout=CONNECT_TIMEOUT_S)


@contextmanager
def private_transaction(
    pool: ConnectionPool, name: str, failure: type[Exception]
) -> Iterator[psycopg.Connection]:
    """Jedna transakcja. Komunikat bazy może zawierać dane klienta, więc go nie podajemy."""
    try:
        with pool.connection() as connection:
            yield connection
    except psycopg.Error as error:
        logger.error("%s: %s", name, type(error).__name__)
        raise failure from None


def migrate(connection: psycopg.Connection, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Wykonuje nowe pliki SQL, każdy raz. Błąd cofa wszystkie z tego uruchomienia."""
    applied_now = []
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(%s)", [MIGRATION_LOCK])
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        applied = {name for (name,) in connection.execute("SELECT name FROM schema_migrations")}
        for path in sorted(directory.glob("[0-9]*.sql")):
            if path.name in applied:
                continue
            connection.execute(path.read_text(encoding="utf-8").encode())
            connection.execute("INSERT INTO schema_migrations (name) VALUES (%s)", [path.name])
            applied_now.append(path.name)
    return applied_now


def parse_car(row: Mapping[str, str]) -> dict[str, Any]:
    texts = {name: row[name].strip() for name in TEXT_COLUMNS}
    empty = [name for name, value in texts.items() if not value]
    if empty:
        raise ValueError(f"puste pole {', '.join(empty)}")
    engine = row["engine_cm3"].strip()
    return {
        **texts,
        **{name: int(row[name]) for name in NUMBER_COLUMNS},
        # Pojemność ma w pliku zapis „1798.0”. Auta elektryczne jej nie mają.
        "engine_cm3": int(float(engine)) if engine else None,
        "features": [item.strip() for item in row["features"].split(";") if item.strip()],
        "status": "available",
    }


def read_offer(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {*CAR_COLUMNS} - {"status"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise OfferError(f"W pliku brakuje kolumn: {', '.join(sorted(missing))}")
        cars = []
        for row in reader:
            try:
                cars.append(parse_car(row))
            except (AttributeError, ValueError) as error:
                raise OfferError(f"Wiersz {reader.line_num}: {error}") from error
    return cars


def replace_cars(connection: psycopg.Connection, cars: Iterable[Mapping[str, Any]]) -> None:
    """Zastępuje całą ofertę. Błąd w jednym aucie zostawia poprzednią bez zmian."""
    query = sql.SQL("INSERT INTO cars ({}) VALUES ({})").format(
        sql.SQL(", ").join(map(sql.Identifier, CAR_COLUMNS)),
        sql.SQL(", ").join(map(sql.Placeholder, CAR_COLUMNS)),
    )
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("DELETE FROM cars")
        cursor.executemany(query, [{**car, "features": Jsonb(car["features"])} for car in cars])


def seed(connection: psycopg.Connection, path: Path, expected: int | None = None) -> int:
    cars = read_offer(path)
    if not cars:
        raise OfferError("Plik nie zawiera żadnego auta, oferta zostaje bez zmian")
    if expected is not None and len(cars) != expected:
        raise OfferError(f"Plik ma {len(cars)} aut zamiast {expected}, oferta zostaje bez zmian")
    replace_cars(connection, cars)
    return len(cars)


def main() -> int:
    parser = argparse.ArgumentParser(description="Baza aut")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="tworzy lub aktualizuje tabele")
    seed_parser = commands.add_parser("seed", help="zastępuje ofertę autami z pliku CSV")
    seed_parser.add_argument("path", type=Path)
    seed_parser.add_argument("--expect", type=int, help="odmów, gdy plik ma inną liczbę aut")
    arguments = parser.parse_args()
    try:
        with connect(load_database_url()) as connection:
            if arguments.command == "migrate":
                names = migrate(connection)
                print(f"OK    Zmiany w bazie: {', '.join(names) or 'brak nowych'}")
            else:
                count = seed(connection, arguments.path, arguments.expect)
                print(f"OK    Oferta w bazie: {count} aut")
    except psycopg.OperationalError as error:
        print(f"BŁĄD  Baza nie odpowiada. Uruchom: docker compose up -d --wait\n{error}")
        return 1
    except (ConfigError, OfferError, OSError, psycopg.Error) as error:
        print(f"BŁĄD  {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
