import csv
from pathlib import Path

import psycopg
import pytest

from app import db
from app.db import OfferError, connect, migrate, read_offer, replace_cars, seed
from voice_agent.config import PROJECT_ROOT, ConfigError, load_database_url

FULL_OFFER = PROJECT_ROOT / "db" / "local" / "cars_50.csv"
ROW = {
    "id": "7",
    "source_index": "900007",
    "brand": "Škoda",
    "model": "Superb",
    "version": "2.0 TDI",
    "year": "2017",
    "price_pln": "72000",
    "mileage_km": "140000",
    "power_hp": "150",
    "engine_cm3": "1968.0",
    "fuel": "diesel",
    "transmission": "automatyczna",
    "drive": "przedni",
    "body_type": "kombi",
    "doors": "5",
    "colour": "szary",
    "features": "światła LED; hak",
}


def write_offer(path: Path, *rows: dict[str, str]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def prices(connection: psycopg.Connection) -> list[tuple[int, int]]:
    return connection.execute("SELECT id, price_pln FROM cars ORDER BY id").fetchall()


def test_offer_row_keeps_polish_letters_and_types(tmp_path):
    (car,) = read_offer(write_offer(tmp_path / "offer.csv", ROW))

    assert car["brand"] == "Škoda"
    assert car["price_pln"] == 72000
    assert car["engine_cm3"] == 1968
    assert car["features"] == ["światła LED", "hak"]
    assert car["status"] == "available"


def test_electric_car_has_no_engine_size(tmp_path):
    (car,) = read_offer(write_offer(tmp_path / "offer.csv", {**ROW, "engine_cm3": ""}))

    assert car["engine_cm3"] is None


@pytest.mark.parametrize(
    ("change", "message"),
    [({"price_pln": "około 70 tys."}, "Wiersz 3"), ({"brand": " "}, "Wiersz 3: puste pole brand")],
)
def test_wrong_row_is_named(tmp_path, change, message):
    path = write_offer(tmp_path / "offer.csv", ROW, {**ROW, "id": "8", **change})

    with pytest.raises(OfferError, match=message):
        read_offer(path)


def test_missing_column_is_named(tmp_path):
    row = {name: value for name, value in ROW.items() if name != "price_pln"}

    with pytest.raises(OfferError, match="price_pln"):
        read_offer(write_offer(tmp_path / "offer.csv", row))


def test_missing_database_url_is_named():
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_database_url({"DATABASE_URL": " "})


def test_migrations_run_once(empty_database_url):
    with connect(empty_database_url) as connection:
        assert migrate(connection) == [
            "001_cars.sql",
            "002_trial_drives.sql",
            "003_conversations.sql",
            "004_staff.sql",
            "005_contact_requests.sql",
            "006_conversation_ratings.sql",
            "007_calendar_events.sql",
            "008_calendar_changes.sql",
            "009_access_links.sql",
        ]
        assert migrate(connection) == []


def test_failed_migration_leaves_no_trace(empty_database_url, tmp_path):
    (tmp_path / "001_ok.sql").write_text("CREATE TABLE first (id integer);", encoding="utf-8")
    (tmp_path / "002_bad.sql").write_text("CREATE TABLE second (id nonsense);", encoding="utf-8")

    with connect(empty_database_url) as connection:
        with pytest.raises(psycopg.Error):
            migrate(connection, tmp_path)
        tables = connection.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchone()

    assert tables == (0,)


def test_seed_replaces_offer_and_survives_reconnect(database, empty_database_url, tmp_path):
    path = write_offer(tmp_path / "offer.csv", ROW)

    assert seed(database, path, expected=1) == 1
    assert seed(database, path, expected=1) == 1
    database.commit()

    with connect(empty_database_url) as other:
        assert prices(other) == [(7, 72000)]


def test_unexpected_count_leaves_offer_unchanged(database, tmp_path):
    before = prices(database)

    with pytest.raises(OfferError, match="1 aut zamiast 50"):
        seed(database, write_offer(tmp_path / "offer.csv", ROW), expected=50)

    assert prices(database) == before


def test_empty_file_leaves_offer_unchanged(database, tmp_path):
    before = prices(database)
    path = tmp_path / "offer.csv"
    path.write_text(",".join(ROW) + "\n", encoding="utf-8")

    with pytest.raises(OfferError, match="żadnego auta"):
        seed(database, path)

    assert prices(database) == before


@pytest.mark.parametrize("change", [{"price_pln": 0}, {"id": 1}, {"status": "zgubione"}])
def test_rejected_car_leaves_offer_unchanged(database, sample_cars, change):
    before = prices(database)

    with pytest.raises(psycopg.Error):
        replace_cars(database, [*sample_cars[:3], {**sample_cars[3], **change}])

    assert prices(database) == before


def test_unreachable_database_gives_a_hint(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["app.db", "migrate"])
    # Port 1 na tym komputerze jest zamknięty, więc odmowa przychodzi od razu.
    monkeypatch.setattr(db, "load_database_url", lambda: "postgresql://u:tajne@127.0.0.1:1/x")
    monkeypatch.setattr(db, "CONNECT_TIMEOUT_S", 2)

    assert db.main() == 1
    output = capsys.readouterr().out
    assert "docker compose up" in output
    assert "tajne" not in output


@pytest.mark.skipif(not FULL_OFFER.is_file(), reason="pełnej oferty nie ma w repozytorium")
def test_full_offer_loads(database):
    assert seed(database, FULL_OFFER, expected=50) == 50
    assert database.execute(
        "SELECT count(*), count(DISTINCT (brand, model)), min(price_pln), max(price_pln),"
        " count(*) FILTER (WHERE engine_cm3 IS NULL) FROM cars WHERE status = 'available'"
    ).fetchone() == (50, 50, 24999, 239999, 1)
