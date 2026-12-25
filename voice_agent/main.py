"""Rozmowa próbna w terminalu: uv run python -m voice_agent.main console"""

import os
import signal
import sys
import threading
from datetime import datetime
from typing import get_args

from livekit.agents import AgentServer, AgentSession, JobContext, cli, inference

from voice_agent.agent import DealerAgent
from voice_agent.config import PROJECT_ROOT, ConfigError, Settings, load_settings
from voice_agent.metrics import SessionRecorder
from voice_agent.services import SttVariant, build_llm, build_stt, build_tts
from voice_agent.speech import speak_phone_naturally

SESSIONS_DIR = PROJECT_ROOT / "probe-results" / "sessions"

# Tylko ten komputer: próba nie wystawia portu w sieci domowej.
server = AgentServer(host="127.0.0.1")


def stt_variant() -> SttVariant:
    variant = os.environ.get("STT_VARIANT", "nova")
    if variant not in get_args(SttVariant):
        raise ConfigError(f"STT_VARIANT może mieć wartość: {', '.join(get_args(SttVariant))}")
    return variant


def build_session(settings: Settings, variant: SttVariant) -> AgentSession:
    return AgentSession(
        stt=build_stt(settings, variant),
        llm=build_llm(settings),
        tts=build_tts(settings),
        vad=inference.VAD(),
        # Dwa pierwsze filtry są domyślne i własna lista by je wyłączyła.
        tts_text_transforms=["filter_markdown", "filter_emoji", speak_phone_naturally],
        # Flux sam wykrywa koniec wypowiedzi. Przy Nova-3 decyduje cisza.
        # Krótsza cisza niż 0,8 s dzieliła wypowiedzi na przecinku.
        turn_handling={
            "turn_detection": "stt" if variant == "flux" else "vad",
            "endpointing": {"min_delay": 0.8},
        },
    )


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    variant = stt_variant()
    session = build_session(load_settings(), variant)
    path = SESSIONS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{variant}.jsonl"
    SessionRecorder(path, os.environ.get("PROBE_SAVE_TRANSCRIPT") == "1").attach(session)
    # Biblioteka domyślnie może nagrywać rozmowę, dlatego wyłączamy to wprost.
    await session.start(DealerAgent(), room=ctx.room, record=False)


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
        stt_variant()
    except ConfigError as error:
        sys.exit(f"BŁĄD  Ustawienia: {error}")
    cli.run_app(server)
