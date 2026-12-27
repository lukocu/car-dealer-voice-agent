import asyncio
import logging
from datetime import date, datetime
from types import SimpleNamespace
from uuid import UUID

import pytest
from livekit import rtc
from livekit.agents import Agent, AgentSession, ConversationItemAddedEvent
from livekit.agents.llm import AgentHandoff, ChatMessage
from livekit.agents.voice.io import AudioOutput, AudioOutputCapabilities

from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.contacts import ContactRequest, ContactsUnavailable
from app.conversations import ConversationStore, ConversationsUnavailable
from probe.memory_drives import MemoryDrives
from voice_agent import transcript as transcript_module
from voice_agent.transcript import RecordedContacts, RecordedDrives, Transcript

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)


class FakeStore:
    def __init__(self, failure=None):
        self.saved = []
        self.failure = failure

    def save(self, started_at, ended_at, messages, drives, contact_ids):
        self.saved.append((started_at, ended_at, messages, drives, contact_ids))
        if self.failure:
            raise self.failure


async def close():
    pass


CLOSED = SimpleNamespace(aclose=close)


def make(store=None):
    store = store or FakeStore()
    return Transcript(store, lambda: NOW), store


def say(transcript, role, text, **options):
    item = ChatMessage(role=role, content=[text], created_at=NOW.timestamp(), **options)
    transcript.on_item(ConversationItemAddedEvent(item=item))


def finish(transcript, session=CLOSED):
    asyncio.run(transcript.finish(session))


def book(transcript, car_id=1, hour=10):
    drives = RecordedDrives(MemoryDrives(names={1: "Kia Ceed", 2: "Seat Leon"}), transcript)

    def save(car_id=car_id, hour=hour):
        return drives.save(car_id, date(2026, 9, 8), hour, "Anna", "512345678", NOW)

    return save


def test_only_what_was_really_said_is_saved():
    transcript, store = make()
    say(transcript, "assistant", "Dzień dobry", interrupted=True)
    say(transcript, "system", "Ukryte polecenie")
    say(transcript, "assistant", "  ")
    say(transcript, "user", " Szukam kombi ")
    transcript.on_item(ConversationItemAddedEvent(item=AgentHandoff(new_agent_id="a")))

    finish(transcript)

    ((_, _, messages, drives, contact_ids),) = store.saved
    assert [(m.role, m.text, m.at, m.interrupted) for m in messages] == [
        ("assistant", "Dzień dobry", NOW, True),
        ("client", "Szukam kombi", NOW, False),
    ]
    assert (drives, contact_ids) == ((), ())


def test_silent_client_leaves_no_conversation():
    transcript, store = make()
    say(transcript, "assistant", "Dzień dobry")

    finish(transcript)

    assert store.saved == []


def test_conversation_is_saved_once():
    transcript, store = make()
    say(transcript, "user", "Dzień dobry")

    finish(transcript)
    finish(transcript)

    assert len(store.saved) == 1


def test_repeated_drive_is_in_the_conversation_once():
    transcript, store = make()
    say(transcript, "user", "Tak")
    save = book(transcript)

    assert save() == save()
    save(car_id=2, hour=11)
    finish(transcript)

    ((*_, drives, _),) = store.saved
    assert [(d.id, d.car_name, d.starts_at.hour, d.client_name, d.phone) for d in drives] == [
        (1, "Kia Ceed", 10, "Anna", "512345678"),
        (2, "Seat Leon", 11, "Anna", "512345678"),
    ]


class FakeContacts:
    """Ten sam klucz daje tę samą prośbę, jak w bazie."""

    def __init__(self):
        self.saved = {}

    def save(self, key, client_name, phone, matter, now):
        if key.int == 0:
            raise ContactsUnavailable
        number = self.saved.setdefault(key, len(self.saved) + 7)
        return ContactRequest(number, client_name, matter, now, None, False, phone, None)


def test_only_saved_requests_are_linked_to_the_conversation():
    transcript, store = make()
    say(transcript, "user", "Tak")
    contacts = RecordedContacts(FakeContacts(), transcript)

    for key in (1, 1, 2):
        contacts.save(UUID(int=key), "Anna", "512345678", "kredyt", NOW)
    with pytest.raises(ContactsUnavailable):
        contacts.save(UUID(int=0), "Anna", "512345678", "kredyt", NOW)
    finish(transcript)

    ((*_, contact_ids),) = store.saved
    assert sorted(contact_ids) == [7, 8]


def test_clock_set_back_does_not_lose_the_conversation():
    times = [NOW, NOW.replace(hour=11)]
    store = FakeStore()
    transcript = Transcript(store, lambda: times.pop(0))
    say(transcript, "user", "Dzień dobry")

    finish(transcript)

    ((started_at, ended_at, *_),) = store.saved
    assert started_at == ended_at == NOW


def test_database_failure_does_not_stop_closing_or_leak(caplog):
    transcript, store = make(FakeStore(ConversationsUnavailable()))
    say(transcript, "user", "Nazywam się Anna")
    book(transcript)()

    with caplog.at_level(logging.DEBUG):
        finish(transcript)

    assert len(store.saved) == 1
    assert "nie trafiła do panelu" in caplog.text
    assert "Anna" not in caplog.text
    assert "512345678" not in caplog.text


def test_stopped_database_does_not_stop_closing(monkeypatch, caplog):
    monkeypatch.setattr("app.cars.QUERY_TIMEOUT_S", 1)
    with create_pool("postgresql://nikt@127.0.0.1:1/brak") as pool:
        transcript, _ = make(ConversationStore(pool))
        say(transcript, "user", "Nazywam się Anna")
        finish(transcript)

    assert "nie trafiła do panelu" in caplog.text
    assert "Anna" not in caplog.text


def test_stuck_session_does_not_lose_the_conversation(monkeypatch):
    monkeypatch.setattr(transcript_module, "CLOSE_LIMIT_S", 0.01)
    transcript, store = make()
    say(transcript, "user", "Dzień dobry")

    finish(transcript, SimpleNamespace(aclose=asyncio.Event().wait))

    assert len(store.saved) == 1


class Speaker(AudioOutput):
    """Głośnik, który nigdy nie kończy. Po przerwaniu podaje usłyszaną część zdania."""

    def __init__(self):
        super().__init__(label="głośnik", capabilities=AudioOutputCapabilities(pause=False))
        self.playing = asyncio.Event()

    async def capture_frame(self, frame):
        await super().capture_frame(frame)
        self.on_playback_started(created_at=NOW.timestamp())
        self.playing.set()

    def flush(self):
        super().flush()

    def clear_buffer(self):
        self.on_playback_finished(
            playback_position=0.5, interrupted=True, synchronized_transcript="Mamy dwa"
        )


async def one_frame():
    yield rtc.AudioFrame.create(24000, 1, 24000)


@pytest.mark.parametrize("library_closes_too", [False, True])
def test_real_session_keeps_the_sentence_cut_by_leaving(library_closes_too):
    transcript, store = make()

    async def run():
        session = AgentSession()
        transcript.attach(session)
        session.output.audio = speaker = Speaker()
        await session.start(Agent(instructions=""), record=False)
        say(transcript, "user", "Szukam kombi")
        session.say("Mamy dwa takie auta.", audio=one_frame())
        await asyncio.wait_for(speaker.playing.wait(), 5)
        assert store.saved == []
        closing = [session.aclose()] if library_closes_too else []
        await asyncio.gather(*closing, transcript.finish(session))

    asyncio.run(run())

    ((_, _, messages, *_),) = store.saved
    assert [(m.role, m.text, m.interrupted) for m in messages] == [
        ("client", "Szukam kombi", False),
        ("assistant", "Mamy dwa", True),
    ]
