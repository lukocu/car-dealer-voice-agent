"""Zapis czasów, zużycia i tekstu rozmowy. Dźwięk nigdy nie jest zapisywany."""

import json
import math
import statistics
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

from voice_agent.prompt import FILLER, WAIT
from voice_agent.term_gate import Reason

BOOKING_TOOLS = frozenset({"find_drive_times", "check_drive", "save_drive"})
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
        self._after_tools = ""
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
            # „filler” to „Już sprawdzam.”, „search” to odpowiedź po sprawdzeniu oferty, a
            # „booking” po narzędziu umawiania.
            if item.text_content in (FILLER, WAIT):
                row["filler"] = True
            elif self._after_tools:
                row[self._after_tools] = True
                started = item.metrics.get("started_speaking_at")
                # Biblioteka mierzy tylko pierwszą wypowiedź po pytaniu, więc tę liczymy sami.
                if "e2e_latency" not in row and started and self._user_stopped_at:
                    row["e2e_latency"] = started - self._user_stopped_at
        self._after_tools = ""
        if self._save_transcript:
            row["text"] = item.text_content
        self._write(row)

    def on_tools(self, event: FunctionToolsExecutedEvent) -> None:
        booked = any(call.name in BOOKING_TOOLS for call in event.function_calls)
        self._after_tools = "booking" if booked else "search"
        if self._save_transcript:
            calls = [{"name": c.name, "arguments": c.arguments} for c in event.function_calls]
            self._write({"type": "tools", "calls": calls})

    def on_unclear_interruption(self, event: AgentFalseInterruptionEvent) -> None:
        self._write({"type": "unclear_interruption"})

    def on_price_blocked(self) -> None:
        self._write({"type": "price_blocked"})

    def on_term_blocked(self) -> None:
        self._write({"type": "term_blocked"})

    def on_term_stopped(self, reason: Reason) -> None:
        """Bramka poprawiła lub zatrzymała termin od modelu. Sam powód, bez słów klienta."""
        self._write({"type": "gate_stopped", "gate": "client_term", "reason": reason.value})

    def on_ready_answer(self, kind: str) -> None:
        """Program odpowiedział zamiast modelu. Sam rodzaj sprawy, bez słów klienta."""
        self._write({"type": "ready_answer", "kind": kind})

    def on_no_reply(self) -> None:
        """Model nie odpowiedział i klient usłyszał zdanie o awarii."""
        self._write({"type": "no_reply"})

    def on_error(self, event: ErrorEvent) -> None:
        self._write({"type": "error", "source": type(event.source).__name__})

    def _write(self, row: dict[str, Any]) -> None:
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
