import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from livekit.agents import ConversationItemAddedEvent, FunctionToolsExecutedEvent
from livekit.agents.llm import ChatMessage, FunctionCall, FunctionCallOutput

from app import main
from app.calendar_rules import TIMEZONE, slot_start
from app.cars import create_pool
from app.cleanup import clean_up, forget_old_texts
from voice_agent.config import PROJECT_ROOT, ConfigError
from voice_agent.metrics import SessionRecorder

CLEANED = ("trial_drives", "conversations", "contact_requests", "access_links")
NO_DATABASE = "postgresql://nikt@127.0.0.1:1/brak"


def make_older(path, days):
    old = time.time() - days * 24 * 3600
    os.utime(path, (old, old))


def old_conversation(folder):
    path = folder / "a.jsonl"
    path.write_text('{"type": "message", "text": "Kia"}\n', encoding="utf-8")
    make_older(path, 8)
    return path


def insert_drive(database, days_ago, car_id):
    day = datetime.now(TIMEZONE).date() - timedelta(days=days_ago)
    database.execute(
        "INSERT INTO trial_drives (car_id, car_name, starts_at, place, client_name, phone)"
        " VALUES (%s, 'Kia Ceed', %s, 1, 'Anna', '512345678')",
        [car_id, slot_start(day, 10)],
    )


@pytest.mark.parametrize(("days", "kept"), [(6, True), (8, False)])
def test_conversation_text_disappears_after_a_week_but_times_stay(days, kept, tmp_path):
    path = tmp_path / "a.jsonl"
    recorder = SessionRecorder(path, save_transcript=True)
    message = ChatMessage(role="assistant", content=["Kia"], metrics={"e2e_latency": 1.0})
    call = FunctionCall(call_id="1", name="search_cars", arguments='{"brands": ["Kia"]}')
    recorder.on_item(ConversationItemAddedEvent(item=message))
    output = FunctionCallOutput(call_id="1", output="", is_error=False)
    recorder.on_tools(
        FunctionToolsExecutedEvent(function_calls=[call], function_call_outputs=[output])
    )
    assert path.read_text(encoding="utf-8").count("Kia") == 2
    make_older(path, days)

    forget_old_texts(tmp_path)

    text = path.read_text(encoding="utf-8")
    assert ("Kia" in text) is kept
    assert json.loads(text.splitlines()[0])["e2e_latency"] == 1.0


def test_line_cut_by_a_crash_disappears_too(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_text('{"type": "message"}\n{"text": "Ki', encoding="utf-8")
    make_older(path, 8)

    forget_old_texts(tmp_path)

    assert path.read_text(encoding="utf-8") == '{"type": "message"}\n'


def insert_conversation(database, days_ago, is_example=False):
    ended_at = datetime.now(TIMEZONE) - timedelta(days=days_ago)
    database.execute(
        "INSERT INTO conversations (started_at, ended_at, messages, is_example)"
        """ VALUES (%s, %s, '[{"role": "client", "text": "Kia"}]', %s)""",
        [ended_at, ended_at, is_example],
    )


def insert_contact(database, days_ago):
    database.execute(
        "INSERT INTO contact_requests (request_key, client_name, phone, matter, created_at)"
        " VALUES (gen_random_uuid(), 'Anna', '512345678', 'kredyt', %s)",
        [datetime.now(TIMEZONE) - timedelta(days=days_ago)],
    )


def insert_link(database, days_ago):
    """Link wyłączony przed podaną liczbą dni."""
    ended_at = datetime.now(TIMEZONE) - timedelta(days=days_ago)
    database.execute(
        "INSERT INTO access_links (label, code_hash, created_at, expires_at, disabled_at)"
        " VALUES ('Zofia', sha256(%s), %s, %s, %s)",
        [str(days_ago).encode(), ended_at, ended_at + timedelta(days=14), ended_at],
    )


def test_cleaning_removes_old_data_of_every_kind(database, empty_database_url, tmp_path):
    insert_drive(database, days_ago=7, car_id=1)
    insert_drive(database, days_ago=8, car_id=2)
    insert_conversation(database, days_ago=6)
    insert_conversation(database, days_ago=8)
    insert_conversation(database, days_ago=8, is_example=True)
    insert_contact(database, days_ago=6)
    insert_contact(database, days_ago=8)
    insert_link(database, days_ago=6)
    insert_link(database, days_ago=8)
    database.execute(
        "INSERT INTO staff_sessions (token_hash, expires_at) VALUES"
        " (sha256('a'), now() - interval '1 minute'), (sha256('b'), now() + interval '1 hour')"
    )
    database.commit()
    path = old_conversation(tmp_path)

    with create_pool(empty_database_url) as pool:
        clean_up(pool, tmp_path)

    assert database.execute("SELECT car_id FROM trial_drives").fetchall() == [(1,)]
    assert database.execute("SELECT id FROM conversations ORDER BY id").fetchall() == [(1,), (3,)]
    assert database.execute("SELECT id FROM contact_requests").fetchall() == [(1,)]
    assert database.execute("SELECT id FROM access_links").fetchall() == [(1,)]
    assert database.execute("SELECT token_hash = sha256('b') FROM staff_sessions").fetchall() == [
        (True,)
    ]
    assert "Kia" not in path.read_text(encoding="utf-8")


def test_stopped_database_does_not_keep_old_texts(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr("app.cars.QUERY_TIMEOUT_S", 1)
    path = old_conversation(tmp_path)

    with create_pool(NO_DATABASE) as pool:
        clean_up(pool, tmp_path)

    assert "Kia" not in path.read_text(encoding="utf-8")
    assert "Stare jazdy nie zostały usunięte" in caplog.text
    assert "Stare rozmowy nie zostały usunięte" in caplog.text
    assert "Stare prośby o kontakt nie zostały usunięte" in caplog.text
    assert "Stare linki nie zostały usunięte" in caplog.text


def test_calendar_link_outlives_the_drive(database, empty_database_url, tmp_path):
    """Bez niego dane klienta zostałyby w kalendarzu Google."""
    insert_drive(database, days_ago=8, car_id=1)
    database.execute("INSERT INTO calendar_events VALUES (1, 'abcde', now())")
    database.commit()

    with create_pool(empty_database_url) as pool:
        clean_up(pool, tmp_path)

    assert database.execute("SELECT count(*) FROM trial_drives").fetchone() == (0,)
    assert database.execute("SELECT event_id FROM calendar_events").fetchall() == [("abcde",)]


@pytest.mark.parametrize("missing", CLEANED)
def test_one_failed_step_does_not_stop_the_others(database, empty_database_url, tmp_path, missing):
    insert_drive(database, days_ago=8, car_id=1)
    insert_conversation(database, days_ago=8)
    insert_contact(database, days_ago=8)
    insert_link(database, days_ago=8)
    database.execute(f"DROP TABLE {missing} CASCADE")
    database.commit()

    with create_pool(empty_database_url) as pool:
        clean_up(pool, tmp_path)

    for other in {*CLEANED} - {missing}:
        assert database.execute(f"SELECT count(*) FROM {other}").fetchone() == (0,)


def test_server_cleans_at_start_and_repeats(monkeypatch):
    runs = []
    monkeypatch.setattr(main, "clean_old_data", lambda: runs.append(1))
    monkeypatch.setattr(main, "CLEAN_EVERY_S", 0.01)

    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
        deadline = time.monotonic() + 5
        while len(runs) < 3 and time.monotonic() < deadline:
            time.sleep(0.01)

    assert len(runs) >= 3


def test_server_works_without_database_settings(monkeypatch, caplog):
    def fail():
        raise ConfigError("Uzupełnij w pliku .env: DATABASE_URL")

    monkeypatch.setattr(main, "load_database_url", fail)

    main.clean_old_data()
    assert "DATABASE_URL" in caplog.text

    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/staff/conversations").status_code == 503


def test_server_opens_the_panel_database_and_closes_it(database, empty_database_url, monkeypatch):
    database.commit()
    monkeypatch.setattr(main, "load_database_url", lambda: empty_database_url)
    monkeypatch.setattr(main, "clean_old_data", lambda: None)

    with TestClient(main.app) as client:
        assert client.get("/api/staff/conversations").status_code == 401
        pool = main.app.state.pool
        assert not pool.closed

    assert pool.closed


def test_server_does_not_load_agent_libraries():
    code = "import sys, app.main; sys.exit('livekit.agents' in sys.modules)"

    assert subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT).returncode == 0
