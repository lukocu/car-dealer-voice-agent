"""Sprawdza prawdziwe usługi: uv run python -m probe.check_services"""

import asyncio
import sys
from collections.abc import Awaitable

from livekit import rtc
from livekit.agents import llm, stt, tts, utils

from voice_agent.config import ConfigError, Settings, load_settings
from voice_agent.services import (
    LLM_MODEL,
    build_eleven_stt,
    build_eleven_tts,
    build_llm,
    build_stt,
    build_tts,
)

SENTENCE = "Dzień dobry, szukam Škody Superb do osiemdziesięciu tysięcy złotych."
# Słowa, które muszą być w zapisie, aby uznać, że model zrozumiał polskie zdanie.
EXPECTED_WORDS = ("dzień dobry", "szukam", "superb")
TIMEOUT_S = 20
FRAME_MS = 50
# Cisza na końcu pozwala usłudze zamknąć wypowiedź i oddać ostatnie słowa.
TRAILING_SILENCE_S = 2

# USD za 1 mln tokenów (wejście, wyjście). Odczytane ręcznie 2026-12-25 z
# https://cloud.google.com/vertex-ai/generative-ai/pricing
LLM_PRICE_GLOBAL = (0.30, 2.50)
LLM_PRICE_REGIONAL = (0.33, 2.75)


async def speak(service: tts.TTS) -> rtc.AudioFrame:
    """Czyta zdanie strumieniowo, tak jak zrobi to agent."""
    async with service, service.stream() as stream:
        stream.push_text(SENTENCE)
        stream.end_input()
        audio = rtc.combine_audio_frames([event.frame async for event in stream])
    if audio.duration < 1:
        raise RuntimeError("głos zwrócił za krótkie nagranie")
    return audio


async def transcribe(service: stt.STT, audio: rtc.AudioFrame) -> str:
    """Wysyła dźwięk w tempie rozmowy, tak jak zrobi to agent."""
    chunk = audio.sample_rate * FRAME_MS // 1000
    silence = bytes(audio.sample_rate * TRAILING_SILENCE_S * 2)
    pcm = audio.data.tobytes() + silence
    parts: list[str] = []

    async with service, service.stream() as stream:

        async def send() -> None:
            for start in range(0, len(pcm) - chunk * 2 + 1, chunk * 2):
                data = pcm[start : start + chunk * 2]
                stream.push_frame(rtc.AudioFrame(data, audio.sample_rate, 1, chunk))
                await asyncio.sleep(FRAME_MS / 1000)
            stream.end_input()

        sender = asyncio.create_task(send())
        try:
            async for event in stream:
                if event.type == stt.SpeechEventType.FINAL_TRANSCRIPT and event.alternatives:
                    parts.append(event.alternatives[0].text)
        finally:
            await utils.aio.cancel_and_wait(sender)
    return " ".join(parts).strip()


async def check_stt(service: stt.STT, audio: rtc.AudioFrame) -> str:
    text = await transcribe(service, audio)
    missing = [word for word in EXPECTED_WORDS if word not in text.lower()]
    if missing:
        raise RuntimeError(f"w zapisie „{text}” brakuje: {', '.join(missing)}")
    return text


async def check_llm(settings: Settings) -> str:
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Przywitaj klienta salonu aut jednym polskim zdaniem.")
    async with build_llm(settings) as model, model.chat(chat_ctx=chat) as stream:
        reply = (await stream.collect()).text.strip()
    if not reply:
        raise RuntimeError("model zwrócił pustą odpowiedź")
    price = LLM_PRICE_GLOBAL if settings.google_cloud_location == "global" else LLM_PRICE_REGIONAL
    return (
        f"{reply}\n       region: {settings.google_cloud_location}, "
        f"cena za 1 mln tokenów: {price[0]:.2f} / {price[1]:.2f} USD (cennik z 2026-12-25)"
    )


async def report[T](name: str, check: Awaitable[T]) -> T | None:
    """Wypisuje wynik. Zwraca None, gdy usługa zawiodła."""
    try:
        result = await asyncio.wait_for(check, TIMEOUT_S)
    except TimeoutError:
        print(f"BŁĄD  {name}: brak odpowiedzi przez {TIMEOUT_S} s, uruchom sprawdzenie ponownie")
        return None
    except Exception as error:
        print(f"BŁĄD  {name}: {type(error).__name__}: {error}")
        return None
    detail = f"{result.duration:.1f} s mowy" if isinstance(result, rtc.AudioFrame) else result
    print(f"OK    {name}: {detail}")
    return result


async def main(settings: Settings) -> int:
    async with utils.http_context.open():
        audio, reply = await asyncio.gather(
            report("Głos Google", speak(build_tts(settings))),
            report(f"Model {LLM_MODEL}", check_llm(settings)),
        )
        if audio is None:
            print("BŁĄD  Deepgram: nie sprawdzono, bo brakuje dźwięku z głosu Google")
            return 1
        checks = [report("Deepgram Nova-3", check_stt(build_stt(settings), audio))]
        if settings.elevenlabs_api_key:
            checks += [
                report("Głos ElevenLabs", speak(build_eleven_tts(settings))),
                report("Słuch ElevenLabs", check_stt(build_eleven_stt(settings), audio)),
            ]
        results = await asyncio.gather(*checks)
    return 0 if reply and all(results) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        loaded = load_settings()
    except ConfigError as error:
        print(f"BŁĄD  Ustawienia: {error}")
        sys.exit(1)
    sys.exit(asyncio.run(main(loaded)))
