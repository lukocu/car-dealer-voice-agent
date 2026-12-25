import time

import pytest
from fastapi.testclient import TestClient
from livekit import api

from app import main
from voice_agent.config import ConfigError, LiveKitSettings, load_livekit_settings

SETTINGS = LiveKitSettings("wss://test.livekit.cloud", "klucz-testowy", "sekret-testowy" * 4)
ORIGIN = {"Origin": "http://127.0.0.1:8000"}
client = TestClient(main.app)


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(main, "load_livekit_settings", lambda: SETTINGS)
    monkeypatch.setattr(main, "load_allowed_origins", lambda: {"http://127.0.0.1:8000"})


def read_token(token: str) -> api.access_token.Claims:
    return api.TokenVerifier(SETTINGS.api_key, SETTINGS.api_secret).verify(token)


def test_token_opens_only_one_new_room_with_our_agent():
    response = client.post("/api/session", headers=ORIGIN)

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


def test_token_is_valid_for_ten_minutes(monkeypatch):
    issued = {}
    encode = api.access_token.jwt.encode

    def spy(claims, *args, **options):
        issued.update(claims)
        return encode(claims, *args, **options)

    monkeypatch.setattr(api.access_token.jwt, "encode", spy)
    client.post("/api/session", headers=ORIGIN)

    assert issued["exp"] == pytest.approx(time.time() + 600, abs=5)


def test_every_conversation_gets_its_own_room_and_identity():
    tokens = [client.post("/api/session", headers=ORIGIN).json()["participant_token"] for _ in "12"]
    first, second = map(read_token, tokens)

    assert first.video.room != second.video.room
    assert first.identity != second.identity


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://obca.pl"}, {"Origin": "null"}])
def test_other_pages_cannot_start_a_conversation(headers):
    response = client.post("/api/session", headers=headers)

    assert response.status_code == 403
    assert "token" not in response.text


def test_missing_keys_give_503_without_details(monkeypatch):
    def missing():
        raise ConfigError("Uzupełnij w pliku .env: LIVEKIT_API_SECRET")

    monkeypatch.setattr(main, "load_livekit_settings", missing)
    response = client.post("/api/session", headers=ORIGIN)

    assert response.status_code == 503
    assert "LIVEKIT" not in response.text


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
