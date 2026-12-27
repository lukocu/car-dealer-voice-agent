import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app.db import connect, migrate, replace_cars
from voice_agent.config import ConfigError, load_database_url

# Osobna nazwa pozwala uruchomić części testów bazy jednocześnie.
TEST_DATABASE = os.getenv("TEST_DATABASE", "car_dealer_test")
# Testy uruchamiają prawdziwy serwer, a on nie może wysyłać rozmów do AI.
os.environ["RATE_CONVERSATIONS"] = "0"
# Nie może też dotknąć prawdziwego kalendarza pracownika.
os.environ["GOOGLE_CALENDAR_ID"] = "0"
CARS_FILE = Path(__file__).parent / "fixtures" / "cars.json"


@pytest.fixture(scope="session")
def sample_cars() -> list[dict[str, Any]]:
    """Zmyślona oferta. Prawdziwej nie ma w repozytorium."""
    return json.loads(CARS_FILE.read_text(encoding="utf-8"))


@pytest.fixture
def empty_database_url() -> Iterator[str]:
    """Pusta baza testowa. Nigdy nie jest to baza z ofertą."""
    try:
        url = load_database_url()
    except ConfigError:
        pytest.skip("brak DATABASE_URL w .env")
    name = sql.Identifier(TEST_DATABASE)
    drop = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name)
    with psycopg.connect(url, autocommit=True, connect_timeout=5) as admin:
        admin.execute(drop)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
        yield make_conninfo(url, dbname=TEST_DATABASE)
        admin.execute(drop)


@pytest.fixture
def database(empty_database_url, sample_cars) -> Iterator[psycopg.Connection]:
    with connect(empty_database_url) as connection:
        migrate(connection)
        replace_cars(connection, sample_cars)
        yield connection
