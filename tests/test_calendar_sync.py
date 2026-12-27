import asyncio
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from urllib.parse import unquote

import pytest
import requests
from fastapi.testclient import TestClient

from app import calendar_sync, main
from app.calendar_rules import TIMEZONE, slot_start
from app.calendar_sync import CalendarSync, Changes, SyncHealth
from app.cars import create_pool
from app.cleanup import clean_up
from app.google_calendar import GoogleCalendar
from voice_agent.config import ConfigError

CALENDAR_ID = "jazdy@test"
NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
NOTHING = Changes()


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
        if method == "POST":
            event_id = json["id"]
        self.asked.append((method, event_id))
        if code := self.before(method, event_id):
            return reply(code)
        with self._lock:
            answer = self._answer(method, event_id, json, (headers or {}).get("If-Match"))
        if code := self.after(method, event_id):
            return reply(code)
        return answer

    def _answer(self, method, event_id, fields, version):
        if method == "GET" and event_id is None:
            return reply(200, {"items": list(self.events.values())})
        if method == "POST":
            if event_id in self.events:
                return reply(409)
            self.events[event_id] = {"etag": "1", "status": "confirmed"} | fields
            return reply(200)
        event = self.events.get(event_id)
        if event is None:
            return reply(404)
        if method == "GET":
            return reply(200, event)
        if method == "PATCH":
            if version not in (None, event["etag"]):
                return reply(412)
            self.change(event_id, **fields)
            return reply(200)
        if event["status"] == "cancelled":
            return reply(410)
        # Kosz zachowuje treść wpisu.
        self.change(event_id, status="cancelled")
        return reply(204)

    def change(self, event_id, **fields):
        """Także to, co robi pracownik w swoim kalendarzu."""
        event = self.events[event_id]
        event.update(fields, etag=str(int(event["etag"]) + 1))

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


def book(database, days=1, hour=10, car_id=1, name="Zenobia", now=NOW, phone="501234567", place=1):
    starts_at = slot_start(now.date() + timedelta(days=days), hour)
    (number,) = database.execute(
        "INSERT INTO trial_drives (car_id, car_name, starts_at, place, client_name, phone)"
        " VALUES (%s, 'Kia Ceed', %s, %s, %s, %s) RETURNING id",
        [car_id, starts_at, place, name, phone],
    ).fetchone()
    database.commit()
    return number


def drag(google, event_id, starts_at):
    """Pracownik przeciąga wpis. Google oddaje czas w UTC."""
    start = {"dateTime": starts_at.astimezone(UTC).isoformat()}
    google.change(event_id, start=start)


def shown_at(google, event_id):
    return datetime.fromisoformat(google.events[event_id]["start"]["dateTime"])


def event_of(database, number):
    (event_id,) = database.execute(
        "SELECT event_id FROM calendar_events WHERE drive_id = %s", [number]
    ).fetchone()
    database.commit()
    return event_id


def drives(database):
    found = database.execute("SELECT id, starts_at FROM trial_drives ORDER BY id").fetchall()
    database.commit()
    return dict(found)


def refusal(database, number):
    found = database.execute(
        "SELECT refused_reason, refused_starts_at, refused_at FROM calendar_events"
        " WHERE drive_id = %s",
        [number],
    ).fetchone()
    database.commit()
    return found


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

    assert sync.run(NOW) == Changes(added=1)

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

    assert sync.run(NOW) == Changes(erased=1)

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


TOMORROW = date(2026, 9, 8)
FROM = slot_start(TOMORROW, 10)
MINUTE = timedelta(minutes=1)


@pytest.fixture
def booked(sync, google, database):
    """Jazda jutro o 10 z gotowym wpisem."""
    number = book(database)
    sync.run(NOW)
    google.asked.clear()
    return number, event_of(database, number)


@pytest.mark.parametrize(
    "starts_at",
    [slot_start(TOMORROW, 12), slot_start(NOW.date(), 15), slot_start(date(2026, 11, 3), 9)],
    ids=["jutro", "dzisiaj", "za dwa miesiące"],
)
def test_moved_event_moves_the_drive(sync, google, database, booked, starts_at):
    number, event_id = booked
    drag(google, event_id, starts_at)

    assert sync.run(NOW) == Changes(moved=1)

    assert drives(database) == {number: starts_at}
    assert shown_at(google, event_id) == starts_at
    assert sync.run(NOW) == NOTHING


@pytest.mark.parametrize(
    ("starts_at", "reason"),
    [
        (slot_start(date(2026, 9, 6), 10), "past"),
        (NOW, "past"),
        (slot_start(TOMORROW, 12) + timedelta(minutes=30), "not_full_hour"),
        (slot_start(TOMORROW, 17), "closed"),
        (slot_start(date(2026, 9, 13), 10), "closed"),
        (slot_start(date(2026, 11, 11), 10), "closed"),
    ],
)
def test_impossible_move_returns_to_the_previous_hour(
    sync, google, database, booked, starts_at, reason
):
    number, event_id = booked
    drag(google, event_id, starts_at)

    assert sync.run(NOW) == Changes(reverted=1)

    assert drives(database) == {number: FROM}
    assert shown_at(google, event_id) == FROM
    assert refusal(database, number) == (reason, starts_at, NOW)
    assert sync.run(NOW) == NOTHING


@pytest.mark.parametrize(
    ("others", "reason"),
    [
        ([{"phone": "600000001"}], "car_busy"),
        ([{"car_id": 2}], "client_busy"),
        ([{"car_id": 2, "phone": "600000001"}, {"car_id": 3, "phone": "600000002"}], "full"),
    ],
)
def test_move_to_a_busy_hour_returns(sync, google, database, booked, others, reason):
    number, event_id = booked
    for place, other in enumerate(others, 1):
        book(database, hour=12, place=place, **other)
    drag(google, event_id, slot_start(TOMORROW, 12))

    assert sync.run(NOW).reverted == 1

    assert drives(database)[number] == FROM
    assert shown_at(google, event_id) == FROM
    assert refusal(database, number)[0] == reason


def test_all_day_event_returns_to_its_hour(sync, google, database, booked):
    number, event_id = booked
    google.change(event_id, start={"date": "2026-09-08"})

    assert sync.run(NOW) == Changes(reverted=1)

    assert drives(database) == {number: FROM}
    assert shown_at(google, event_id) == FROM
    assert refusal(database, number) == ("all_day", None, NOW)


def test_later_successful_move_removes_the_refusal(sync, google, database, booked):
    number, event_id = booked
    drag(google, event_id, slot_start(TOMORROW, 20))
    sync.run(NOW)
    drag(google, event_id, slot_start(TOMORROW, 13))

    sync.run(NOW)

    assert refusal(database, number) == (None, None, None)


def test_drives_moved_together_do_not_block_each_other(sync, google, database, booked):
    """Pierwsza jazda idzie na miejsce, które druga właśnie zwalnia."""
    first, event_id = booked
    second = book(database, hour=11, phone="600000001")
    sync.run(NOW)
    drag(google, event_id, slot_start(TOMORROW, 11))
    drag(google, event_of(database, second), slot_start(TOMORROW, 12))

    assert sync.run(NOW) == Changes(moved=2)

    assert drives(database) == {
        first: slot_start(TOMORROW, 11),
        second: slot_start(TOMORROW, 12),
    }


def test_newer_change_by_staff_is_not_overwritten(sync, google, database, booked):
    number, event_id = booked
    drag(google, event_id, slot_start(TOMORROW, 20))

    def move_again(method, _):
        if method == "PATCH":
            google.before = lambda *_: None
            drag(google, event_id, slot_start(TOMORROW, 14))

    google.before = move_again
    sync.run(NOW)
    assert shown_at(google, event_id) == slot_start(TOMORROW, 14)

    assert sync.run(NOW).moved == 1

    assert drives(database) == {number: slot_start(TOMORROW, 14)}


def test_old_list_does_not_undo_a_newer_move(sync, google, database, booked):
    """Drugi serwer mógł odebrać przeniesienie, gdy ten czekał na listę."""
    number, event_id = booked

    def other_server(method, asked):
        if (method, asked) == ("GET", None):
            google.after = lambda *_: None
            drag(google, event_id, slot_start(TOMORROW, 12))
            sync._drives.move(number, slot_start(TOMORROW, 12), NOW)

    google.after = other_server

    sync.run(NOW)

    assert drives(database) == {number: slot_start(TOMORROW, 12)}


def test_refused_move_returns_to_the_hour_accepted_by_the_other_server(
    sync, google, database, booked, monkeypatch
):
    number, event_id = booked
    old_links = sync._links()
    accepted = slot_start(TOMORROW, 12)
    sync._drives.move(number, accepted, NOW)
    drag(google, event_id, slot_start(TOMORROW, 20))
    with monkeypatch.context() as patch:
        patch.setattr(sync, "_links", lambda: old_links)
        assert sync.run(NOW).reverted == 1

    assert shown_at(google, event_id) == accepted
    assert sync.run(NOW) == NOTHING
    assert drives(database) == {number: accepted}


def test_deleted_event_cancels_the_drive_after_a_minute(sync, google, database, booked):
    number, event_id = booked
    google.change(event_id, status="cancelled")

    assert sync.run(NOW) == NOTHING
    assert sync.run(NOW + MINUTE - timedelta(seconds=1)) == NOTHING
    assert drives(database) == {number: FROM}

    assert sync.run(NOW + MINUTE) == Changes(cancelled=1, erased=1)

    assert drives(database) == {}
    assert links(database) == []
    assert "Zenobia" not in str(google.events)


def test_undone_deletion_changes_nothing(sync, google, database, booked):
    number, event_id = booked
    google.change(event_id, status="cancelled")
    sync.run(NOW)
    google.change(event_id, status="confirmed")

    assert sync.run(NOW + 2 * MINUTE) == NOTHING
    assert drives(database) == {number: FROM}

    # Kolejne usunięcie znów ma całą minutę na cofnięcie.
    google.change(event_id, status="cancelled")
    assert sync.run(NOW + 3 * MINUTE) == NOTHING
    assert drives(database) == {number: FROM}


def test_deleting_a_past_event_does_not_cancel_the_drive(sync, google, database, booked):
    number, event_id = booked
    google.change(event_id, status="cancelled")

    for minutes in (0, 5):
        sync.run(FROM + timedelta(minutes=minutes))

    assert drives(database) == {number: FROM}
    # Usunięty wpis starej jazdy nie wywołuje co chwilę dodatkowych pytań.
    assert google.asked == [("GET", None)] * 2


def test_event_missing_in_google_is_added_again(sync, google, database, booked):
    number, _ = booked
    google.events.clear()

    for minutes in (0, 5):
        sync.run(NOW + timedelta(minutes=minutes))

    assert drives(database) == {number: FROM}
    [event] = google.visible()
    assert event["id"] == event_of(database, number)
    assert shown_at(google, event["id"]) == FROM


@pytest.mark.parametrize("code", [401, 403, 404, 429, 500])
def test_outage_does_not_cancel_any_drive(sync, google, database, booked, code):
    number, _ = booked
    google.before = lambda *_: code

    for minutes in (0, 5):
        with pytest.raises(calendar_sync.CalendarUnavailable):
            sync.run(NOW + timedelta(minutes=minutes))

    assert drives(database) == {number: FROM}
    assert links(database) == [(number, True)]


def test_changed_text_and_length_stay(sync, google, database, booked):
    _, event_id = booked
    google.change(event_id, summary="Ważny klient", end={"dateTime": "2026-09-08T10:30:00Z"})

    assert sync.run(NOW) == NOTHING

    assert google.events[event_id]["summary"] == "Ważny klient"


def test_event_added_by_hand_is_left_alone(sync, google, database, booked):
    number, _ = booked
    google.events["reczny"] = {"id": "reczny", "etag": "1", "status": "confirmed", "start": {}}

    assert sync.run(NOW) == NOTHING

    assert drives(database) == {number: FROM}
    assert len(google.visible()) == 2


def test_hour_stays_the_same_after_clock_change(sync, google, database, booked):
    number, event_id = booked
    # 25 października czas zmienia się na zimowy, więc 11:00 to 10:00 UTC, a nie 9:00.
    winter = slot_start(date(2026, 10, 26), 11)
    drag(google, event_id, winter)
    sync.run(NOW)
    drag(google, event_id, slot_start(date(2026, 10, 26), 20))

    sync.run(NOW)

    assert drives(database) == {number: winter}
    assert google.events[event_id]["start"]["dateTime"] == "2026-10-26T11:00:00+01:00"


class FakeSync:
    """Kolejne wyniki porównań."""

    def __init__(self, *results):
        self.results = list(results)

    def run(self, now):
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def pauses(monkeypatch, *results, health=None):
    """Przerwy po kolejnych porównaniach, bez czekania."""
    health = health or SyncHealth(NOW)
    found = []

    async def sleep(seconds):
        found.append(seconds)
        if len(found) == len(results):
            raise asyncio.CancelledError

    monkeypatch.setattr(calendar_sync.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(calendar_sync.keep_syncing(FakeSync(*results), health))
    return found


def test_pause_grows_during_an_outage_and_returns_to_normal(monkeypatch):
    outage = [calendar_sync.CalendarUnavailable("kod 503")] * 6

    assert pauses(monkeypatch, NOTHING, *outage, NOTHING, outage[0]) == [
        *(30, 60, 120, 240, 480, 600, 600, 30, 60)
    ]


def test_only_a_finished_comparison_counts_as_fresh(monkeypatch):
    health = SyncHealth(NOW)

    pauses(monkeypatch, calendar_sync.CalendarUnavailable("kod 503"), RuntimeError(), health=health)
    assert health.checked_at == NOW

    pauses(monkeypatch, NOTHING, health=health)
    assert datetime.now(TIMEZONE) - health.checked_at < timedelta(minutes=1)


def test_health_remembers_since_when_changes_are_refused(monkeypatch):
    health = SyncHealth(NOW, refused_since=NOW)

    # Przerwa w działaniu Google nie znaczy, że zmiany znów przechodzą.
    outage = calendar_sync.CalendarUnavailable("kod 503")
    pauses(monkeypatch, Changes(refused=1), outage, Changes(refused=2), health=health)
    assert health.refused_since == NOW

    pauses(monkeypatch, NOTHING, health=health)
    assert health.refused_since is None

    pauses(monkeypatch, Changes(refused=1), health=health)
    assert health.refused_since == health.checked_at


def test_log_has_numbers_and_codes_but_no_client_data(monkeypatch, caplog):
    caplog.set_level(logging.INFO)

    pauses(
        monkeypatch,
        Changes(added=2, erased=1, refused=3),
        Changes(refused=3),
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

    def fail(*_):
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
