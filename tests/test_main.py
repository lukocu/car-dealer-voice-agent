import asyncio
from pathlib import Path

import pytest
from livekit.agents import ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage

from voice_agent import main
from voice_agent.config import Settings
from voice_agent.metrics import SessionRecorder
from voice_agent.speech import speak_numbers_naturally

SETTINGS = Settings(
    deepgram_api_key="test",
    google_credentials_file=Path("missing.json"),
    google_cloud_project="test",
    google_cloud_location="eu",
)


def test_silence_ends_the_turn(monkeypatch):
    monkeypatch.setattr(main, "build_llm", lambda settings: None)
    monkeypatch.setattr(main, "build_tts", lambda settings: None)

    async def build():
        return main.build_session(SETTINGS)

    session = asyncio.run(build())

    assert session.turn_detection == "vad"
    assert session.options.endpointing["min_delay"] == 0.8
    assert session.options.interruption["false_interruption_timeout"] == 1.0
    assert session.options.interruption["resume_false_interruption"]
    assert speak_numbers_naturally in session.options.tts_text_transforms


@pytest.mark.parametrize(("value", "saved"), [(None, True), ("0", False)])
def test_entrypoint_never_records_audio_and_saves_text_unless_disabled(
    value, saved, monkeypatch, tmp_path
):
    started, recorders, shutdown, offers = {}, [], [], []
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

        def add_shutdown_callback(self, callback):
            shutdown.append(callback)

    class FakeOffer:
        def __init__(self, url):
            offers.append(self)

        def open(self):
            self.is_open = True

        def close(self):
            self.is_open = False

    monkeypatch.setattr(main, "SESSIONS_DIR", tmp_path)
    monkeypatch.setattr(main, "SessionRecorder", SpyRecorder)
    monkeypatch.setattr(main, "load_settings", lambda: SETTINGS)
    monkeypatch.setattr(main, "load_database_url", lambda: "adres")
    monkeypatch.setattr(main, "Offer", FakeOffer)
    monkeypatch.setattr(main, "build_session", lambda *_: FakeSession())
    asyncio.run(main.entrypoint(FakeContext()))

    assert started["record"] is False
    assert offers[0].is_open
    asyncio.run(shutdown[0]())
    assert not offers[0].is_open
    message = ChatMessage(role="user", content=["Dzień dobry"])
    recorders[0].on_item(ConversationItemAddedEvent(item=message))
    (path,) = tmp_path.iterdir()
    assert ("Dzień dobry" in path.read_text(encoding="utf-8")) is saved
