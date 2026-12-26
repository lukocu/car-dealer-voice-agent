import logging
from datetime import datetime, timedelta

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from app import staff, staff_api
from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.conversations import BookedDrive, ConversationStore, Message
from app.main import app
from app.staff import StaffStore

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
PASSWORD = "zmyślone hasło testowe"
PHONE = "512345678"
OUR_PAGE = {"Origin": "http://localhost:5173"}
LOGIN = "/api/staff/login"
LOGOUT = "/api/staff/logout"
LIST = "/api/staff/conversations"


@pytest.fixture
def pool(database, empty_database_url, monkeypatch):
    database.commit()
    # Prawdziwy, wolny skrót sprawdza test_staff.py.
    monkeypatch.setattr(
        staff, "hash_password", lambda password, salt: salt * 3 + staff.hash_token(password)[:16]
    )
    monkeypatch.setattr(staff_api, "clock", lambda: NOW)
    monkeypatch.setattr(staff_api, "desk", staff_api.LoginDesk())
    with create_pool(empty_database_url) as pool:
        monkeypatch.setitem(app.dependency_overrides, staff_api.get_pool, lambda: pool)
        StaffStore(pool).set_password(PASSWORD)
        yield pool


@pytest.fixture
def client(pool):
    return TestClient(app)


def log_in(client, password=PASSWORD, headers=OUR_PAGE):
    return client.post(LOGIN, json={"password": password}, headers=headers)


def save_conversation(pool):
    start = NOW - timedelta(minutes=3)
    drive = BookedDrive("Kia Ceed", NOW + timedelta(days=1), "Anna", PHONE)
    messages = [Message("client", "Szukam Kii", start)]
    return ConversationStore(pool).save(start, NOW, messages, [drive])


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
    addresses = staff_addresses()
    assert {("GET", LIST), ("GET", f"{LIST}/1"), ("POST", LOGOUT)} <= set(addresses)

    for method, path in addresses:
        if path == LOGIN:
            continue
        for cookie in ("", "zmyślony", "a" * 43):
            headers = OUR_PAGE | {"Cookie": f"staff_session={cookie}".encode()}
            response = client.request(method, path, headers=headers)
            assert (response.status_code, response.json()) == (401, {"detail": "Zaloguj się"}), path
        assert client.request(method, path, headers=OUR_PAGE).status_code == 401, path


def test_session_ends_after_logout_time_and_password_change(client, pool, monkeypatch):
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
    StaffStore(pool).set_password("drugie zmyślone hasło")
    assert client.get(LIST).status_code == 401


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://obca.example"}])
def test_foreign_page_cannot_log_in_or_out(client, headers):
    assert log_in(client, headers=headers).status_code == 403
    log_in(client)

    assert client.post(LOGOUT, headers=headers).status_code == 403
    assert client.get(LIST).status_code == 200


def test_sixth_attempt_is_refused_even_with_the_right_password(client, monkeypatch):
    for _ in range(5):
        assert log_in(client, "złe hasło").status_code == 401

    assert log_in(client).status_code == 429
    # Inne urządzenie loguje się normalnie.
    assert log_in(TestClient(app, client=("10.0.0.2", 1))).status_code == 204
    monkeypatch.setattr(staff_api, "clock", lambda: NOW + timedelta(minutes=15))
    assert log_in(client).status_code == 204


def test_successful_login_resets_mistakes(client):
    for _ in range(2):
        for _ in range(4):
            assert log_in(client, "złe hasło").status_code == 401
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


@pytest.mark.parametrize("number", ["999", "0", "-1", str(2**31), str(2**63), "9" * 60])
def test_unknown_conversation_is_not_found(client, number):
    log_in(client)

    assert client.get(f"{LIST}/{number}").status_code == 404


def test_no_answer_is_kept_by_the_browser(client):
    answers = [client.get(LIST), log_in(client, "złe hasło"), log_in(client)]
    answers += [client.get(LIST), client.get(f"{LIST}/999"), client.get(f"{LIST}/abc")]
    answers += [client.post(LOGIN), client.post(LOGOUT, headers=OUR_PAGE)]

    assert [answer.status_code for answer in answers] == [401, 401, 204, 200, 404, 422, 403, 204]
    assert {answer.headers["cache-control"] for answer in answers} == {"no-store"}


def test_answers_and_logs_do_not_repeat_the_password(client, caplog):
    caplog.set_level(logging.DEBUG)
    bodies = [{"password": PASSWORD}, {"password": [PASSWORD]}, {"haslo": PASSWORD}, PASSWORD]
    bodies.append({"password": PASSWORD * 1000})

    answers = [client.post(LOGIN, json=body, headers=OUR_PAGE) for body in bodies]

    assert [answer.status_code for answer in answers] == [204, 422, 422, 422, 413]
    token = client.cookies["staff_session"]
    assert not any(PASSWORD in answer.text for answer in answers)
    assert not any(token in answer.text for answer in answers)
    assert PASSWORD not in caplog.text
    assert token not in caplog.text


def test_panel_without_a_password_is_closed(client, database):
    database.execute("DELETE FROM staff_account")
    database.commit()

    response = log_in(client)

    assert (response.status_code, response.json()["detail"]) == (503, "Panel nie ma jeszcze hasła")


@pytest.mark.parametrize("table", ["staff_sessions", "conversations"])
def test_failed_database_gives_a_short_answer(client, database, table):
    log_in(client)
    database.execute(f"DROP TABLE {table}")
    database.commit()

    response = client.get(LIST)

    assert (response.status_code, response.json()["detail"]) == (503, "Baza chwilowo nie działa")
    assert response.headers["cache-control"] == "no-store"


def test_without_database_settings_only_the_panel_stops(monkeypatch):
    monkeypatch.setattr(app.state, "pool", None, raising=False)
    client = TestClient(app)

    assert log_in(client).status_code == 503
    assert client.get("/health").status_code == 200
