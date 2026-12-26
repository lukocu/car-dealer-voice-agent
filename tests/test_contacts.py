import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import psycopg
import pytest

from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.contacts import ContactStore, ContactsUnavailable
from app.db import MIGRATIONS_DIR, connect, migrate

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
PHONE = "512045678"
MATTER = "kredyt na Mazdę 6"
KEY = UUID(int=1)


@pytest.fixture
def store(database, empty_database_url):
    database.commit()
    with create_pool(empty_database_url) as pool:
        yield ContactStore(pool)


def save(store, key=None, matter=MATTER, now=NOW):
    return store.save(key or uuid4(), "Anna", PHONE, matter, now)


def count(database):
    (number,) = database.execute("SELECT count(*) FROM contact_requests").fetchone()
    database.commit()
    return number


def test_saved_request_matches_what_client_confirmed(store):
    contact = store.get(save(store).id, NOW)

    assert (contact.client_name, contact.phone, contact.matter) == ("Anna", PHONE, MATTER)
    assert contact.created_at == NOW
    assert (contact.handled_at, contact.conversation_id, contact.is_example) == (None, None, False)
    assert store.get(999, NOW) is None


def test_repeated_save_returns_the_same_request(store, database):
    first = save(store, KEY)

    assert save(store, KEY, now=NOW + timedelta(minutes=1)) == first
    assert count(database) == 1
    # Następne podsumowanie to nowa prośba, nawet z tymi samymi danymi.
    assert save(store).id != first.id


def test_identical_saves_at_once_give_one_request(store, database):
    barrier = threading.Barrier(2)

    def run(key):
        barrier.wait()
        return save(store, key)

    with ThreadPoolExecutor(2) as executor:
        for number in range(8):
            first, second = executor.map(run, [UUID(int=number)] * 2)
            assert first == second
    assert count(database) == 8


def test_list_has_newest_first_and_no_phone(store):
    numbers = [save(store, now=NOW - timedelta(hours=hours)).id for hours in (2, 1, 3)]

    rows = store.waiting(NOW)

    assert [row.id for row in rows] == [numbers[1], numbers[0], numbers[2]]
    assert (rows[0].client_name, rows[0].matter) == ("Anna", MATTER)
    assert PHONE not in str([vars(row) for row in rows])


def test_handled_request_leaves_the_list_and_can_return(store):
    number = save(store).id
    later = NOW + timedelta(hours=1)

    assert store.set_handled(number, True, NOW)
    assert store.waiting(NOW) == []
    assert store.set_handled(number, True, later)
    assert store.get(number, later).handled_at == NOW

    assert store.set_handled(number, False, later)
    assert [row.id for row in store.waiting(later)] == [number]
    assert store.get(number, later).handled_at is None
    assert not store.set_handled(999, True, NOW)


def test_request_disappears_after_seven_days_but_example_stays(store, database):
    limit, old, handled, example = (
        save(store, now=NOW - age).id
        for age in (
            timedelta(days=7),
            timedelta(days=7, seconds=1),
            timedelta(days=8),
            timedelta(days=9),
        )
    )
    database.execute("UPDATE contact_requests SET handled_at = now() WHERE id = %s", [handled])
    database.execute("UPDATE contact_requests SET is_example = true WHERE id = %s", [example])
    database.commit()

    # Panel nie pokazuje ani nie zmienia starej prośby, zanim ruszy sprzątanie.
    assert [row.id for row in store.waiting(NOW)] == [limit, example]
    assert store.get(old, NOW) is None
    assert not store.set_handled(old, True, NOW)

    assert store.delete_old(NOW) == 2
    left = database.execute("SELECT id FROM contact_requests ORDER BY id").fetchall()
    assert left == [(limit,), (example,)]


@pytest.mark.parametrize(
    ("name", "phone", "matter"),
    [
        ("", PHONE, MATTER),
        ("Anna", "51204567", MATTER),
        ("Anna", "+48512045", MATTER),
        ("Anna", PHONE, "ab"),
        ("Anna", PHONE, "a" * 121),
        ("Anna", PHONE, "kredyt\nna Mazdę"),
    ],
)
def test_wrong_data_is_refused(store, database, name, phone, matter):
    with pytest.raises(ContactsUnavailable):
        store.save(uuid4(), name, phone, matter, NOW)
    assert count(database) == 0


@pytest.mark.parametrize("matter", ["rabat", "ż" * 120])
def test_short_and_longest_matter_are_saved(store, matter):
    assert save(store, matter=matter).matter == matter


def test_existing_database_gets_the_new_table(empty_database_url, tmp_path):
    older = [path for path in sorted(MIGRATIONS_DIR.glob("[0-9]*.sql")) if path.name < "005"]
    for path in older:
        (tmp_path / path.name).write_bytes(path.read_bytes())

    with connect(empty_database_url) as connection:
        migrate(connection, tmp_path)
        connection.execute(
            "INSERT INTO conversations (started_at, ended_at, messages)"
            """ VALUES (now(), now(), '[{"role": "client"}]')"""
        )
        assert "005_contact_requests.sql" in migrate(connection)
        assert connection.execute("SELECT count(*) FROM conversations").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM contact_requests").fetchone() == (0,)


def test_database_failure_is_reported_without_client_data(store, database, caplog):
    # Baza odmawia zapisu komunikatem, w którym jest cały wiersz z danymi klienta.
    database.execute("ALTER TABLE contact_requests ADD CHECK (id > 100)")
    database.commit()

    with caplog.at_level(logging.DEBUG), pytest.raises(ContactsUnavailable) as failure:
        save(store)

    assert "CheckViolation" in caplog.text
    for private in ("Anna", PHONE, "Mazdę"):
        assert private not in caplog.text + str(failure.value)
    assert failure.value.__suppress_context__


def test_client_data_is_not_printed(store):
    text = repr(save(store)) + repr(store.waiting(NOW))

    for private in ("Anna", PHONE, "Mazdę"):
        assert private not in text


def test_request_cannot_point_to_a_missing_conversation(store, database):
    number = save(store).id

    with pytest.raises(psycopg.IntegrityError):
        database.execute(
            "UPDATE contact_requests SET conversation_id = 999 WHERE id = %s", [number]
        )


def test_stopped_database_is_reported(monkeypatch):
    monkeypatch.setattr("app.cars.QUERY_TIMEOUT_S", 1)
    with create_pool("postgresql://nikt@127.0.0.1:1/brak") as pool:
        store = ContactStore(pool)
        for work in (
            lambda: save(store),
            lambda: store.waiting(NOW),
            lambda: store.get(1, NOW),
            lambda: store.set_handled(1, True, NOW),
        ):
            with pytest.raises(ContactsUnavailable):
                work()
