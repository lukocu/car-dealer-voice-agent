"""Zapis czasów odpowiedzi i zużycia. Dźwięk nigdy nie jest zapisywany."""

import json
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from livekit.agents import AgentSession, CloseEvent, ConversationItemAddedEvent, ErrorEvent
from livekit.agents.llm import ChatMessage

METRIC_NAMES = (
    "e2e_latency",
    "llm_node_ttft",
    "tts_node_ttfb",
    "transcription_delay",
    "end_of_turn_delay",
)


@dataclass(frozen=True)
class Summary:
    count: int
    median: float | None
    p95: float | None


def summarize(values: Sequence[float]) -> Summary:
    """Mediana i 95. percentyl metodą najbliższej rangi."""
    if not values:
        return Summary(count=0, median=None, p95=None)
    ordered = sorted(values)
    return Summary(
        count=len(ordered),
        median=statistics.median(ordered),
        p95=ordered[math.ceil(0.95 * len(ordered)) - 1],
    )


class SessionRecorder:
    """Dopisuje do pliku JSONL jeden wiersz na wypowiedź, a na końcu zużycie usług."""

    def __init__(self, path: Path, save_transcript: bool = False) -> None:
        self._path = path
        self._save_transcript = save_transcript
        path.parent.mkdir(parents=True, exist_ok=True)

    def attach(self, session: AgentSession) -> None:
        session.on("conversation_item_added", self.on_item)
        session.on("error", self.on_error)

        def on_close(event: CloseEvent) -> None:
            usage = [item.model_dump() for item in session.usage.model_usage]
            self._write({"type": "usage", "reason": event.reason.value, "models": usage})

        session.on("close", on_close)

    def on_item(self, event: ConversationItemAddedEvent) -> None:
        item = event.item
        if not isinstance(item, ChatMessage):
            return
        row: dict[str, Any] = {
            "type": "message",
            "role": item.role,
            "interrupted": item.interrupted,
            **{name: item.metrics[name] for name in METRIC_NAMES if name in item.metrics},
        }
        if self._save_transcript:
            row["text"] = item.text_content
        self._write(row)

    def on_error(self, event: ErrorEvent) -> None:
        self._write({"type": "error", "source": type(event.source).__name__})

    def _write(self, row: dict[str, Any]) -> None:
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
