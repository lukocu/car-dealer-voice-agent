import logging
import re
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from livekit import api

from app import staff, staff_api
from app.calendar_rules import TIMEZONE
from app.calendar_sync import SyncHealth
from app.cars import create_pool
from app.contacts import ContactStore
from app.conversations import BookedDrive, ConversationStore, Message
from app.links import LinkStore
from app.main import app
from app.rating import Rating
from app.staff import StaffStore
from voice_agent.config import LiveKitSettings

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
PIN = "7391"
PHONE = "512345678"
OUR_PAGE = {"Origin": "http://localhost:5173"}
LOGIN = "/api/staff/login"
LOGOUT = "/api/staff/logout"
LIST = "/api/staff/conversations"
CONTACTS = "/api/staff/contacts"
CALENDAR = "/api/staff/calendar"
LINKS = "/api/staff/links"
TRIAL = "/api/staff/session"
LIVEKIT = LiveKitSettings("wss://test.livekit.cloud", "klucz-testowy", "sekret-testowy" * 4)


@pytest.fixture
def pool(database, empty_database_url, monkeypatch):
    database.commit()
    # Prawdziwy, wolny skrót sprawdza test_staff.py.
    monkeypatch.setattr(staff, "hash_pin", lambda pin, salt: salt * 3 + staff.hash_token(pin)[:16])
    monkeypatch.setattr(staff_api, "clock", lambda: NOW)
    monkeypatch.setattr(staff_api, "desk", staff_api.LoginDesk())
    with create_pool(empty_database_url) as pool:
        monkeypatch.setitem(app.dependency_overrides, staff_api.get_pool, lambda: pool)
        StaffStore(pool).set_pin(PIN)
        yield pool


@pytest.fixture
def client(pool):
    return TestClient(app)


def log_in(client, pin=PIN, headers=OUR_PAGE):
    return client.post(LOGIN, json={"pin": pin}, headers=headers)


def save_conversation(pool):
    start = NOW - timedelta(minutes=3)
    drive = BookedDrive("Kia Ceed", NOW + timedelta(days=1), "Anna", PHONE)
    messages = [Message("client", "Szukam Kii", start)]
    return ConversationStore(pool).save(start, NOW, messages, [drive])


def save_contact(pool, now=NOW):
    return ContactStore(pool).save(uuid4(), "Anna", PHONE, "kredyt na Mazdę 6", now).id


def staff_addresses():
    """Wszystkie adresy panelu, także te dodane w przyszłości."""
    return [
        (method, route.path.replace("{number}", "1"))
        for route in iter_route_contexts(app.routes)
        if (route.path or "").startswith("/api/staff")
        for method in route.methods or ()
    ]


def test_every_staff_address_except_login_needs_a_session(client, pool):
    save_conversation(pool)
    contact = save_contact(pool)
    addresses = staff_addresses()
    assert {("GET", LIST), ("GET", f"{LIST}/1"), ("GET", CALENDAR), ("POST", LOGOUT)} <= set(
        addresses
    )

    for method, path in addresses:
        if path == LOGIN:
            continue
        for cookie in ("", "zmyślony", "a" * 43):
            headers = OUR_PAGE | {"Cookie": f"staff_session={cookie}".encode()}
            response = client.request(method, path, headers=headers)
            assert (response.status_code, response.json()) == (401, {"detail": "Zaloguj się"}), path
        assert client.request(method, path, headers=OUR_PAGE).status_code == 401, path
    handled = {"handled": True}
    address = f"{CONTACTS}/{contact}/handled"
    assert client.put(address, json=handled, headers=OUR_PAGE).status_code == 401
    assert ContactStore(pool).get(contact, NOW).handled_at is None
    assert client.post(LINKS, json={"label": "Zofia"}, headers=OUR_PAGE).status_code == 401
    assert LinkStore(pool).list(NOW) == []


def test_session_ends_after_logout_time_and_pin_change(client, pool, monkeypatch):
    log_in(client)
    cookie = {"Cookie": f"staff_session={client.cookies['staff_session']}"}
    assert client.get(LIST).status_code == 200
    # Wylogowanie kończy sesję w bazie, więc skopiowane ciasteczko też nie działa.
    assert client.post(LOGOUT, headers=OUR_PAGE).status_code == 204
    assert "staff_session" not in client.cookies
    assert client.get(LIST, headers=cookie).status_code == 401

    log_in(client)
    monkeypatch.setattr(staff_api, "clock", lambda: NOW + timedelta(hours=11, minutes=59))
    assert client.get(LIST).status_code == 200
    monkeypatch.setattr(staff_api, "clock", lambda: NOW + timedelta(hours=12))
    assert client.get(LIST).status_code == 401

    monkeypatch.setattr(staff_api, "clock", lambda: NOW)
    assert client.get(LIST).status_code == 200
    StaffStore(pool).set_pin("2864")
    assert client.get(LIST).status_code == 401


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://obca.example"}])
def test_foreign_page_cannot_log_in_or_out(client, headers):
    assert log_in(client, headers=headers).status_code == 403
    log_in(client)

    assert client.post(LOGOUT, headers=headers).status_code == 403
    assert client.get(LIST).status_code == 200


def test_sixth_attempt_is_refused_even_with_the_right_pin(client, monkeypatch):
    for _ in range(5):
        assert log_in(client, "0000").status_code == 401

    assert log_in(client).status_code == 429
    # Inne urządzenie loguje się normalnie.
    assert log_in(TestClient(app, client=("10.0.0.2", 1))).status_code == 204
    monkeypatch.setattr(staff_api, "clock", lambda: NOW + timedelta(minutes=15))
    assert log_in(client).status_code == 204


def test_successful_login_resets_mistakes(client):
    for _ in range(2):
        for _ in range(4):
            assert log_in(client, "0000").status_code == 401
        assert log_in(client).status_code == 204


@pytest.mark.parametrize(("scheme", "secure"), [("http", False), ("https", True)])
def test_cookie_is_hidden_from_scripts_and_other_pages(pool, scheme, secure):
    response = log_in(TestClient(app, base_url=f"{scheme}://testserver"))

    cookie = response.headers["set-cookie"].lower()
    for part in ("httponly", "samesite=strict", "path=/api/staff", "max-age=43200"):
        assert part in cookie
    assert ("secure" in cookie) is secure


def test_list_has_no_contact_data_and_opened_conversation_has(client, pool):
    number = save_conversation(pool)
    log_in(client)

    rows = client.get(LIST)
    opened = client.get(f"{LIST}/{number}")

    assert [row["id"] for row in rows.json()] == [number]
    assert rows.json()[0]["drives"][0]["car_name"] == "Kia Ceed"
    assert "Anna" not in rows.text
    assert PHONE not in rows.text
    assert opened.json()["drives"][0]["phone"] == PHONE
    assert opened.json()["messages"][0]["text"] == "Szukam Kii"


def test_list_has_only_the_label_and_opened_conversation_has_the_reasons(client, pool):
    store = ConversationStore(pool)
    messages = [Message("client", "Szukam kombi do 40 tysięcy", NOW)]
    number = store.save(NOW, NOW, messages)
    log_in(client)
    assert client.get(LIST).json()[0]["rating"] is None
    assert client.get(f"{LIST}/{number}").json()["rating"] is None

    rating = Rating("warm", "Klient szuka kombi.", "price", "Auto było za drogie.")
    store.claim_unrated(NOW)
    store.save_rating(number, rating, NOW)

    assert client.get(LIST).json()[0]["rating"] == {"level": "warm", "reason": "price"}
    assert client.get(f"{LIST}/{number}").json()["rating"] == {
        "level": "warm",
        "basis": "Klient szuka kombi.",
        "reason": "price",
        "reason_detail": "Auto było za drogie.",
        "by_ai": True,
    }


def test_booked_drive_is_hot_without_ai(client, pool):
    number = save_conversation(pool)
    log_in(client)

    assert client.get(LIST).json()[0]["rating"] == {"level": "hot", "reason": None}
    assert client.get(f"{LIST}/{number}").json()["rating"] == {
        "level": "hot",
        "basis": "Klient umówił jazdę próbną: Kia Ceed.",
        "reason": None,
        "reason_detail": None,
        "by_ai": False,
    }


def test_contact_list_has_no_number_and_opened_request_has(client, pool):
    number = save_contact(pool)
    log_in(client)

    rows = client.get(CONTACTS)

    assert [(row["id"], row["client_name"]) for row in rows.json()] == [(number, "Anna")]
    assert rows.json()[0]["conversation_id"] is None
    assert PHONE not in rows.text
    assert client.get(f"{CONTACTS}/{number}").json()["phone"] == PHONE


def test_conversation_keeps_its_request_after_it_is_handled(client, pool):
    contact = save_contact(pool)
    other = save_conversation(pool)
    number = ConversationStore(pool).save(
        NOW, NOW, [Message("client", "Chcę kredyt", NOW)], contact_ids=[contact]
    )
    log_in(client)
    client.put(f"{CONTACTS}/{contact}/handled", json={"handled": True}, headers=OUR_PAGE)

    (request,) = client.get(f"{LIST}/{number}").json()["contacts"]
    rows = client.get(LIST)

    assert (request["client_name"], request["phone"]) == ("Anna", PHONE)
    assert request["matter"] == "kredyt na Mazdę 6"
    assert request["handled_at"] is not None
    assert {row["id"]: row["has_contact"] for row in rows.json()} == {number: True, other: False}
    assert "Anna" not in rows.text
    assert PHONE not in rows.text


def test_handled_request_leaves_the_list_and_can_come_back(client, pool):
    number = save_contact(pool)
    log_in(client)

    for handled, waiting in ((True, []), (True, []), (False, [number])):
        answer = client.put(
            f"{CONTACTS}/{number}/handled", json={"handled": handled}, headers=OUR_PAGE
        )
        assert (answer.status_code, answer.headers["cache-control"]) == (204, "no-store")
        assert [row["id"] for row in client.get(CONTACTS).json()] == waiting


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://obca.example"}])
def test_foreign_page_cannot_change_a_request(client, pool, headers):
    number = save_contact(pool)
    log_in(client)

    answer = client.put(f"{CONTACTS}/{number}/handled", json={"handled": True}, headers=headers)

    assert answer.status_code == 403
    assert len(client.get(CONTACTS).json()) == 1


@pytest.mark.parametrize("body", [{}, {"handled": None}, {"handled": "tak"}, {"handled": 1}])
def test_unclear_change_is_refused(client, pool, body):
    number = save_contact(pool)
    log_in(client)

    answer = client.put(f"{CONTACTS}/{number}/handled", json=body, headers=OUR_PAGE)

    assert (answer.status_code, answer.json()) == (422, {"detail": "Niepoprawne dane"})
    assert len(client.get(CONTACTS).json()) == 1


def test_missing_and_expired_request_is_not_found(client, pool):
    expired = save_contact(pool, NOW - timedelta(days=7, seconds=1))
    log_in(client)

    assert client.get(CONTACTS).json() == []
    for number in (expired, 999, 0, -1, 2**63, "9" * 60):
        address = f"{CONTACTS}/{number}"
        change = client.put(f"{address}/handled", json={"handled": True}, headers=OUR_PAGE)
        assert client.get(address).status_code == change.status_code == 404


@pytest.mark.parametrize("number", ["999", "0", "-1", str(2**31), str(2**63), "9" * 60])
def test_unknown_conversation_is_not_found(client, number):
    log_in(client)

    assert client.get(f"{LIST}/{number}").status_code == 404


def create_link(client, label="Zofia", headers=OUR_PAGE):
    return client.post(LINKS, json={"label": label}, headers=headers)


def test_only_the_answer_to_creating_has_the_code(client, pool):
    log_in(client)

    created = create_link(client, "  Zofia ")
    rows = client.get(LINKS)

    link = created.json()
    code = link.pop("code")
    assert (created.status_code, created.headers["cache-control"]) == (201, "no-store")
    assert LinkStore(pool).check(code, NOW).state == "active"
    assert (link["label"], link["state"], link["remaining"]) == ("Zofia", "active", 5)
    (row,) = rows.json()
    assert (row.keys(), row["id"]) == (link.keys(), link["id"])
    assert datetime.fromisoformat(row["expires_at"]) == NOW + timedelta(days=14)
    assert code not in rows.text


def test_link_can_be_disabled_twice(client):
    log_in(client)
    number = create_link(client).json()["id"]

    for _ in range(2):
        answer = client.put(f"{LINKS}/{number}/disabled", headers=OUR_PAGE)
        assert (answer.status_code, answer.headers["cache-control"]) == (204, "no-store")
        assert client.get(LINKS).json()[0]["state"] == "disabled"
    for unknown in (number + 1, 0, -1, 2**63, "9" * 60):
        answer = client.put(f"{LINKS}/{unknown}/disabled", headers=OUR_PAGE)
        assert answer.status_code == 404


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://obca.example"}])
def test_foreign_page_cannot_create_or_disable_a_link(client, headers):
    log_in(client)
    number = create_link(client).json()["id"]

    assert create_link(client, headers=headers).status_code == 403
    assert client.put(f"{LINKS}/{number}/disabled", headers=headers).status_code == 403
    assert [link["state"] for link in client.get(LINKS).json()] == ["active"]


@pytest.mark.parametrize("label", ["", "  ", "Zofia" * 13, None, 5, ["Zofia"]])
def test_wrong_label_is_refused_without_repeating_it(client, label):
    log_in(client)

    answer = create_link(client, label)

    assert (answer.status_code, answer.json()) == (422, {"detail": "Niepoprawne dane"})
    assert client.get(LINKS).json() == []


def book_drive(database, days, minutes_ago, **link):
    """Jazda zapisana przed podaną liczbą minut, z wpisem w podanym stanie."""
    (number,) = database.execute(
        "INSERT INTO trial_drives (car_id, car_name, starts_at, place, client_name, phone,"
        " created_at) VALUES (1, 'Kia Ceed', %s, 1, 'Anna', %s, %s) RETURNING id",
        [NOW + timedelta(days=days), PHONE, NOW - timedelta(minutes=minutes_ago)],
    ).fetchone()
    if link:
        fields = {"drive_id": number, "event_id": f"abc{number:05}"} | link
        database.execute(
            f"INSERT INTO calendar_events ({', '.join(fields)})"
            f" VALUES ({', '.join(['%s'] * len(fields))})",
            [*fields.values()],
        )
    database.commit()


def refused_at(at, reason):
    return {"added_at": NOW, "refused_at": at, "refused_reason": reason}


def test_calendar_that_is_off_has_no_problems(client, database, monkeypatch):
    monkeypatch.setattr(app.state, "calendar", None, raising=False)
    book_drive(database, days=1, minutes_ago=60)
    log_in(client)

    assert client.get(CALENDAR).json() == {
        "enabled": False,
        "waiting": 0,
        "out_of_date": False,
        "changes_refused": False,
        "refused_moves": [],
    }


def test_calendar_problems_have_no_client_data(client, database, monkeypatch):
    monkeypatch.setattr(app.state, "calendar", SyncHealth(NOW), raising=False)
    # Czekają za długo: bez powiązania i z niepotwierdzonym wpisem.
    book_drive(database, days=1, minutes_ago=6)
    book_drive(database, days=2, minutes_ago=6, added_at=None)
    # Te nie są problemem: świeża, dodana i miniona.
    book_drive(database, days=3, minutes_ago=4)
    book_drive(database, days=4, minutes_ago=6, added_at=NOW)
    book_drive(database, days=-1, minutes_ago=6)
    day = timedelta(hours=24)
    book_drive(database, 5, 60, **refused_at(NOW - day + timedelta(seconds=1), "closed"))
    book_drive(database, 6, 60, **refused_at(NOW, "car_busy"))
    book_drive(database, 7, 60, **refused_at(NOW - day, "past"))
    # Ta jazda już się zaczęła.
    book_drive(database, 0, 60, **refused_at(NOW, "closed"))
    log_in(client)

    answer = client.get(CALENDAR)

    status = answer.json()
    assert (status["enabled"], status["waiting"], status["out_of_date"]) == (True, 2, False)
    assert [
        (move["car_name"], datetime.fromisoformat(move["starts_at"]), move["reason"])
        for move in status["refused_moves"]
    ] == [
        ("Kia Ceed", NOW + timedelta(days=6), "car_busy"),
        ("Kia Ceed", NOW + timedelta(days=5), "closed"),
    ]
    assert "Anna" not in answer.text
    assert PHONE not in answer.text


@pytest.mark.parametrize(("minutes", "out_of_date"), [(5, False), (6, True)])
def test_calendar_without_answer_for_over_five_minutes_is_out_of_date(
    client, monkeypatch, minutes, out_of_date
):
    health = SyncHealth(NOW - timedelta(minutes=minutes))
    monkeypatch.setattr(app.state, "calendar", health, raising=False)
    log_in(client)

    assert client.get(CALENDAR).json()["out_of_date"] is out_of_date


@pytest.mark.parametrize(("minutes", "shown"), [(None, False), (5, False), (6, True)])
def test_changes_refused_for_over_five_minutes_are_shown(client, monkeypatch, minutes, shown):
    since = None if minutes is None else NOW - timedelta(minutes=minutes)
    monkeypatch.setattr(app.state, "calendar", SyncHealth(NOW, since), raising=False)
    log_in(client)

    status = client.get(CALENDAR).json()

    assert (status["changes_refused"], status["out_of_date"]) == (shown, False)


def test_no_answer_is_kept_by_the_browser(client):
    answers = [client.get(LIST), log_in(client, "0000"), log_in(client)]
    answers += [client.get(LIST), client.get(f"{LIST}/999"), client.get(f"{LIST}/abc")]
    answers += [client.post(LOGIN), client.post(LOGOUT, headers=OUR_PAGE)]

    assert [answer.status_code for answer in answers] == [401, 401, 204, 200, 404, 422, 403, 204]
    assert {answer.headers["cache-control"] for answer in answers} == {"no-store"}


def test_answers_and_logs_do_not_repeat_the_pin(client, caplog):
    caplog.set_level(logging.DEBUG)
    bodies = [{"pin": PIN}, {"pin": [PIN]}, {"kod": PIN}, PIN]
    bodies.append({"pin": PIN * 5000})

    answers = [client.post(LOGIN, json=body, headers=OUR_PAGE) for body in bodies]

    assert [answer.status_code for answer in answers] == [204, 422, 422, 422, 413]
    token = client.cookies["staff_session"]
    assert not any(PIN in answer.text for answer in answers)
    assert not any(token in answer.text for answer in answers)
    # Same cztery cyfry mogą trafić się w logu przypadkiem, na przykład w adresie pamięci.
    assert not re.search(rf"(?<!\w)({PIN})+(?!\w)", caplog.text)
    assert token not in caplog.text


def test_panel_without_a_pin_is_closed(client, database):
    database.execute("DELETE FROM staff_account")
    database.commit()

    response = log_in(client)

    assert (response.status_code, response.json()["detail"]) == (503, "Panel nie ma jeszcze PIN-u")


@pytest.mark.parametrize(
    ("table", "address"),
    [
        ("staff_sessions", LIST),
        ("conversations", LIST),
        ("contact_requests", CONTACTS),
        ("calendar_events", CALENDAR),
        ("access_links", LINKS),
    ],
)
def test_failed_database_gives_a_short_answer(client, database, monkeypatch, table, address):
    monkeypatch.setattr(app.state, "calendar", SyncHealth(NOW), raising=False)
    log_in(client)
    database.execute(f"DROP TABLE {table} CASCADE")
    database.commit()

    response = client.get(address)

    assert (response.status_code, response.json()["detail"]) == (503, "Baza chwilowo nie działa")
    assert response.headers["cache-control"] == "no-store"


def test_without_database_settings_only_the_panel_stops(monkeypatch):
    monkeypatch.setattr(app.state, "pool", None, raising=False)
    client = TestClient(app)

    assert log_in(client).status_code == 503
    assert client.get("/health").status_code == 200


def test_trial_needs_our_page_and_uses_no_link(client, pool, monkeypatch):
    monkeypatch.setattr(staff_api, "load_livekit_settings", lambda: LIVEKIT)
    links = LinkStore(pool)
    link = links.create("Zofia", NOW)
    assert client.post(TRIAL, headers=OUR_PAGE).status_code == 401
    assert client.get(TRIAL).status_code == 401
    log_in(client)
    assert client.get(TRIAL).status_code == 204
    assert client.post(TRIAL).status_code == 403

    response = client.post(TRIAL, headers=OUR_PAGE)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"server_url", "participant_token"}
    token = response.json()["participant_token"]
    room = api.TokenVerifier(LIVEKIT.api_key, LIVEKIT.api_secret).verify(token).video.room
    assert links.claim(room, NOW) is True
    assert links.claim(room, NOW) is False
    (listed,) = links.list(NOW)
    assert (listed.id, listed.remaining) == (link.id, 5)


def test_failed_trial_gives_no_token(client, database, monkeypatch):
    monkeypatch.setattr(staff_api, "load_livekit_settings", lambda: LIVEKIT)
    log_in(client)
    database.execute("DROP TABLE conversation_entries")
    database.commit()

    response = client.post(TRIAL, headers=OUR_PAGE)

    assert (response.status_code, response.json()) == (503, {"detail": "Baza chwilowo nie działa"})
