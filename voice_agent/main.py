"""Rozmowa próbna w terminalu: uv run python -m voice_agent.main console"""

import asyncio
import os
import signal
import sys
import threading
from datetime import datetime

from livekit.agents import AgentServer, AgentSession, JobContext, cli, inference

from app.cars import Car, Offer, format_price
from voice_agent.agent import DealerAgent
from voice_agent.config import (
    PROJECT_ROOT,
    ConfigError,
    Settings,
    load_database_url,
    load_settings,
)
from voice_agent.metrics import SessionRecorder, forget_old_texts
from voice_agent.services import build_llm, build_stt, build_tts
from voice_agent.speech import speak_numbers_naturally

SESSIONS_DIR = PROJECT_ROOT / "probe-results" / "sessions"

# Tylko ten komputer: próba nie wystawia portu w sieci domowej.
server = AgentServer(host="127.0.0.1")


def build_session(settings: Settings) -> AgentSession:
    return AgentSession(
        stt=build_stt(settings),
        llm=build_llm(settings),
        tts=build_tts(settings),
        vad=inference.VAD(),
        # Dwa pierwsze filtry są domyślne i własna lista by je wyłączyła.
        tts_text_transforms=["filter_markdown", "filter_emoji", speak_numbers_naturally],
        # Krótsza cisza niż 0,8 s dzieliła wypowiedzi na przecinku.
        turn_handling={
            "turn_detection": "vad",
            "endpointing": {"min_delay": 0.8},
            # Po „yyy” agent kończy zdanie. Domyślne 2 s ciszy brzmiały jak zawieszenie.
            "interruption": {"false_interruption_timeout": 1.0},
        },
    )


def print_cards(cars: list[Car]) -> None:
    """W terminalu wiersz z nazwą i ceną zastępuje karty."""
    print("\nKARTY:", " | ".join(f"{car.name}, {format_price(car.price_pln)}" for car in cars))


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    session = build_session(load_settings())
    path = SESSIONS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    forget_old_texts(SESSIONS_DIR)
    recorder = SessionRecorder(path, os.environ.get("PROBE_SAVE_TRANSCRIPT") != "0")
    recorder.attach(session)
    offer = Offer(load_database_url())
    offer.open()

    async def close_offer() -> None:
        await asyncio.to_thread(offer.close)

    ctx.add_shutdown_callback(close_offer)
    agent = DealerAgent(offer, print_cards, recorder.on_price_blocked)
    # Biblioteka domyślnie może nagrywać rozmowę, dlatego wyłączamy to wprost.
    await session.start(agent, room=ctx.room, record=False)


def forward_ctrl_c(args: threading.ExceptHookArgs) -> None:
    """Na Windows konsola LiveKit gubi pierwsze Ctrl+C w wątku klawiatury."""
    if issubclass(args.exc_type, KeyboardInterrupt):
        signal.raise_signal(signal.SIGINT)
    else:
        threading.__excepthook__(args)


if __name__ == "__main__":
    threading.excepthook = forward_ctrl_c
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        load_settings()
        load_database_url()
    except ConfigError as error:
        sys.exit(f"BŁĄD  Ustawienia: {error}")
    cli.run_app(server)
