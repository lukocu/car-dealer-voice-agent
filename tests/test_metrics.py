import json
import os
import time

import pytest
from livekit.agents import ConversationItemAddedEvent, FunctionToolsExecutedEvent
from livekit.agents.llm import ChatMessage, FunctionCall, FunctionCallOutput

from voice_agent.metrics import SessionRecorder, Summary, forget_old_texts, summarize
from voice_agent.prompt import FILLER


def record(path, message, **options):
    SessionRecorder(path, **options).on_item(ConversationItemAddedEvent(item=message))
    return json.loads(path.read_text(encoding="utf-8"))


def test_summary_of_known_values():
    values = [float(value) for value in range(20, 0, -1)]

    assert summarize(values) == Summary(count=20, median=10.5, p95=19.0)


def test_summary_of_single_value_and_no_data():
    assert summarize([1.2]) == Summary(count=1, median=1.2, p95=1.2)
    assert summarize([]) == Summary(count=0, median=None, p95=None)


def test_reply_metrics_are_saved_without_text(tmp_path):
    message = ChatMessage(
        role="assistant",
        content=["Numer 512345678"],
        metrics={"e2e_latency": 1.1, "llm_node_ttft": 0.4, "tts_node_ttfb": 0.2},
    )

    assert record(tmp_path / "sessions" / "a.jsonl", message) == {
        "type": "message",
        "role": "assistant",
        "interrupted": False,
        "e2e_latency": 1.1,
        "llm_node_ttft": 0.4,
        "tts_node_ttfb": 0.2,
    }


def test_missing_latency_is_not_invented(tmp_path):
    row = record(tmp_path / "a.jsonl", ChatMessage(role="assistant", content=["Dzień dobry"]))

    assert "e2e_latency" not in row


def test_text_is_saved_only_on_request(tmp_path):
    message = ChatMessage(role="user", content=["Dzień dobry"])

    assert record(tmp_path / "a.jsonl", message, save_transcript=True)["text"] == "Dzień dobry"


def test_replies_around_a_search_are_marked_and_blocked_price_has_no_text(tmp_path):
    path = tmp_path / "a.jsonl"
    recorder = SessionRecorder(path)

    def say(role, text, **metrics):
        message = ChatMessage(role=role, content=[text], metrics=metrics)
        recorder.on_item(ConversationItemAddedEvent(item=message))

    say("user", "Szukam SUV-a", stopped_speaking_at=10.0)
    say("assistant", FILLER, started_speaking_at=11.0, e2e_latency=1.0)
    recorder.on_tools(FunctionToolsExecutedEvent(function_calls=[], function_call_outputs=[]))
    say("assistant", "Mam trzy auta", started_speaking_at=12.5)
    say("assistant", "Słucham")
    recorder.on_price_blocked()

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    marks = [(row.get("filler"), row.get("search")) for row in rows]
    assert marks == [(None, None), (True, None), (None, True), (None, None), (None, None)]
    assert [row.get("e2e_latency") for row in rows] == [None, 1.0, 2.5, None, None]
    assert rows[-1] == {"type": "price_blocked"}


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
    old = time.time() - days * 24 * 3600
    os.utime(path, (old, old))

    forget_old_texts(tmp_path)

    text = path.read_text(encoding="utf-8")
    assert ("Kia" in text) is kept
    assert json.loads(text.splitlines()[0])["e2e_latency"] == 1.0
