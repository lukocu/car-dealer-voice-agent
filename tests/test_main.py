import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from livekit import rtc
from livekit.agents import ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage

from app.contacts import ContactStore
from voice_agent import main
from voice_agent.agent import DealerAgent
from voice_agent.config import Settings
from voice_agent.contact import MemoryContacts
from voice_agent.metrics import SessionRecorder
from voice_agent.speech import speak_naturally
from voice_agent.transcript import RecordedContacts

SETTINGS = Settings(
    deepgram_api_key="test",
    google_credentials_file=Path("missing.json"),
    google_cloud_project="test",
    google_cloud_location="eu",
)


class FakeRoom(rtc.EventEmitter):
    def __init__(self, *clients: str) -> None:
        super().__init__()
        self.remote_participants = dict.fromkeys(clients)
        self.methods: list[str] = []
        self.local_participant = SimpleNamespace(
            register_rpc_method=lambda name, _: self.methods.append(name)
        )

    def leave(self) -> None:
        self.remote_participants.clear()
        self.emit("participant_disconnected", None)

    def come_back(self) -> None:
        self.remote_participants["klient"] = None
        self.emit("participant_connected", None)


def test_short_network_loss_keeps_the_conversation():
    async def run():
        room, ends = FakeRoom("klient"), []
        session = SimpleNamespace(shutdown=lambda: ends.append(1))
        main.end_when_client_is_gone(room, session, limit=0.05)
        await asyncio.sleep(0.1)
        assert ends == []
        room.leave()
        await asyncio.sleep(0.01)
        room.come_back()
        await asyncio.sleep(0.1)
        assert ends == []
        room.leave()
        await asyncio.sleep(0.1)
        return ends

    assert asyncio.run(run()) == [1]


def test_agent_does_not_wait_forever_for_a_client_who_left_early():
    async def run():
        ends = []
        session = SimpleNamespace(shutdown=lambda: ends.append(1))
        main.end_when_client_is_gone(FakeRoom(), session, limit=0.01)
        await asyncio.sleep(0.05)
        return ends

    assert asyncio.run(run()) == [1]
    assert main.CLIENT_ABSENCE_LIMIT_S == 60


@pytest.mark.parametrize("answers", [True, False])
def test_forced_end_deletes_the_room_and_does_not_wait_for_it_long(monkeypatch, answers):
    monkeypatch.setattr(main, "ROOM_DELETION_LIMIT_S", 0.05)
    log = []

    async def run():
        deleted = asyncio.Future()
        if answers:
            deleted.set_result(None)

        def delete_room():
            log.append("pokój")
            return deleted

        await main.force_end(SimpleNamespace(delete_room=delete_room, shutdown=log.append))

    asyncio.run(asyncio.wait_for(run(), 1))
    assert log == ["pokój", "limit czasu"]


def test_agent_has_the_name_from_the_token():
    assert main.server._agent_name == "car-dealer"


def test_silence_ends_the_turn(monkeypatch):
    monkeypatch.setattr(main, "build_llm", lambda settings: None)
    monkeypatch.setattr(main, "build_tts", lambda settings: None)

    async def build():
        return main.build_session(SETTINGS)

    session = asyncio.run(build())

    assert session.turn_detection == "vad"
    assert session.options.endpointing["min_delay"] == 0.8
    assert session.options.interruption["false_interruption_timeout"] == 1.0
    assert session.options.interruption["mode"] == "vad"
    assert session.options.interruption["resume_false_interruption"]
    assert session.conn_options.llm_conn_options == main.MODEL_RETRIES
    assert speak_naturally in session.options.tts_text_transforms


@pytest.mark.parametrize("in_console", [True, False])
@pytest.mark.parametrize(("value", "saved"), [(None, True), ("0", False)])
def test_entrypoint_never_records_audio_and_saves_text_unless_disabled(
    value, saved, in_console, monkeypatch, tmp_path
):
    started, recorders, shutdown, offers = {}, [], [], []
    events, handlers = [], []
    if value is None:
        monkeypatch.delenv("PROBE_SAVE_TRANSCRIPT", raising=False)
    else:
        monkeypatch.setenv("PROBE_SAVE_TRANSCRIPT", value)

    class SpyRecorder(SessionRecorder):
        def attach(self, session):
            recorders.append(self)

    class FakeSession:
        def on(self, _, handler):
            handlers.append(handler)

        async def aclose(self):
            events.append("koniec sesji")

        def shutdown(self):
            pass

        async def start(self, agent, **options):
            assert isinstance(agent, DealerAgent)
            contacts = agent._contact._contacts
            kind = RecordedContacts if saved else ContactStore
            assert type(contacts) is (MemoryContacts if in_console else kind)
            started.update(options)

    class FakeContext:
        connected = False

        def __init__(self):
            self.room = FakeRoom()

        def is_fake_job(self):
            return in_console

        async def connect(self):
            self.connected = True

        def add_shutdown_callback(self, callback):
            shutdown.append(callback)

    class FakeOffer:
        def __init__(self, url):
            self.pool = "pula"
            offers.append(self)

        def open(self):
            self.is_open = True

        def close(self):
            self.is_open = False
            events.append("zamknięcie bazy")

    class FakeConversations:
        def __init__(self, pool):
            assert pool == "pula"

        def save(self, started_at, ended_at, messages, drives, contact_ids):
            assert [message.text for message in messages] == ["Dzień dobry"]
            assert contact_ids == ()
            events.append("zapis")

    monkeypatch.setattr(main, "SESSIONS_DIR", tmp_path)
    monkeypatch.setattr(main, "SessionRecorder", SpyRecorder)
    monkeypatch.setattr(main, "load_settings", lambda: SETTINGS)
    monkeypatch.setattr(main, "load_database_url", lambda: "adres")
    monkeypatch.setattr(main, "Offer", FakeOffer)
    monkeypatch.setattr(main, "ConversationStore", FakeConversations)
    cleaned = []
    monkeypatch.setattr(main, "clean_up", lambda *arguments: cleaned.append(arguments))
    monkeypatch.setattr(main, "build_session", lambda *_: FakeSession())
    limited = []
    monkeypatch.setattr(main, "limit_time", lambda _, agent, *__: limited.append(agent))
    context = FakeContext()
    opened = []
    message = ChatMessage(role="user", content=["Dzień dobry"])
    said = ConversationItemAddedEvent(item=message)

    async def run():
        await main.entrypoint(context)
        opened.append(offers[0].is_open)
        for handler in handlers:
            handler(said)
        await shutdown[0]()

    asyncio.run(run())

    assert started["record"] is False
    assert started["room_options"].text_input is False
    # Terminal nie ma pokoju w LiveKit, więc nie ma czego usuwać.
    assert started["room_options"].delete_room_on_close is not in_console
    assert context.connected is not in_console
    methods = ["getCurrentCars", "getCurrentDetails", "bookDrive"]
    assert context.room.methods == ([] if in_console else methods)
    # Limit długości ma każda rozmowa w przeglądarce, a próba w terminalu żadnego.
    assert [type(agent) for agent in limited] == ([] if in_console else [DealerAgent])
    assert opened == [True]
    assert not offers[0].is_open
    assert cleaned == [("pula", tmp_path)]
    # Do panelu trafiają tylko rozmowy z przeglądarki, przed zamknięciem bazy.
    in_panel = saved and not in_console
    assert events == [*(["koniec sesji", "zapis"] if in_panel else []), "zamknięcie bazy"]
    recorders[0].on_item(said)
    (path,) = tmp_path.iterdir()
    assert ("Dzień dobry" in path.read_text(encoding="utf-8")) is saved
