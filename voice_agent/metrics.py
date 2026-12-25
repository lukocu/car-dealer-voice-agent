"""Zapis czasów, zużycia i tekstu rozmowy. Dźwięk nigdy nie jest zapisywany."""

import json
import math
import statistics
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from livekit.agents import (
    AgentFalseInterruptionEvent,
    AgentSession,
    CloseEvent,
    ConversationItemAddedEvent,
    ErrorEvent,
    FunctionToolsExecutedEvent,
)
from livekit.agents.llm import ChatMessage

from voice_agent.prompt import FILLER

TEXT_DAYS = 7
# Pola, z których można odczytać treść rozmowy.
TEXT_FIELDS = ("text", "calls")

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


def forget_old_texts(folder: Path) -> None:
    """Usuwa treść rozmów starszych niż 7 dni. Czasy zostają do porównań."""
    limit = time.time() - TEXT_DAYS * 24 * 3600
    for path in folder.glob("*.jsonl"):
        if path.stat().st_mtime > limit:
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        rows = [json.loads(line) for line in lines]
        if any(name in row for row in rows for name in TEXT_FIELDS):
            kept = [{k: v for k, v in row.items() if k not in TEXT_FIELDS} for row in rows]
            text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in kept)
            path.write_text(text, encoding="utf-8")


class SessionRecorder:
    """Dopisuje do pliku JSONL jeden wiersz na wypowiedź, a na końcu zużycie usług."""

    def __init__(self, path: Path, save_transcript: bool = False) -> None:
        self._path = path
        self._save_transcript = save_transcript
        self._after_tools = False
        self._user_stopped_at: float | None = None
        path.parent.mkdir(parents=True, exist_ok=True)

    def attach(self, session: AgentSession) -> None:
        session.on("conversation_item_added", self.on_item)
        session.on("function_tools_executed", self.on_tools)
        session.on("agent_false_interruption", self.on_unclear_interruption)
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
        if item.role == "user":
            self._user_stopped_at = item.metrics.get("stopped_speaking_at")
        if item.role == "assistant":
            # „filler” to „Już sprawdzam.”, a „search” to odpowiedź po sprawdzeniu oferty.
            if item.text_content == FILLER:
                row["filler"] = True
            elif self._after_tools:
                row["search"] = True
                started = item.metrics.get("started_speaking_at")
                # Biblioteka mierzy tylko pierwszą wypowiedź po pytaniu, więc tę liczymy sami.
                if "e2e_latency" not in row and started and self._user_stopped_at:
                    row["e2e_latency"] = started - self._user_stopped_at
        self._after_tools = False
        if self._save_transcript:
            row["text"] = item.text_content
        self._write(row)

    def on_tools(self, event: FunctionToolsExecutedEvent) -> None:
        self._after_tools = True
        if self._save_transcript:
            calls = [{"name": c.name, "arguments": c.arguments} for c in event.function_calls]
            self._write({"type": "tools", "calls": calls})

    def on_unclear_interruption(self, event: AgentFalseInterruptionEvent) -> None:
        self._write({"type": "unclear_interruption"})

    def on_price_blocked(self) -> None:
        self._write({"type": "price_blocked"})

    def on_error(self, event: ErrorEvent) -> None:
        self._write({"type": "error", "source": type(event.source).__name__})

    def _write(self, row: dict[str, Any]) -> None:
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
