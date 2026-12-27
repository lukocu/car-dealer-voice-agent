import asyncio
import json
import logging
import subprocess
import sys
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from livekit.agents import APIConnectionError

from app import main, rater
from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.conversations import ConversationStore, ConversationsUnavailable, Message
from voice_agent.config import ConfigError

GOOD = json.dumps(
    {
        "basis": "Klient szuka Škody.",
        "level": "warm",
        "reason_detail": "Klient musi się zastanowić.",
        "reason": "thinking",
    }
)
SECRET = "Szukam Škody, mówi Zenobia"


class FakeModel:
    """Kolejne odpowiedzi: tekst albo błąd. Ostatnia się powtarza."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = 0

    def chat(self, **_):
        self.calls += 1
        return self

    async def collect(self):
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        usage = SimpleNamespace(prompt_tokens=400, completion_tokens=60)
        return SimpleNamespace(text=answer, usage=usage)


@pytest.fixture
def store(database, empty_database_url, monkeypatch):
    database.commit()
    monkeypatch.setattr(rater, "CHECK_EVERY_S", 0.01)
    monkeypatch.setattr(rater, "PAUSE_AFTER_FAILURE_S", 0.01)
    with create_pool(empty_database_url) as pool:
        yield ConversationStore(pool)


def now():
    return datetime.now(TIMEZONE)


def save(store):
    ended_at = now()
    return store.save(ended_at, ended_at, [Message("client", SECRET, ended_at)])


def make_due(database):
    """Zamiast czekać 2 minuty na następną próbę."""
    database.execute("UPDATE conversation_ratings SET next_try_at = now() - interval '1 second'")
    database.commit()


def keep_rating_until(store, model, done):
    async def run():
        task = asyncio.create_task(rater.keep_rating(store, model))
        async with asyncio.timeout(10):
            while not done():
                assert not task.done()
                await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled()

    asyncio.run(run())


def test_every_conversation_is_rated_once(store):
    numbers = [save(store) for _ in range(3)]
    model = FakeModel(GOOD)

    keep_rating_until(store, model, lambda: all(row.rating for row in store.list(now())))

    assert {store.get(number, now()).rating.level for number in numbers} == {"warm"}
    assert model.calls == 3


@pytest.mark.parametrize("failure", [APIConnectionError(SECRET), RuntimeError(SECRET), SECRET, ""])
def test_failed_rating_is_tried_again_without_private_logs(store, database, caplog, failure):
    number = save(store)
    model = FakeModel(failure, GOOD)
    with caplog.at_level(logging.INFO):
        keep_rating_until(store, model, lambda: model.calls == 1)
        assert store.get(number, now()).rating is None
        make_due(database)
        # Wpis powstaje tuż po zapisie oceny, więc czekanie na samą ocenę bywa za krótkie.
        keep_rating_until(store, model, lambda: "oceniona" in caplog.text)

    assert store.get(number, now()).rating
    assert model.calls == 2
    assert f"Rozmowa {number} oceniona, tokeny: 400 + 60" in caplog.text
    for private in ("Škody", "Zenobia", "zastanowić"):
        assert private not in caplog.text


def test_after_five_failures_model_is_not_asked_again(store, database):
    save(store)
    model = FakeModel(APIConnectionError())

    async def try_five_times():
        for _ in range(5):
            make_due(database)
            await rater.rate_next(store, model)
        assert store.claim_unrated(now() + timedelta(days=5)) is None

    asyncio.run(try_five_times())
    assert model.calls == 5


def test_stopped_database_does_not_stop_rating(monkeypatch):
    monkeypatch.setattr(rater, "PAUSE_AFTER_FAILURE_S", 0.01)
    tries = []

    class BrokenStore:
        def claim_unrated(self, _):
            tries.append(1)
            raise ConversationsUnavailable

    keep_rating_until(BrokenStore(), FakeModel(GOOD), lambda: len(tries) >= 3)


def test_missing_settings_turn_off_only_rating(monkeypatch, caplog):
    def fail():
        raise ConfigError("Uzupełnij w pliku .env: GOOGLE_CLOUD_PROJECT")

    monkeypatch.setattr(rater, "load_settings", fail)

    asyncio.run(rater.rate_conversations(None))

    assert caplog.text.count("GOOGLE_CLOUD_PROJECT") == 1


def test_usage_is_visible_in_server_log():
    code = (
        "from app import rater; from app.logs import show_info;"
        " show_info(rater.logger); show_info(rater.logger);"
        "rater.logger.info('tokeny: 400 + 60')"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stderr.count("tokeny: 400 + 60") == 1


def start_server(monkeypatch, url):
    """Uruchamia serwer i zwraca, ile razy zaczęło się ocenianie i czy skończyło się z serwerem."""
    events = []

    async def fake(_):
        events.append("start")
        try:
            await asyncio.sleep(3600)
        finally:
            events.append("stop")

    monkeypatch.setattr(main, "rate_conversations", fake)
    monkeypatch.setattr(main, "clean_old_data", lambda: None)
    monkeypatch.setattr(main, "load_database_url", lambda: url)
    started = time.monotonic()
    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
    assert time.monotonic() - started < 10
    return events


def test_server_in_tests_does_not_rate(store, empty_database_url, monkeypatch):
    assert start_server(monkeypatch, empty_database_url) == []


def test_server_rates_and_stops_at_once(store, empty_database_url, monkeypatch):
    monkeypatch.setenv("RATE_CONVERSATIONS", "1")

    assert start_server(monkeypatch, empty_database_url) == ["start", "stop"]
