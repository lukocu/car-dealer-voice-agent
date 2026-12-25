"""Tworzy dźwięk testowy: uv run python -m probe.make_audio"""

import asyncio
import json
import sys
from pathlib import Path

from livekit import rtc

from voice_agent.config import PROJECT_ROOT, Settings, load_settings
from voice_agent.services import build_tts

SENTENCES_FILE = Path(__file__).with_name("sentences.json")
AUDIO_DIR = PROJECT_ROOT / "probe-results" / "audio"
# Inne głosy niż głos agenta: jeden kobiecy i jeden męski.
VOICES = {"kore": "pl-PL-Chirp3-HD-Kore", "charon": "pl-PL-Chirp3-HD-Charon"}
QUALITIES = ("clean", "phone")
PARALLEL = 8
# Biały szum o stałej amplitudzie 0,05 pełnej skali, czyli około -31 dBFS.
NOISE = "anoisesrc=color=white:amplitude=0.05:sample_rate=8000:seed=1"
PHONE_FILTER = (
    "[0:a]aresample=8000[speech];"
    "[speech][1:a]amix=inputs=2:duration=first:normalize=0,"
    "highpass=f=300,lowpass=f=3400,aresample=16000[out]"
)


def load_sentences() -> list[dict]:
    return json.loads(SENTENCES_FILE.read_text(encoding="utf-8"))


def audio_path(sentence_id: str, voice: str, quality: str) -> Path:
    return AUDIO_DIR / f"{sentence_id}-{voice}-{quality}.wav"


async def make_clean(settings: Settings, text: str, voice: str, target: Path) -> None:
    async with build_tts(settings, VOICES[voice]) as service, service.stream() as stream:
        stream.push_text(text)
        stream.end_input()
        audio = rtc.combine_audio_frames([event.frame async for event in stream])
    # Zapis przez plik tymczasowy: przerwane uruchomienie nie zostawia uszkodzonego nagrania.
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(audio.to_wav_bytes())
    temporary.replace(target)


async def make_phone(source: Path, target: Path) -> None:
    temporary = target.with_suffix(".tmp")
    process = await asyncio.create_subprocess_exec(
        *("ffmpeg", "-y", "-loglevel", "error", "-i", source, "-f", "lavfi", "-i", NOISE),
        *("-filter_complex", PHONE_FILTER, "-map", "[out]", "-ac", "1", "-c:a", "pcm_s16le"),
        *("-f", "wav", temporary),
        stderr=asyncio.subprocess.PIPE,
    )
    _, errors = await process.communicate()
    if process.returncode:
        raise RuntimeError(f"ffmpeg: {errors.decode(errors='replace').strip()}")
    temporary.replace(target)


async def main() -> None:
    settings = load_settings()
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    slots = asyncio.Semaphore(PARALLEL)

    async def make(sentence: dict, voice: str) -> None:
        clean, phone = (audio_path(sentence["id"], voice, quality) for quality in QUALITIES)
        async with slots:
            if not clean.exists():
                await make_clean(settings, sentence["spoken"], voice, clean)
            if not phone.exists():
                await make_phone(clean, phone)

    sentences = load_sentences()
    async with asyncio.TaskGroup() as group:
        for sentence in sentences:
            for voice in VOICES:
                group.create_task(make(sentence, voice))

    expected = [
        audio_path(sentence["id"], voice, quality)
        for sentence in sentences
        for voice in VOICES
        for quality in QUALITIES
    ]
    print(f"Gotowe pliki: {sum(path.exists() for path in expected)} z {len(expected)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
