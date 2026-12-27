import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.links import RESERVED_FOR, AccessLinksUnavailable, Entry, InvalidLabel, LinkStore
from app.session import TOKEN_LIFETIME

INVALID = Entry("invalid", 0)
NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
SECOND = timedelta(seconds=1)
DAY = timedelta(days=1)


@pytest.fixture
def store(database, empty_database_url):
    database.commit()
    with create_pool(empty_database_url) as pool:
        yield LinkStore(pool)


def add_entries(database, link_id, count, counted=True, name="rozmowa"):
    for number in range(count):
        database.execute(
            "INSERT INTO conversation_entries VALUES (%s, %s, %s, %s)",
            [f"{name}-{link_id}-{number}", link_id, NOW, NOW if counted else None],
        )
    database.commit()


def test_new_link_works_and_only_its_code_opens_it(store):
    link = store.create("Pani Zofia", NOW)

    (found,) = store.list(NOW)
    assert (found.id, found.label, found.state, found.remaining) == (
        link.id,
        "Pani Zofia",
        "active",
        5,
    )
    assert found.expires_at == NOW + 14 * DAY
    assert store.check(link.code, NOW) == Entry("active", 5)
    for code in ("", link.code[:-1], link.code + "a", "zmyślony", "\ud800"):
        assert store.check(code, NOW) == INVALID
        assert store.reserve(code, "pokój", NOW) == INVALID


def test_codes_are_long_and_different(store):
    codes = {store.create("Zofia", NOW).code for _ in range(5)}

    assert len(codes) == 5
    # Każdy znak niesie 6 bitów, a kod musi mieć co najmniej 128.
    assert all(len(code) * 6 >= 128 for code in codes)


@pytest.mark.parametrize(("counted", "state", "remaining"), [(4, "active", 1), (5, "used_up", 0)])
def test_fifth_conversation_uses_up_the_link(store, database, counted, state, remaining):
    other = store.create("Tomasz", NOW)
    link = store.create("Zofia", NOW)
    add_entries(database, link.id, counted)
    # Sama rezerwacja i rozmowa próbna nie zmniejszają liczby pozostałych.
    add_entries(database, link.id, 3, counted=False, name="rezerwacja")
    add_entries(database, None, 2, name="próba")

    found = store.check(link.code, NOW)

    assert (found.state, found.remaining) == (state, remaining)
    assert store.check(other.code, NOW).remaining == 5


def test_link_expires_after_fourteen_days(store):
    link = store.create("Zofia", NOW)

    assert store.check(link.code, NOW + 14 * DAY - SECOND).state == "active"
    assert store.check(link.code, NOW + 14 * DAY).state == "expired"


def test_disabled_link_stays_disabled(store, database):
    link = store.create("Zofia", NOW)
    add_entries(database, link.id, 5)

    assert store.disable(link.id, NOW)
    assert store.disable(link.id, NOW + DAY)

    assert store.check(link.code, NOW) == INVALID
    assert store.check(link.code, NOW + 20 * DAY) == INVALID
    assert database.execute("SELECT disabled_at FROM access_links").fetchone() == (NOW,)
    assert not store.disable(link.id + 1, NOW)


@pytest.mark.parametrize("disabled_after", [None, 3 * DAY, 20 * DAY])
def test_link_and_its_label_disappear_a_week_after_the_end(store, database, disabled_after):
    link = store.create("Zofia", NOW)
    add_entries(database, link.id, 2)
    end = NOW + 14 * DAY
    if disabled_after:
        assert store.disable(link.id, NOW + disabled_after)
        end = min(end, NOW + disabled_after)

    store.delete_old(end + 7 * DAY - SECOND)
    assert len(store.list(end + 7 * DAY - SECOND)) == 1
    # Panel nie pokazuje starego linku, nawet gdy strona jeszcze go nie usunęła.
    assert store.list(end + 7 * DAY) == []
    assert store.check(link.code, end + 7 * DAY) == INVALID
    assert not store.disable(link.id, end + 7 * DAY)

    store.delete_old(end + 7 * DAY)
    for table in ("access_links", "conversation_entries"):
        assert database.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)


def test_trial_conversation_is_forgotten_after_a_day(store, database):
    link = store.create("Zofia", NOW)
    add_entries(database, link.id, 1)
    add_entries(database, None, 1)

    store.delete_old(NOW + DAY - SECOND)
    assert database.execute("SELECT count(*) FROM conversation_entries").fetchone() == (2,)

    store.delete_old(NOW + DAY)
    rows = database.execute("SELECT link_id FROM conversation_entries").fetchall()
    assert rows == [(link.id,)]


@pytest.mark.parametrize(
    ("label", "saved"),
    [
        ("  Pani\u00a0Zofia \n Kia\t", "Pani Zofia Kia"),
        ("Zofia\u200b\x00\ud800", "Zofia"),
        ("ż" * 60, "ż" * 60),
        ("ż" * 61, None),
        ("", None),
        (" \n\u200b ", None),
    ],
)
def test_label_is_one_short_line(store, label, saved):
    if saved is None:
        with pytest.raises(InvalidLabel):
            store.create(label, NOW)
        assert store.list(NOW) == []
    else:
        assert store.create(label, NOW).label == saved
        assert store.list(NOW)[0].label == saved


def test_code_is_not_in_the_database_and_nothing_private_in_logs(store, database, caplog):
    caplog.set_level(logging.DEBUG)
    link = store.create("Zofia", NOW)
    rows = database.execute("SELECT to_jsonb(access_links)::text FROM access_links").fetchall()
    assert link.code not in str(rows)
    assert link.code.encode().hex() not in str(rows)

    database.execute("DROP TABLE conversation_entries, access_links")
    database.commit()
    for run in (
        lambda: store.create("Zofia", NOW),
        lambda: store.check(link.code, NOW),
        lambda: store.reserve(link.code, "pokój", NOW),
        lambda: store.reserve_trial("pokój", NOW),
        lambda: store.claim("pokój", NOW),
        lambda: store.disable(link.id, NOW),
    ):
        with pytest.raises(AccessLinksUnavailable) as failure:
            run()
        assert failure.value.__suppress_context__

    assert "Baza linków" in caplog.text
    for text in (repr(link), caplog.text):
        assert link.code not in text
        assert "Zofia" not in text


def test_database_refuses_two_links_with_the_same_code(store, database):
    store.create("Zofia", NOW)
    with pytest.raises(psycopg.errors.UniqueViolation):
        database.execute(
            "INSERT INTO access_links (label, code_hash, created_at, expires_at)"
            " SELECT label, code_hash, created_at, expires_at FROM access_links"
        )


def test_reservation_blocks_a_place_and_only_a_joined_agent_uses_it(store):
    link = store.create("Zofia", NOW)

    assert store.reserve(link.code, "pokój", NOW) == Entry("active", 5)
    assert store.check(link.code, NOW) == Entry("active", 5)
    assert store.claim("inny pokój", NOW) is False
    assert store.claim("pokój", NOW) is True
    assert store.check(link.code, NOW) == Entry("active", 4)
    # Drugie wejście z tym samym tokenem tworzy pokój o tej samej nazwie.
    assert store.claim("pokój", NOW) is False
    assert store.check(link.code, NOW) == Entry("active", 4)


def test_unused_reservation_gives_the_place_back(store):
    link = store.create("Zofia", NOW)
    for number in range(4):
        store.reserve(link.code, f"stary-{number}", NOW)
        assert store.claim(f"stary-{number}", NOW)
    assert store.reserve(link.code, "porzucony", NOW).state == "active"
    end = NOW + RESERVED_FOR

    assert store.reserve(link.code, "za wcześnie", end - SECOND) == Entry("busy", 1)
    assert store.check(link.code, end - SECOND) == Entry("busy", 1)
    assert store.claim("za wcześnie", end - SECOND) is False
    assert store.claim("porzucony", end) is False
    assert store.reserve(link.code, "nowy", end) == Entry("active", 1)
    assert store.claim("nowy", end) is True
    assert store.reserve(link.code, "szósty", end) == Entry("used_up", 0)


def test_reservation_outlives_the_token():
    # Agent dołącza po kliencie, a zegary serwerów trochę się różnią.
    assert RESERVED_FOR >= TOKEN_LIFETIME + timedelta(minutes=1)


def test_expired_link_refuses_but_a_reserved_conversation_may_start(store):
    link = store.create("Zofia", NOW)
    end = NOW + 14 * DAY
    store.reserve(link.code, "ostatni", end - SECOND)

    assert store.reserve(link.code, "za późno", end) == Entry("expired", 5)
    assert store.claim("ostatni", end) is True


def test_disabling_stops_a_reserved_conversation_but_not_a_running_one(store):
    link = store.create("Zofia", NOW)
    store.reserve(link.code, "trwa", NOW)
    store.reserve(link.code, "czeka", NOW)
    assert store.claim("trwa", NOW)

    store.disable(link.id, NOW)

    assert store.claim("czeka", NOW) is False
    assert store.reserve(link.code, "nowy", NOW) == INVALID
    assert store.list(NOW)[0].remaining == 4


def test_equal_starts_never_exceed_five_conversations(empty_database_url, database):
    database.commit()
    # Tyle połączeń, żeby starty naprawdę szły naraz.
    with ConnectionPool(empty_database_url, min_size=12, max_size=12) as pool:
        pool.wait()
        store = LinkStore(pool)
        link = store.create("Zofia", NOW)
        rooms = [f"pokój-{number}" for number in range(24)]
        with ThreadPoolExecutor(12) as threads:
            entries = list(threads.map(lambda room: store.reserve(link.code, room, NOW), rooms))
            reserved = [
                room for room, entry in zip(rooms, entries, strict=True) if entry.state == "active"
            ]
            assert len(reserved) == 5
            assert {entry.state for entry in entries} == {"active", "busy"}
            # Każdy pokój próbuje zaliczyć trzech agentów naraz.
            claims = list(threads.map(lambda room: store.claim(room, NOW), rooms * 3))
        assert sum(claims) == 5
        assert store.check(link.code, NOW) == Entry("used_up", 0)


def test_trial_is_counted_once_and_uses_no_link(store):
    link = store.create("Zofia", NOW)
    store.reserve_trial("próba", NOW)
    store.reserve_trial("porzucona", NOW)

    assert store.claim("próba", NOW) is True
    assert store.claim("próba", NOW) is False
    assert store.claim("porzucona", NOW + RESERVED_FOR) is False
    assert store.check(link.code, NOW) == Entry("active", 5)
