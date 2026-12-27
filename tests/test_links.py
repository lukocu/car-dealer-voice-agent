import logging
from datetime import datetime, timedelta

import psycopg
import pytest

from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.links import AccessLinksUnavailable, InvalidLabel, LinkStore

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

    found = store.find(link.code, NOW)
    assert (found.id, found.label, found.state, found.remaining) == (
        link.id,
        "Pani Zofia",
        "active",
        5,
    )
    assert found.expires_at == NOW + 14 * DAY
    assert store.list(NOW) == [found]
    for code in ("", link.code[:-1], link.code + "a", "zmyślony", "\ud800"):
        assert store.find(code, NOW) is None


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

    found = store.find(link.code, NOW)

    assert (found.state, found.remaining) == (state, remaining)
    assert store.find(other.code, NOW).remaining == 5


def test_link_expires_after_fourteen_days(store):
    link = store.create("Zofia", NOW)

    assert store.find(link.code, NOW + 14 * DAY - SECOND).state == "active"
    assert store.find(link.code, NOW + 14 * DAY).state == "expired"


def test_disabled_link_stays_disabled(store, database):
    link = store.create("Zofia", NOW)
    add_entries(database, link.id, 5)

    assert store.disable(link.id, NOW)
    assert store.disable(link.id, NOW + DAY)

    assert store.find(link.code, NOW).state == "disabled"
    assert store.find(link.code, NOW + 20 * DAY) is None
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
    assert store.find(link.code, end + 7 * DAY) is None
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

    database.execute("DROP TABLE access_links CASCADE")
    database.commit()
    for run in (
        lambda: store.create("Zofia", NOW),
        lambda: store.find(link.code, NOW),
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
