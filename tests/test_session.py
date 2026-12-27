import logging
import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from livekit import api

from app import main, staff_api
from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.links import MAX_CONVERSATIONS, LinkStore
from app.session import create_session
from voice_agent.config import ConfigError, LiveKitSettings, load_livekit_settings

SETTINGS = LiveKitSettings("wss://test.livekit.cloud", "klucz-testowy", "sekret-testowy" * 4)
ORIGIN = {"Origin": "http://127.0.0.1:8000"}
SESSION, LINK = "/api/session", "/api/link"
client = TestClient(main.app)


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(staff_api, "load_livekit_settings", lambda: SETTINGS)
    monkeypatch.setattr(staff_api, "load_allowed_origins", lambda: {"http://127.0.0.1:8000"})


@pytest.fixture
def links(database, empty_database_url, monkeypatch):
    database.commit()
    with create_pool(empty_database_url) as pool:
        monkeypatch.setitem(main.app.dependency_overrides, staff_api.get_pool, lambda: pool)
        yield LinkStore(pool)


@pytest.fixture
def code(links):
    return links.create("Zofia", main.clock()).code


def ask(path, code, headers=ORIGIN):
    return client.post(path, json={"code": code}, headers=headers)


def places(database):
    database.commit()
    return database.execute("SELECT count(*) FROM conversation_entries").fetchone()[0]


def read_token(token: str) -> api.access_token.Claims:
    return api.TokenVerifier(SETTINGS.api_key, SETTINGS.api_secret).verify(token)


def test_token_opens_only_one_new_room_with_our_agent(code, links):
    response = ask(SESSION, code)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"server_url", "participant_token"}
    assert response.json()["server_url"] == SETTINGS.url
    claims = read_token(response.json()["participant_token"])
    assert claims.video.room_join and claims.video.room and claims.identity
    assert claims.video.can_publish_sources == ["microphone"]
    for right in ("room_create", "room_list", "room_admin", "room_record", "agent", "hidden"):
        assert not getattr(claims.video, right)
    assert [agent.agent_name for agent in claims.room_config.agents] == ["car-dealer"]
    # Agent czeka na klienta 60 s, więc pokój nie może zniknąć wcześniej.
    assert claims.room_config.departure_timeout > 60
    # Miejsce czeka na ten pokój, a zaliczy je dopiero agent.
    assert links.check(code, main.clock()).remaining == 5
    assert links.claim(claims.video.room, main.clock())
    assert links.check(code, main.clock()).remaining == 4


def test_token_is_valid_for_two_minutes(monkeypatch):
    issued = {}
    encode = api.access_token.jwt.encode

    def spy(claims, *args, **options):
        issued.update(claims)
        return encode(claims, *args, **options)

    monkeypatch.setattr(api.access_token.jwt, "encode", spy)
    create_session(SETTINGS, "pokój")

    assert issued["exp"] == pytest.approx(time.time() + 120, abs=5)


def test_every_conversation_gets_its_own_room_and_identity(code):
    tokens = [ask(SESSION, code).json()["participant_token"] for _ in "12"]
    first, second = map(read_token, tokens)

    assert first.video.room != second.video.room
    assert first.identity != second.identity


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://obca.pl"}, {"Origin": "null"}])
def test_other_pages_cannot_start_a_conversation(headers, code, database):
    for path in (SESSION, LINK):
        response = ask(path, code, headers)

        assert response.status_code == 403
        assert "token" not in response.text
    assert places(database) == 0


def test_only_a_working_code_gets_a_token(code, links, database):
    for wrong in ("", "zmyślony", code[:-1]):
        response = ask(SESSION, wrong)
        assert (response.status_code, response.json()) == (409, {"detail": "invalid"})
        assert ask(LINK, wrong).json() == {"state": "invalid", "remaining": 0}
    for body in (None, {}, {"kod": code}, {"code": [code]}, code):
        assert client.post(SESSION, json=body, headers=ORIGIN).status_code == 422
    assert places(database) == 0

    links.disable(1, main.clock())
    assert ask(SESSION, code).json() == {"detail": "invalid"}
    assert ask(LINK, code).json() == {"state": "invalid", "remaining": 0}
    assert places(database) == 0


def test_checking_the_link_takes_no_place_and_refusals_say_why(code, links, database, monkeypatch):
    for _ in range(MAX_CONVERSATIONS + 1):
        response = ask(LINK, code)
        assert response.json() == {"state": "active", "remaining": 5}
        assert response.headers["cache-control"] == "no-store"
    assert places(database) == 0

    tokens = [ask(SESSION, code).json()["participant_token"] for _ in range(MAX_CONVERSATIONS)]
    refusal = ask(SESSION, code)
    assert (refusal.status_code, refusal.json()) == (409, {"detail": "busy"})
    assert refusal.headers["cache-control"] == "no-store"
    assert ask(LINK, code).json() == {"state": "busy", "remaining": 5}

    for token in tokens:
        assert links.claim(read_token(token).video.room, main.clock())
    assert ask(SESSION, code).json() == {"detail": "used_up"}
    assert ask(LINK, code).json() == {"state": "used_up", "remaining": 0}

    old = links.create("Tomasz", datetime.now(TIMEZONE) - timedelta(days=15)).code
    assert ask(SESSION, old).json() == {"detail": "expired"}
    assert ask(LINK, old).json()["state"] == "expired"


def test_answers_and_logs_do_not_repeat_the_code(code, database, caplog):
    caplog.set_level(logging.DEBUG)
    answers = [ask(path, code) for path in (LINK, SESSION)]
    for body in ({"code": [code]}, {"kod": code}, {"code": code * 1000}):
        answers += [client.post(path, json=body, headers=ORIGIN) for path in (LINK, SESSION)]
    database.execute("DROP TABLE access_links CASCADE")
    database.commit()
    failed = [ask(path, code) for path in (LINK, SESSION)]

    assert [answer.status_code for answer in answers] == [200, 200, 422, 422, 422, 422, 413, 413]
    assert [answer.status_code for answer in failed] == [503, 503]
    assert not any(code in answer.text for answer in [*answers, *failed])
    assert code not in caplog.text


def test_without_a_database_nobody_gets_a_token(monkeypatch):
    monkeypatch.setattr(main.app.state, "pool", None, raising=False)
    for path in (LINK, SESSION):
        response = ask(path, "zmyślony")
        assert response.status_code == 503
        assert "token" not in response.text


def test_missing_keys_give_503_and_take_no_place(code, database, monkeypatch):
    def missing():
        raise ConfigError("Uzupełnij w pliku .env: LIVEKIT_API_SECRET")

    monkeypatch.setattr(staff_api, "load_livekit_settings", missing)
    response = ask(SESSION, code)

    assert response.status_code == 503
    assert "LIVEKIT" not in response.text
    assert places(database) == 0


def test_photos_are_served():
    response = client.get("/photos/kia-sportage.jpg")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


def test_livekit_settings_name_missing_fields_and_hide_secrets():
    with pytest.raises(ConfigError) as error:
        load_livekit_settings({"LIVEKIT_URL": "wss://test"})

    assert str(error.value) == "Uzupełnij w pliku .env: LIVEKIT_API_KEY, LIVEKIT_API_SECRET"
    assert SETTINGS.api_key not in repr(SETTINGS)
    assert SETTINGS.api_secret not in repr(SETTINGS)
