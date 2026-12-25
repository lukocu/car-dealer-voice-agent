import json

from livekit.agents import ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage

from voice_agent.metrics import SessionRecorder, Summary, summarize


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
