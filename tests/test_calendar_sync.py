import asyncio
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import unquote

import pytest
import requests
from fastapi.testclient import TestClient

from app import calendar_sync, main
from app.calendar_rules import TIMEZONE, slot_start
from app.calendar_sync import CalendarSync, Changes
from app.cars import create_pool
from app.cleanup import clean_up
from app.google_calendar import GoogleCalendar
from voice_agent.config import ConfigError

CALENDAR_ID = "jazdy@test"
NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
NOTHING = Changes(added=0, erased=0, refused=0)


class FakeGoogle:
    """Kalendarz w pamięci. Zachowuje się tak jak prawdziwy w `probe.check_calendar`."""

    def __init__(self):
        self.events = {}
        self.asked = []
        # Co zrobić z zapytaniem: (metoda, numer wpisu) -> odpowiedź albo błąd.
        self.before = lambda method, event_id: None
        # Zmiana się udała, ale odpowiedź nie dotarła.
        self.after = lambda method, event_id: None
        self._lock = threading.Lock()

    def request(self, method, address, json=None, headers=None, **_):
        event_id = unquote(address.partition("/events")[2].strip("/")) or None
        event_id = event_id or (json or {}).get("id")
        self.asked.append((method, event_id))
        if code := self.before(method, event_id):
            return reply(code)
        with self._lock:
            answer = self._answer(method, event_id, json)
        if code := self.after(method, event_id):
            return reply(code)
        return answer

    def _answer(self, method, event_id, fields):
        if method == "GET":
            return reply(200, {"items": list(self.events.values())})
        if method == "POST":
            if event_id in self.events:
                return reply(409)
            self.events[event_id] = fields | {"status": "confirmed", "etag": "1"}
            return reply(200)
        event = self.events.get(event_id)
        if event is None:
            return reply(404)
        if method == "PATCH":
            event.update(fields)
            return reply(200)
        if event["status"] == "cancelled":
            return reply(410)
        # Kosz zachowuje treść wpisu.
        event["status"] = "cancelled"
        return reply(204)

    def visible(self):
        return [event for event in self.events.values() if event["status"] == "confirmed"]


def reply(code, body=None):
    answer = requests.Response()
    answer.status_code = code
    answer._content = json.dumps(body or {}).encode()
    return answer


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def pool(database, empty_database_url):
    database.commit()
    with create_pool(empty_database_url) as pool:
        yield pool


@pytest.fixture
def sync(pool, google):
    return CalendarSync(pool, GoogleCalendar(google, CALENDAR_ID))


def book(database, days=1, hour=10, car_id=1, name="Zenobia", now=NOW):
    starts_at = slot_start(now.date() + timedelta(days=days), hour)
    (number,) = database.execute(
        "INSERT INTO trial_drives (car_id, car_name, starts_at, place, client_name, phone)"
        " VALUES (%s, 'Kia Ceed', %s, 1, %s, '501234567') RETURNING id",
        [car_id, starts_at, name],
    ).fetchone()
    database.commit()
    return number


def cancel(database, number):
    database.execute("DELETE FROM trial_drives WHERE id = %s", [number])
    database.commit()


def links(database):
    found = database.execute(
        "SELECT drive_id, added_at IS NOT NULL FROM calendar_events ORDER BY drive_id"
    ).fetchall()
    database.commit()
    return found


def test_drive_gets_an_event_with_car_name_and_phone(sync, google, database):
    number = book(database)

    assert sync.run(NOW) == Changes(added=1, erased=0, refused=0)

    [event] = google.visible()
    assert event["summary"] == "Kia Ceed, Zenobia"
    assert event["description"] == "Telefon: 501 234 567"
    assert event["start"]["dateTime"] == "2026-09-08T10:00:00+02:00"
    assert event["end"]["dateTime"] == "2026-09-08T11:00:00+02:00"
    assert links(database) == [(number, True)]


def test_next_comparison_changes_nothing(sync, google, database):
    book(database)
    sync.run(NOW)
    google.asked.clear()

    assert sync.run(NOW) == NOTHING

    assert google.asked == [("GET", None)]


def test_past_drive_does_not_get_an_event(sync, google, database):
    book(database, days=0, hour=12)
    book(database, days=-1)

    assert sync.run(NOW) == NOTHING

    assert google.events == {}


def test_drive_that_passed_during_an_outage_is_not_added_later(sync, google, database):
    book(database)
    google.before = lambda method, _: 503 if method == "POST" else None
    with pytest.raises(calendar_sync.CalendarUnavailable):
        sync.run(NOW)
    google.before = lambda *_: None

    assert sync.run(NOW + timedelta(days=2)) == NOTHING

    assert google.events == {}


def test_lost_answer_does_not_make_a_second_event(sync, google, database):
    number = book(database)
    google.after = lambda method, _: 500 if method == "POST" else None
    with pytest.raises(calendar_sync.CalendarUnavailable):
        sync.run(NOW)
    assert links(database) == [(number, False)]
    google.after = lambda *_: None

    assert sync.run(NOW).added == 1

    assert len(google.events) == 1
    assert links(database) == [(number, True)]


def test_two_servers_make_one_event_per_drive(pool, google, database):
    for hour in range(9, 17):
        book(database, hour=hour)
    barrier = threading.Barrier(2)

    def run():
        barrier.wait()
        CalendarSync(pool, GoogleCalendar(google, CALENDAR_ID)).run(NOW)

    with ThreadPoolExecutor(2) as executor:
        for done in [executor.submit(run) for _ in range(2)]:
            done.result()

    assert len(google.events) == 8
    assert all(added for _, added in links(database))


def test_removed_drive_leaves_no_client_data_even_in_the_trash(sync, google, database):
    number = book(database)
    sync.run(NOW)
    cancel(database, number)

    assert sync.run(NOW) == Changes(added=0, erased=1, refused=0)

    assert google.visible() == []
    assert "Zenobia" not in str(google.events)
    assert "501" not in str(google.events)
    assert links(database) == []


def test_event_deleted_by_staff_is_erased_from_the_trash_too(sync, google, database):
    number = book(database)
    sync.run(NOW)
    [event] = google.events.values()
    event["status"] = "cancelled"
    cancel(database, number)

    sync.run(NOW)

    assert google.visible() == []
    assert "Zenobia" not in str(google.events)


@pytest.mark.parametrize("step", ["PATCH", "DELETE"])
@pytest.mark.parametrize("moment", ["before", "after"])
def test_link_stays_until_the_data_is_erased(sync, google, database, step, moment):
    number = book(database)
    sync.run(NOW)
    cancel(database, number)
    setattr(google, moment, lambda method, _: 500 if method == step else None)
    with pytest.raises(calendar_sync.CalendarUnavailable):
        sync.run(NOW)
    assert links(database) == [(number, True)]
    setattr(google, moment, lambda *_: None)

    assert sync.run(NOW).erased == 1

    assert google.visible() == []
    assert "Zenobia" not in str(google.events)
    assert links(database) == []


def test_lost_access_does_not_look_like_erased_events(sync, google, database):
    """Bez dostępu Google odpowiada 404 na wszystko, także na istniejące wpisy."""
    number = book(database)
    sync.run(NOW)
    cancel(database, number)
    google.before = lambda *_: 404

    with pytest.raises(calendar_sync.CalendarUnavailable):
        sync.run(NOW)

    assert links(database) == [(number, True)]


def test_drive_removed_while_sending_is_erased(sync, google, database):
    number = book(database)

    def remove(method, _):
        if method == "POST":
            cancel(database, number)
            database.execute("DELETE FROM calendar_events")
            database.commit()

    google.after = remove
    sync.run(NOW)

    assert google.visible() == []
    assert "Zenobia" not in str(google.events)


def test_one_refused_event_does_not_stop_the_others(sync, google, database):
    refused, removed = book(database, hour=9), book(database, hour=10)
    sync.run(NOW)
    cancel(database, removed)
    database.execute("UPDATE calendar_events SET added_at = NULL WHERE drive_id = %s", [refused])
    database.commit()
    later = book(database, hour=11)
    [first, *_] = google.events
    google.before = lambda method, event_id: 403 if event_id == first else None

    assert sync.run(NOW) == Changes(added=1, erased=1, refused=1)

    assert links(database) == [(refused, False), (later, True)]


def test_week_after_the_drive_everything_disappears(sync, google, pool, database, tmp_path):
    now = datetime.now(TIMEZONE)
    book(database, now=now)
    sync.run(now)
    database.execute("UPDATE trial_drives SET starts_at = starts_at - interval '8 days'")
    database.commit()
    clean_up(pool, tmp_path)
    assert len(google.visible()) == 1
    database.execute("UPDATE trial_drives SET starts_at = starts_at - interval '1 day'")
    database.commit()

    clean_up(pool, tmp_path)
    sync.run(now)

    assert "Zenobia" not in str(google.events)
    assert google.visible() == []
    assert links(database) == []


class FakeSync:
    """Kolejne wyniki porównań."""

    def __init__(self, *results):
        self.results = list(results)

    def run(self, now):
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def pauses(monkeypatch, *results):
    """Przerwy po kolejnych porównaniach, bez czekania."""
    found = []

    async def sleep(seconds):
        found.append(seconds)
        if len(found) == len(results):
            raise asyncio.CancelledError

    monkeypatch.setattr(calendar_sync.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(calendar_sync.keep_syncing(FakeSync(*results)))
    return found


def test_pause_grows_during_an_outage_and_returns_to_normal(monkeypatch):
    outage = [calendar_sync.CalendarUnavailable("kod 503")] * 6

    assert pauses(monkeypatch, NOTHING, *outage, NOTHING, outage[0]) == [
        *(30, 60, 120, 240, 480, 600, 600, 30, 60)
    ]


def test_log_has_numbers_and_codes_but_no_client_data(monkeypatch, caplog):
    caplog.set_level(logging.INFO)

    pauses(
        monkeypatch,
        Changes(added=2, erased=1, refused=3),
        Changes(added=0, erased=0, refused=3),
        calendar_sync.CalendarUnavailable("kod 503"),
        RuntimeError("Zenobia 501234567"),
    )

    assert caplog.messages == [
        "Kalendarz: dodane 2, wyczyszczone 1",
        "Kalendarz: wpisy odrzucone przez Google: 3",
        "Kalendarz: kod 503",
        "Kalendarz: RuntimeError",
    ]


def serve(monkeypatch, url):
    monkeypatch.setattr(main, "load_database_url", lambda: url)
    monkeypatch.setattr(main, "clean_old_data", lambda: None)
    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/staff/conversations").status_code == 401


def test_server_in_tests_does_not_touch_the_calendar(database, empty_database_url, monkeypatch):
    database.commit()

    def fail(_):
        raise AssertionError("prawdziwy kalendarz")

    monkeypatch.setattr(main, "sync_calendar", fail)

    serve(monkeypatch, empty_database_url)


def test_wrong_settings_turn_off_only_the_calendar(
    database, empty_database_url, monkeypatch, caplog
):
    database.commit()

    def wrong():
        raise ConfigError("Uzupełnij w pliku .env: GOOGLE_APPLICATION_CREDENTIALS")

    monkeypatch.setattr(main, "calendar_enabled", lambda: True)
    monkeypatch.setattr(calendar_sync, "load_calendar_settings", wrong)

    serve(monkeypatch, empty_database_url)

    assert "Kalendarz wyłączony" in caplog.text
    assert "GOOGLE_APPLICATION_CREDENTIALS" in caplog.text


def test_server_adds_a_booked_drive(database, empty_database_url, google, monkeypatch, caplog):
    book(database, now=datetime.now(TIMEZONE))
    added = threading.Event()
    google.after = lambda method, _: added.set() if method == "POST" else None
    monkeypatch.setattr(main, "load_database_url", lambda: empty_database_url)
    monkeypatch.setattr(main, "clean_old_data", lambda: None)
    monkeypatch.setattr(main, "calendar_enabled", lambda: True)
    monkeypatch.setattr(calendar_sync, "load_calendar_settings", lambda: None)
    monkeypatch.setattr(
        calendar_sync, "open_calendar", lambda _: GoogleCalendar(google, CALENDAR_ID)
    )

    with TestClient(main.app):
        assert added.wait(10)

    assert len(google.visible()) == 1
    assert "Zenobia" not in caplog.text
