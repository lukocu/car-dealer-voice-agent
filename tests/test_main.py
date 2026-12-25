import asyncio
from pathlib import Path

import pytest
from livekit.agents import ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage

from voice_agent import main
from voice_agent.config import ConfigError, Settings
from voice_agent.metrics import SessionRecorder
from voice_agent.speech import speak_phone_naturally

SETTINGS = Settings(
    deepgram_api_key="test",
    google_credentials_file=Path("missing.json"),
    google_cloud_project="test",
    google_cloud_location="eu",
)


@pytest.mark.parametrize(("variant", "detection"), [("nova", "vad"), ("flux", "stt")])
def test_variant_selects_end_of_turn_detection(variant, detection, monkeypatch):
    monkeypatch.setattr(main, "build_llm", lambda settings: None)
    monkeypatch.setattr(main, "build_tts", lambda settings: None)

    async def build():
        return main.build_session(SETTINGS, variant)

    session = asyncio.run(build())

    assert session.turn_detection == detection
    assert session.options.endpointing["min_delay"] == 0.8
    assert speak_phone_naturally in session.options.tts_text_transforms


@pytest.mark.parametrize(("value", "saved"), [(None, False), ("0", False), ("1", True)])
def test_entrypoint_never_records_and_saves_text_only_on_request(
    value, saved, monkeypatch, tmp_path
):
    started, recorders = {}, []
    if value is None:
        monkeypatch.delenv("PROBE_SAVE_TRANSCRIPT", raising=False)
    else:
        monkeypatch.setenv("PROBE_SAVE_TRANSCRIPT", value)

    class SpyRecorder(SessionRecorder):
        def attach(self, session):
            recorders.append(self)

    class FakeSession:
        def on(self, *_):
            pass

        async def start(self, agent, **options):
            started.update(options)

    class FakeContext:
        room = None

    monkeypatch.setattr(main, "SESSIONS_DIR", tmp_path)
    monkeypatch.setattr(main, "SessionRecorder", SpyRecorder)
    monkeypatch.setattr(main, "load_settings", lambda: SETTINGS)
    monkeypatch.setattr(main, "build_session", lambda *_: FakeSession())
    asyncio.run(main.entrypoint(FakeContext()))

    assert started["record"] is False
    message = ChatMessage(role="user", content=["Dzień dobry"])
    recorders[0].on_item(ConversationItemAddedEvent(item=message))
    (path,) = tmp_path.iterdir()
    assert ("Dzień dobry" in path.read_text(encoding="utf-8")) is saved


def test_unknown_variant_is_a_readable_settings_error(monkeypatch):
    monkeypatch.setenv("STT_VARIANT", "zly")

    with pytest.raises(ConfigError, match="nova, flux"):
        main.stt_variant()


def test_nova_is_the_default_variant(monkeypatch):
    monkeypatch.delenv("STT_VARIANT", raising=False)

    assert main.stt_variant() == "nova"
