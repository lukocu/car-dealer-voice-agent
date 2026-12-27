import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest

from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.contacts import ContactStore
from app.conversations import (
    HIDDEN_NUMBER,
    RETRY_AFTER,
    BookedDrive,
    ConversationStore,
    ConversationsUnavailable,
    DriveTerm,
    Message,
    first_words,
)
from app.db import MIGRATIONS_DIR, connect, migrate
from app.rating import Rating, RatingLabel

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
PHONE = "512345678"
DRIVE = BookedDrive("Kia Ceed", NOW + timedelta(days=1), "Anna", PHONE)
MESSAGES = (
    Message("assistant", "Dzień dobry", NOW - timedelta(minutes=3)),
    Message("client", "Szukam Škody za 45 000 zł", NOW - timedelta(minutes=2)),
    Message("client", "Nazywam się Anna", NOW - timedelta(minutes=1), interrupted=True),
)


@pytest.fixture
def store(database, empty_database_url):
    database.commit()
    with create_pool(empty_database_url) as pool:
        yield ConversationStore(pool)


def save(store, ended_at=NOW, messages=MESSAGES, drives=()):
    return store.save(ended_at - timedelta(minutes=3), ended_at, messages, drives)


def ask_for_contact(database_url):
    with create_pool(database_url) as pool:
        return ContactStore(pool).save(uuid4(), "Anna", PHONE, "kredyt", NOW).id


def linked(database):
    query = "SELECT id, conversation_id FROM contact_requests ORDER BY id"
    found = database.execute(query).fetchall()
    database.commit()
    return found


def make_example(database, number):
    database.execute("UPDATE conversations SET is_example = true WHERE id = %s", [number])
    database.commit()


def test_opened_conversation_matches_what_was_saved(store):
    conversation = store.get(save(store, drives=[DRIVE]), NOW)

    assert conversation.messages == MESSAGES
    assert conversation.drives == (DRIVE,)
    assert (conversation.started_at, conversation.ended_at) == (NOW - timedelta(minutes=3), NOW)
    assert not conversation.is_example
    assert store.get(999, NOW) is None


def test_requests_from_the_conversation_lead_to_it(store, database, empty_database_url):
    first, other, second = (ask_for_contact(empty_database_url) for _ in range(3))

    number = store.save(NOW, NOW, MESSAGES, (), [first, second])

    assert linked(database) == [(first, number), (other, None), (second, number)]


def test_request_stays_without_the_conversation(store, database, empty_database_url):
    contact = ask_for_contact(empty_database_url)
    # Rozmowa nie zapisuje się, bo nie ma w niej żadnej wypowiedzi.
    with pytest.raises(ConversationsUnavailable):
        store.save(NOW, NOW, (), (), [contact])
    assert linked(database) == [(contact, None)]

    store.save(NOW, NOW, MESSAGES, (), [contact])
    store.delete_old(NOW + timedelta(days=8))
    assert linked(database) == [(contact, None)]


def test_failed_link_does_not_leave_half_a_save(store, database, empty_database_url):
    contact = ask_for_contact(empty_database_url)
    database.execute("ALTER TABLE contact_requests ADD CHECK (conversation_id IS NULL)")
    database.commit()

    with pytest.raises(ConversationsUnavailable):
        store.save(NOW, NOW, MESSAGES, (), [contact])

    assert store.list(NOW) == []
    assert linked(database) == [(contact, None)]


def book(database, day=1):
    """Jazda w bazie i jej kopia, taka jak w zapisie rozmowy."""
    starts_at = NOW + timedelta(days=day)
    (number,) = database.execute(
        "INSERT INTO trial_drives (car_id, car_name, starts_at, place, client_name, phone)"
        " VALUES (1, 'Kia Ceed', %s, 1, 'Anna', %s) RETURNING id",
        [starts_at, PHONE],
    ).fetchone()
    database.commit()
    return replace(DRIVE, starts_at=starts_at, id=number)


def test_conversation_shows_what_happened_to_the_drive_later(store, database):
    same, moved, cancelled, returned = (book(database, day) for day in (1, 2, 3, 4))
    number = save(store, drives=[same, moved, cancelled, returned, DRIVE])
    later = NOW + timedelta(days=9)

    def change(drive, starts_at):
        database.execute(
            "UPDATE trial_drives SET starts_at = %s WHERE id = %s", [starts_at, drive.id]
        )
        database.commit()

    change(moved, later)
    change(returned, later + timedelta(hours=1))
    change(returned, returned.starts_at)
    database.execute("DELETE FROM trial_drives WHERE id = %s", [cancelled.id])
    database.commit()

    expected = [
        ("booked", same.starts_at),
        ("moved", later),
        ("cancelled", cancelled.starts_at),
        ("booked", returned.starts_at),
        ("booked", DRIVE.starts_at),
    ]
    conversation, (row,) = store.get(number, NOW), store.list(NOW)
    assert [(drive.state, drive.starts_at) for drive in conversation.drives] == expected
    assert [(drive.state, drive.starts_at) for drive in row.drives] == expected
    assert conversation.rating.level == row.rating.level == "hot"


def test_only_cancelled_drive_keeps_the_conversation_hot(store, database):
    number = save(store, drives=[book(database)])
    database.execute("DELETE FROM trial_drives")
    database.commit()

    assert store.get(number, NOW).rating.level == "hot"
    assert store.claim_unrated(NOW) is None


def test_copy_has_the_drive_number_but_no_state(store, database):
    save(store, drives=[book(database)])

    ((copies,),) = database.execute("SELECT drives FROM conversations").fetchall()

    assert set(copies[0]) == {"id", "car_name", "starts_at", "client_name", "phone"}


def test_conversation_saved_before_drive_numbers_still_opens(store, database):
    number = save(store, drives=[DRIVE])
    database.execute("UPDATE conversations SET drives = drives #- '{0,id}'")
    database.commit()

    assert store.get(number, NOW).drives == (DRIVE,)
    assert store.list(NOW)[0].drives == (DriveTerm("Kia Ceed", DRIVE.starts_at),)


def test_list_has_client_words_and_drive_but_no_contact_data(store):
    number = save(store, drives=[DRIVE])

    (row,) = store.list(NOW)

    assert (row.id, row.first_words) == (number, "Szukam Škody za 45 000 zł")
    assert row.drives == (DriveTerm("Kia Ceed", DRIVE.starts_at),)
    assert "Anna" not in str(vars(row))
    assert PHONE not in str(vars(row))


def test_recently_ended_conversation_is_first(store):
    numbers = [save(store, NOW - timedelta(hours=hours)) for hours in (2, 1, 3)]

    assert [row.id for row in store.list(NOW)] == [numbers[1], numbers[0], numbers[2]]


def test_conversation_disappears_after_seven_days_but_example_stays(store, database):
    fresh, limit, old, example = (
        save(store, NOW - age)
        for age in (
            timedelta(days=6),
            timedelta(days=7),
            timedelta(days=7, seconds=1),
            timedelta(days=8),
        )
    )
    make_example(database, example)

    # Panel nie pokazuje starej rozmowy, zanim ruszy sprzątanie.
    assert [row.id for row in store.list(NOW)] == [fresh, limit, example]
    assert store.get(old, NOW) is None
    assert store.get(example, NOW).is_example

    assert store.delete_old(NOW) == 1
    left = database.execute("SELECT id FROM conversations ORDER BY id").fetchall()
    assert left == [(fresh,), (limit,), (example,)]


@pytest.mark.parametrize(
    "text",
    [
        "512345678",
        "512 345 678",
        "512-345-678",
        "512 34 56 78",
        "5 1 2 3 4 5 6 7 8",
        "512, 345, 678",
        "512. 345. 678",
        "+48 512 345 678",
        "48512345678",
        "+48512345678",
    ],
)
def test_phone_is_hidden_on_the_list(text):
    assert first_words(f"Mój numer to {text}.") == f"Mój numer to {HIDDEN_NUMBER}."


@pytest.mark.parametrize(
    "text",
    [
        "Od 45 000 do 60 000 zł",
        "Cena 45 000, 60 000",
        "Od 100 000, 120 000 zł",
        "Od 100 000 120 000 zł",
        "Przebieg 125 000 km, rok 2019",
        "Rocznik 2015, 45 000 zł",
        "Do 1 250 000 zł",
    ],
)
def test_prices_and_mileage_stay_on_the_list(text):
    assert first_words(text) == text


def test_long_first_words_are_cut_after_hiding_the_number():
    text = first_words("a" * 155 + " 512 345 678 " + "b" * 50)

    assert "512" not in text
    assert text.endswith("…")
    assert len(text) <= 161


@pytest.mark.parametrize(
    ("minutes", "messages"), [(-1, '[{"role": "client"}]'), (1, "[]"), (1, '{"role": "client"}')]
)
def test_table_itself_refuses_wrong_conversations(database, minutes, messages):
    with pytest.raises(psycopg.IntegrityError):
        database.execute(
            "INSERT INTO conversations (started_at, ended_at, messages) VALUES (%s, %s, %s)",
            [NOW, NOW + timedelta(minutes=minutes), messages],
        )


def test_existing_database_gets_the_new_table(empty_database_url, tmp_path):
    older = ("001_cars.sql", "002_trial_drives.sql")
    for name in older:
        (tmp_path / name).write_bytes((MIGRATIONS_DIR / name).read_bytes())

    with connect(empty_database_url) as connection:
        assert migrate(connection, tmp_path) == list(older)
        assert "003_conversations.sql" in migrate(connection)
        assert connection.execute("SELECT count(*) FROM conversations").fetchone() == (0,)


RATING = Rating("warm", "Klient szuka Škody.", "thinking", "Klient musi się zastanowić.")


def test_rating_is_visible_on_the_list_and_in_the_conversation(store):
    number = save(store)
    assert store.list(NOW)[0].rating is None

    assert store.claim_unrated(NOW).messages == MESSAGES
    assert store.get(number, NOW).rating is None
    store.save_rating(number, RATING, NOW)

    assert store.get(number, NOW).rating == RATING
    assert store.get(number, NOW).rating.by_ai
    assert store.list(NOW)[0].rating == RatingLabel(RATING.level, RATING.reason)
    assert store.claim_unrated(NOW + timedelta(days=1)) is None


@pytest.mark.parametrize("rating", [Rating("unclear", None), Rating("cold", "Pytał.", "not_said")])
def test_rating_without_sentences_is_saved(store, rating):
    number = save(store)
    store.claim_unrated(NOW)
    store.save_rating(number, rating, NOW)

    assert store.get(number, NOW).rating == rating


def test_first_rating_stays(store):
    number = save(store)
    store.claim_unrated(NOW)
    store.save_rating(number, RATING, NOW)
    store.save_rating(number, Rating("unclear", None), NOW)

    assert store.get(number, NOW).rating == RATING


def test_drive_is_hot_and_never_goes_to_ai(store):
    number = save(store, drives=[DRIVE])

    assert store.claim_unrated(NOW) is None
    assert store.get(number, NOW).rating == Rating("hot", "Klient umówił jazdę próbną: Kia Ceed.")
    assert store.list(NOW)[0].rating.level == "hot"


def test_newest_is_rated_first_without_examples_and_old_ones(store, database):
    older, newest, _, example = (save(store, NOW - timedelta(days=days)) for days in (2, 1, 8, 0))
    make_example(database, example)

    assert [store.claim_unrated(NOW).id for _ in range(2)] == [newest, older]
    assert store.claim_unrated(NOW) is None


def test_rating_is_tried_five_times(store):
    save(store)
    now = NOW
    for wait in RETRY_AFTER:
        assert store.claim_unrated(now)
        now += wait
        assert store.claim_unrated(now - timedelta(seconds=1)) is None
    assert store.claim_unrated(now)
    assert store.claim_unrated(now + timedelta(days=5)) is None


def test_two_servers_do_not_rate_the_same_conversation(store):
    for _ in range(5):
        save(store)
    start = Barrier(4)

    def claim(_):
        start.wait()
        return [found.id for _ in range(5) if (found := store.claim_unrated(NOW))]

    with ThreadPoolExecutor(4) as servers:
        claimed = [number for numbers in servers.map(claim, range(4)) for number in numbers]

    assert claimed
    assert len(claimed) == len(set(claimed))


def test_rating_disappears_with_the_conversation(store, database):
    number = save(store)
    store.claim_unrated(NOW)
    store.save_rating(number, RATING, NOW)
    store.delete_old(NOW + timedelta(days=8))
    # Ocena przyszła, gdy rozmowy już nie było.
    store.save_rating(number, RATING, NOW)

    assert database.execute("SELECT count(*) FROM conversation_ratings").fetchone() == (0,)


@pytest.mark.parametrize(
    "values",
    [
        "'lukewarm', 'Pytał.', 'price', 'Za drogo.', now()",
        "'warm', 'Pytał.', 'weather', 'Pada.', now()",
        "'warm', NULL, 'price', 'Za drogo.', now()",
        "'warm', 'Pytał.', NULL, NULL, now()",
        "'warm', 'Pytał.', 'price', NULL, now()",
        "'warm', 'Pytał.', 'not_said', 'Nie wiem.', now()",
        "'warm', 'Pytał.', 'price', 'Za drogo.', NULL",
        "'unclear', 'Pytał.', NULL, NULL, now()",
        "'warm', E'Pytał\\no auto.', 'price', 'Za drogo.', now()",
        "NULL, 'Pytał.', NULL, NULL, NULL",
    ],
)
def test_table_itself_refuses_half_a_rating(store, database, values):
    number = save(store)
    with pytest.raises(psycopg.errors.CheckViolation):
        database.execute(
            "INSERT INTO conversation_ratings (conversation_id, attempts, level, basis, reason,"
            f" reason_detail, rated_at) VALUES (%s, 1, {values})",
            [number],
        )


def test_database_failure_is_reported_without_client_data(store, database, caplog):
    # Baza odmawia zapisu komunikatem, w którym jest cały wiersz z treścią rozmowy.
    database.execute("ALTER TABLE conversations ADD CHECK (id > 100)")
    database.commit()

    with caplog.at_level(logging.DEBUG), pytest.raises(ConversationsUnavailable) as failure:
        save(store, drives=[DRIVE])

    assert "CheckViolation" in caplog.text
    for private in ("Anna", PHONE, "Škody"):
        assert private not in caplog.text + str(failure.value)
    assert failure.value.__suppress_context__


def test_client_data_is_not_printed(store):
    text = repr(store.get(save(store, drives=[DRIVE]), NOW)) + repr(store.list(NOW))

    for private in ("Anna", PHONE, "Škody"):
        assert private not in text


def test_stopped_database_is_reported(monkeypatch):
    monkeypatch.setattr("app.cars.QUERY_TIMEOUT_S", 1)
    with create_pool("postgresql://nikt@127.0.0.1:1/brak") as pool:
        store = ConversationStore(pool)
        for work in (lambda: store.list(NOW), lambda: store.get(1, NOW), lambda: save(store)):
            with pytest.raises(ConversationsUnavailable):
                work()
