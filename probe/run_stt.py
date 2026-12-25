"""Porównuje modele rozpoznawania: uv run python -m probe.run_stt --variant both"""

import argparse
import asyncio
import json
import sys
import wave
from pathlib import Path

from livekit import rtc
from livekit.agents import utils

from probe.check_services import transcribe
from probe.make_audio import QUALITIES, VOICES, audio_path, load_sentences
from probe.scoring import score
from voice_agent.config import PROJECT_ROOT, Settings, load_settings
from voice_agent.services import KEYTERMS, build_stt

RESULTS_DIR = PROJECT_ROOT / "probe-results"
CATEGORIES = {"phone": "numery", "date": "daty", "car": "auta"}
PARALLEL = 20
TIMEOUT_S = 30
ATTEMPTS = 2
THRESHOLD = 0.9


def read_wav(path: Path) -> rtc.AudioFrame:
    with wave.open(str(path)) as file:
        frames = file.getnframes()
        return rtc.AudioFrame(file.readframes(frames), file.getframerate(), 1, frames)


async def run_variant(settings: Settings, variant: str, keyterms: list[str]) -> list[dict]:
    slots = asyncio.Semaphore(PARALLEL)

    async def run_file(sentence: dict, voice: str, quality: str) -> dict:
        audio = read_wav(audio_path(sentence["id"], voice, quality))
        transcript, errors = None, []
        async with slots:
            while transcript is None and len(errors) < ATTEMPTS:
                try:
                    service = build_stt(settings, variant, keyterms)
                    transcript = await asyncio.wait_for(transcribe(service, audio), TIMEOUT_S)
                except Exception as error:
                    errors.append(type(error).__name__)
        correct = None
        if transcript is not None:
            correct = score(sentence["category"], transcript, sentence["expected"])
        return {
            **sentence,
            "voice": voice,
            "quality": quality,
            "transcript": transcript,
            "correct": correct,
            "connection_errors": errors,
        }

    return await asyncio.gather(
        *(
            run_file(sentence, voice, quality)
            for sentence in load_sentences()
            for voice in VOICES
            for quality in QUALITIES
        )
    )


def print_summary(name: str, results: list[dict]) -> None:
    passed = True
    for category, label in CATEGORIES.items():
        for quality in (*QUALITIES, "razem"):
            rows = [
                row
                for row in results
                if row["category"] == category
                and quality in (row["quality"], "razem")
                and row["correct"] is not None
            ]
            share = sum(row["correct"] for row in rows) / len(rows) if rows else 0
            print(f"{name:<20} {label:<8} {quality:<6} {len(rows):>4} {share:>7.1%}")
            if quality == "razem":
                passed = passed and share >= THRESHOLD
    errors = sum(len(row["connection_errors"]) for row in results)
    missing = sum(row["transcript"] is None for row in results)
    print(f"{name}: próg {THRESHOLD:.0%} {'spełniony' if passed else 'NIESPEŁNIONY'}, ", end="")
    print(f"błędy połączenia: {errors}, pliki bez wyniku: {missing}\n")


async def main(variants: list[str], use_keyterms: bool) -> int:
    settings = load_settings()
    suffix = "" if use_keyterms else "-no-keyterms"
    keyterms = KEYTERMS if use_keyterms else []
    async with utils.http_context.open():
        all_results = await asyncio.gather(
            *(run_variant(settings, variant, keyterms) for variant in variants)
        )
    print(f"{'model':<20} {'rodzaj':<8} {'dźwięk':<6} {'prób':>4} {'dobrze':>7}")
    for variant, results in zip(variants, all_results, strict=True):
        name = variant + suffix
        path = RESULTS_DIR / f"stt-{name}.json"
        path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print_summary(name, results)
    return int(any(row["transcript"] is None for results in all_results for row in results))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", choices=["nova", "flux", "both"], default="both")
    parser.add_argument("--no-keyterms", action="store_true", help="bez listy marek i modeli")
    arguments = parser.parse_args()
    chosen = ["nova", "flux"] if arguments.variant == "both" else [arguments.variant]
    sys.exit(asyncio.run(main(chosen, not arguments.no_keyterms)))
