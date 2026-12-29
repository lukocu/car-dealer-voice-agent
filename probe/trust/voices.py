"""Porównanie głosu agenta z Eleven v4 Turbo: nagrania, czas i koszt.

Próbki głosów do wyboru: uv run python -m probe.trust.voices probki
Nagrania i pomiary:      uv run python -m probe.trust.voices pary --glos <identyfikator>
Próba bez ElevenLabs:    uv run python -m probe.trust.voices proba

ElevenLabs działa tylko na darmowym koncie. Nagrania zostają w `probe-results/trust/`.
"""

import argparse
import asyncio
import base64
import json
import secrets
import subprocess
import sys
import wave
from array import array
from collections import Counter
from collections.abc import AsyncIterator, Callable, Iterable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from time import perf_counter
from typing import Any, Protocol

import requests
import websockets
from google.api_core.exceptions import GoogleAPICallError
from google.cloud import texttospeech

from probe.summarize import TTS_PER_MILLION_CHARACTERS
from probe.trust.budget import Budget, append_row, read_rows
from probe.trust.rules import (
    LEAST_VOICE_WINS,
    MONTHLY_MODEL_USD,
    MONTHLY_SPEECH_USD,
    VOICE_PAIRS,
    voice_recommended,
)
from probe.trust.run import LEDGER, RESULTS_DIR
from voice_agent.config import ConfigError, load_settings, require
from voice_agent.services import AGENT_VOICE, build_tts
from voice_agent.speech import to_speech

SENTENCES = Path(__file__).with_name("voice_sentences.json")
VOICES_DIR = RESULTS_DIR / "glosy"
REHEARSAL_DIR = RESULTS_DIR / "glosy-proba"
REHEARSAL_VOICE = "pl-PL-Chirp3-HD-Kore"

GOOGLE, ELEVEN = "google", "elevenlabs"
ELEVEN_MODEL = "eleven_v4_turbo"
ELEVEN_API = "https://api.elevenlabs.io"
ELEVEN_STREAM = (
    "wss://api.elevenlabs.io/v1/text-to-dialogue/stream-input"
    f"?model_id={ELEVEN_MODEL}&output_format=pcm_24000&language_code=pl"
)
# Sprawdzone 2026-12-29: https://elevenlabs.io/pricing/api
ELEVEN_PER_THOUSAND_CHARACTERS = 0.04
MOST_CHARACTERS = 8000
# Z tych samych prób głosem co 8,91 USD: 18,94 - 8,91 USD za głos przy 30 USD za milion znaków.
MONTHLY_CHARACTERS = 334_000

SAMPLE_RATE = 24_000
REPEATS = 3
SAMPLES = 3
TIMEOUT_S = 30
LOUDNESS_LUFS = -23.0
HIGHEST_PEAK_DB = -1.0
# Cichszy początek nagrania klient odbiera jako ciszę (około -46 dBFS).
SILENCE = 160


class VoiceProblem(Exception):
    """Komunikat nigdy nie zawiera klucza ani odpowiedzi usługi."""


@dataclass(frozen=True)
class Sentence:
    id: str
    kind: str
    spoken: str


def load_sentences() -> list[Sentence]:
    rows = json.loads(SENTENCES.read_text(encoding="utf-8"))["pary"]
    return [Sentence(row["id"], row["rodzaj"], to_speech(row["text"])) for row in rows]


def sample_text() -> str:
    return to_speech(json.loads(SENTENCES.read_text(encoding="utf-8"))["wybor"])


# --- Usługi głosu ---


class Voice(Protocol):
    service: str
    name: str

    def ready(self) -> Any:
        """Otwarte połączenie, które na tekst odpowiada kawałkami dźwięku."""


class GoogleVoice:
    """Ten sam głos i strumień, którego używa agent."""

    def __init__(self, name: str = AGENT_VOICE, service: str = GOOGLE) -> None:
        self.service = service
        self.name = name
        self._client = build_tts(load_settings(), name)._ensure_client()
        self._budget = Budget(LEDGER)

    @asynccontextmanager
    async def ready(self) -> AsyncIterator[Callable[[str], AsyncIterator[bytes]]]:
        yield self._speak

    async def _speak(self, text: str) -> AsyncIterator[bytes]:
        usd = len(text) * TTS_PER_MILLION_CHARACTERS / 1_000_000
        if self._budget.reserve(usd, ("glos", self.name)) is None:
            raise VoiceProblem("Limit wydatków na raport jest wyczerpany.")
        config = texttospeech.StreamingSynthesizeConfig(
            voice=texttospeech.VoiceSelectionParams(language_code="pl-PL", name=self.name),
            streaming_audio_config=texttospeech.StreamingAudioConfig(
                audio_encoding=texttospeech.AudioEncoding.PCM, sample_rate_hertz=SAMPLE_RATE
            ),
        )

        async def request() -> AsyncIterator[texttospeech.StreamingSynthesizeRequest]:
            yield texttospeech.StreamingSynthesizeRequest(streaming_config=config)
            yield texttospeech.StreamingSynthesizeRequest(
                input=texttospeech.StreamingSynthesisInput(text=text)
            )

        try:
            stream = await self._client.streaming_synthesize(request(), timeout=TIMEOUT_S)
            async for answer in stream:
                yield answer.audio_content
        except GoogleAPICallError as problem:
            raise VoiceProblem(f"Google: {type(problem).__name__}") from None


class CharacterLimit:
    """Wszystkie znaki wysłane do ElevenLabs. Zapis powstaje przed wysłaniem."""

    def __init__(self, path: Path, limit: int = MOST_CHARACTERS) -> None:
        self._path = path
        self._limit = limit

    def used(self) -> int:
        return sum(row["znaki"] for row in read_rows(self._path))

    def left(self) -> int:
        return self._limit - self.used()

    def take(self, characters: int) -> None:
        if characters > self.left():
            raise VoiceProblem(f"Limit {self._limit} znaków ElevenLabs jest wyczerpany.")
        append_row(self._path, {"znaki": characters})


class ElevenVoice:
    def __init__(self, key: str, name: str, limit: CharacterLimit, url: str = ELEVEN_STREAM):
        self.service = ELEVEN
        self.name = name
        self._key = key
        self._limit = limit
        self._url = url

    @asynccontextmanager
    async def ready(self) -> AsyncIterator[Callable[[str], AsyncIterator[bytes]]]:
        """Połączenie jest gotowe przed pomiarem, tak jak rozgrzany klient Google."""
        try:
            async with websockets.connect(
                self._url, additional_headers={"xi-api-key": self._key}, open_timeout=TIMEOUT_S
            ) as socket:
                await socket.send(json.dumps({"voices": [self.name]}))

                async def speak(text: str) -> AsyncIterator[bytes]:
                    self._limit.take(len(text))
                    line = {"text": text, "voice_id": self.name}
                    await socket.send(json.dumps({"inputs": [line]}))
                    await socket.send(json.dumps({"close_socket": True}))
                    async for message in socket:
                        answer = json.loads(message)
                        if answer.get("error"):
                            raise VoiceProblem(f"ElevenLabs: {safe_code(answer['error'])}")
                        if answer.get("audio"):
                            yield base64.b64decode(answer["audio"])
                        if answer.get("is_final"):
                            return
                    raise VoiceProblem("ElevenLabs: połączenie urwane przed końcem nagrania")

                yield speak
        except (websockets.WebSocketException, OSError) as problem:
            raise VoiceProblem(f"ElevenLabs: {type(problem).__name__}") from None


def safe_code(code: object) -> str:
    """Kod błędu to krótka nazwa. Wszystko inne mogłoby zawierać cudze dane."""
    text = str(code)
    return text if text.replace("_", "").isalpha() and len(text) <= 60 else "błąd usługi"


def eleven_get(key: str, path: str, **query: str) -> dict[str, Any]:
    try:
        answer = requests.get(
            f"{ELEVEN_API}{path}", headers={"xi-api-key": key}, params=query, timeout=TIMEOUT_S
        )
    except requests.RequestException as problem:
        raise VoiceProblem(f"ElevenLabs: {type(problem).__name__}") from None
    if answer.status_code != 200:
        raise VoiceProblem(f"ElevenLabs: odpowiedź {answer.status_code} dla {path}")
    return answer.json()


def check_account(account: dict[str, Any], characters: int) -> int:
    """Zwraca wolny limit. Na płatnym koncie test mógłby kosztować, więc nie rusza."""
    if account["tier"] != "free":
        raise VoiceProblem("To konto ElevenLabs nie jest darmowe, więc test nie rusza.")
    left = account["character_limit"] - account["character_count"]
    if left < characters:
        raise VoiceProblem(f"Darmowy limit to jeszcze {left}, a potrzeba {characters}.")
    return left


def pick_voices(voices: Iterable[dict[str, Any]], count: int = SAMPLES) -> list[dict[str, str]]:
    """Kobiece głosy z darmowego planu, jak obecny. Najpierw sprawdzone po polsku."""

    def rank(voice: dict[str, Any]) -> tuple[bool, bool, str]:
        languages = [one.get("language") for one in voice.get("verified_languages") or []]
        labels = voice.get("labels") or {}
        return "pl" not in languages, labels.get("gender") != "female", voice["name"]

    free = [voice for voice in voices if voice.get("category") == "premade"]
    best = sorted(free, key=rank)[:count]
    return [{"id": voice["voice_id"], "nazwa": voice["name"]} for voice in best]


# --- Dźwięk ---


def write_wav(path: Path, pcm: bytes) -> None:
    """Bez opisów w pliku, które mogłyby zdradzić usługę."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with wave.open(str(temporary), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(pcm)
    temporary.replace(path)


def read_wav(path: Path) -> array:
    with wave.open(str(path), "rb") as file:
        if (file.getnchannels(), file.getsampwidth(), file.getframerate()) != (1, 2, SAMPLE_RATE):
            raise VoiceProblem(f"Zły format nagrania {path.name}.")
        return array("h", file.readframes(file.getnframes()))


def silence_before(pcm: bytes) -> float:
    samples = array("h", pcm)
    quiet = next((i for i, one in enumerate(samples) if abs(one) > SILENCE), len(samples))
    return quiet / SAMPLE_RATE


@dataclass(frozen=True)
class Loudness:
    lufs: float
    peak_db: float


def measure(path: Path) -> Loudness:
    done = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path)]
        + ["-af", "loudnorm=print_format=json", "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    report = json.loads(done.stderr[done.stderr.rindex("{") : done.stderr.rindex("}") + 1])
    return Loudness(float(report["input_i"]), float(report["input_tp"]))


def common_loudness(pair: Sequence[Loudness]) -> float:
    """Oba nagrania są tak samo głośne i żadne nie jest przesterowane."""
    return min(LOUDNESS_LUFS, *(one.lufs + HIGHEST_PEAK_DB - one.peak_db for one in pair))


def louder(samples: array, decibels: float) -> bytes:
    gain = 10 ** (decibels / 20)
    return array("h", (max(-32768, min(32767, round(one * gain))) for one in samples)).tobytes()


# --- Pomiary ---


def order(services: Sequence[str], sentence: int, repeat: int) -> list[str]:
    """Na przemian, żeby chwilowe obciążenie łącza nie trafiało zawsze w tę samą usługę."""
    first = (sentence + repeat) % 2
    return [*services[first:], *services[:first]]


async def say(voice: Voice, text: str) -> tuple[bytes, float, float]:
    """Dźwięk, czas do pierwszego kawałka i czas do końca."""
    async with asyncio.timeout(TIMEOUT_S), voice.ready() as speak:
        started, first, pcm = perf_counter(), None, bytearray()
        async for part in speak(text):
            if part and first is None:
                first = perf_counter() - started
            pcm += part
        if first is None:
            raise VoiceProblem(f"{voice.service}: puste nagranie")
        return bytes(pcm), first, perf_counter() - started


def raw_path(folder: Path, sentence: str, service: str) -> Path:
    return folder / "surowe" / f"{sentence}-{service}.wav"


async def record(folder: Path, voices: Sequence[Voice], sentences: Sequence[Sentence]) -> None:
    """Po przerwaniu wraca do pierwszego brakującego pomiaru."""
    path = folder / "pomiary.jsonl"
    rows = read_rows(path)
    chosen = {voice.service: voice for voice in voices}
    if any(chosen.get(row["usluga"]) is None for row in rows) or any(
        row["glos"] != chosen[row["usluga"]].name for row in rows
    ):
        raise VoiceProblem("W tym folderze są pomiary innego głosu.")
    done = {(row["zdanie"], row["usluga"], row["pomiar"]) for row in rows}
    for voice in voices:
        if any((one.id, voice.service, 1) not in done for one in sentences):
            # Pierwsze połączenie jest zawsze wolniejsze, więc go nie liczymy.
            await say(voice, "Dzień dobry.")
    for repeat in range(1, REPEATS + 1):
        for number, sentence in enumerate(sentences):
            for service in order(list(chosen), number, repeat):
                if (sentence.id, service, repeat) in done:
                    continue
                pcm, first, whole = await say(chosen[service], sentence.spoken)
                if repeat == 1:
                    write_wav(raw_path(folder, sentence.id, service), pcm)
                row = {
                    "zdanie": sentence.id,
                    "usluga": service,
                    "glos": chosen[service].name,
                    "pomiar": repeat,
                    "pierwszy_s": round(first, 4),
                    "cisza_s": round(silence_before(pcm), 4),
                    "calosc_s": round(whole, 4),
                    "nagranie_s": round(len(pcm) / 2 / SAMPLE_RATE, 3),
                    "znaki": len(sentence.spoken),
                }
                append_row(path, row)


# --- Pary do odsłuchu ---


def draw_key(sentences: Sequence[str], services: Sequence[str]) -> list[dict[str, str]]:
    """Losowa kolejność zdań. Każda usługa jest po stronie A w połowie par."""
    rng = secrets.SystemRandom()
    sides = [index % 2 for index in range(len(sentences))]
    rng.shuffle(sides)
    mixed = list(zip(rng.sample(sentences, len(sentences)), sides, strict=True))
    return [{"zdanie": one, "A": services[side], "B": services[1 - side]} for one, side in mixed]


def make_pairs(
    folder: Path,
    sentences: Sequence[Sentence],
    services: Sequence[str],
    loudness: Callable[[Path], Loudness] = measure,
) -> list[dict[str, str]]:
    """Gotowego losowania nie zmienia, bo odpowiedzi dotyczą właśnie jego."""
    path = folder / "klucz.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    key = draw_key([one.id for one in sentences], services)
    for number, pair in enumerate(key, start=1):
        sources = {side: raw_path(folder, pair["zdanie"], pair[side]) for side in "AB"}
        found = {side: loudness(source) for side, source in sources.items()}
        target = common_loudness(list(found.values()))
        for side, source in sources.items():
            pcm = louder(read_wav(source), target - found[side].lufs)
            write_wav(pair_path(folder, number, side), pcm)
    path.write_text(json.dumps(key, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return key


def pair_path(folder: Path, number: int, side: str) -> Path:
    return folder / "pary" / f"{number:02}-{side}.wav"


def check_pairs(folder: Path, loudness: Callable[[Path], Loudness] = measure) -> float:
    """Największa różnica głośności w parze. Zły format zgłasza `read_wav`."""
    worst = 0.0
    for number in range(1, VOICE_PAIRS + 1):
        both = [pair_path(folder, number, side) for side in "AB"]
        for path in both:
            read_wav(path)
        first, second = (loudness(path).lufs for path in both)
        worst = max(worst, abs(first - second))
    return worst


# --- Wynik ---


def last_answers(folder: Path) -> dict[int, dict[str, Any]]:
    """Klient strony może zmienić zdanie, więc liczy się ostatnia odpowiedź."""
    return {row["para"]: row for row in read_rows(folder / "odpowiedzi.jsonl")}


def monthly_costs() -> dict[str, float]:
    """Cały rachunek przy 500 minutach. Głos Google mieści się w darmowym limicie."""
    rest = MONTHLY_SPEECH_USD + MONTHLY_MODEL_USD
    eleven = MONTHLY_CHARACTERS / 1000 * ELEVEN_PER_THOUSAND_CHARACTERS
    return {GOOGLE: round(rest, 2), ELEVEN: round(rest + eleven, 2)}


def pairs_result(folder: Path) -> dict[str, Any] | None:
    """None, dopóki brakuje pomiaru albo oceny którejś pary."""
    rows, path = read_rows(folder / "pomiary.jsonl"), folder / "klucz.json"
    if not path.exists() or len(rows) != 2 * REPEATS * VOICE_PAIRS:
        return None
    key = json.loads(path.read_text(encoding="utf-8"))
    answers = last_answers(folder)
    if len(key) != VOICE_PAIRS or set(answers) != set(range(1, VOICE_PAIRS + 1)):
        return None
    chosen = Counter(
        key[number - 1].get(row["wybor"], "bez_roznicy") for number, row in answers.items()
    )
    wrong = Counter(key[number - 1][side] for number, row in answers.items() for side in row["zle"])
    return {
        "wygrane": {name: chosen[name] for name in (GOOGLE, ELEVEN, "bez_roznicy")},
        "bledy_wymowy": {name: wrong[name] for name in (GOOGLE, ELEVEN)},
        "pomiary_na_usluge": len(rows) // 2,
        "pierwszy_fragment_s": {
            name: middle(rows, name, "pierwszy_s") for name in (GOOGLE, ELEVEN)
        },
        "cisza_na_poczatku_s": {name: middle(rows, name, "cisza_s") for name in (GOOGLE, ELEVEN)},
    }


def middle(rows: Iterable[dict[str, Any]], service: str, field: str) -> float:
    return round(median(row[field] for row in rows if row["usluga"] == service), 3)


def voice_results(folder: Path = VOICES_DIR) -> dict[str, Any]:
    """Część `results.json` o głosie. Koszt jest znany także przed odsłuchem."""
    costs = monthly_costs()
    pairs = pairs_result(folder)
    wins = pairs["wygrane"][ELEVEN] if pairs else VOICE_PAIRS
    return {
        "glosy": {GOOGLE: AGENT_VOICE, ELEVEN: ELEVEN_MODEL},
        "pary": VOICE_PAIRS,
        "potrzebne_wygrane": LEAST_VOICE_WINS,
        "znaki_miesiecznie": MONTHLY_CHARACTERS,
        "miesiac_usd": costs,
        # Przed odsłuchem: czy wygrana we wszystkich parach w ogóle wystarczyłaby.
        "zalecany": voice_recommended(wins, VOICE_PAIRS, costs[ELEVEN]),
        "odsluch": pairs,
    }


# --- Polecenia ---


def load_key() -> str:
    return require(None, "ELEVENLABS_API_KEY")["ELEVENLABS_API_KEY"]


async def make_samples() -> None:
    key, limit = load_key(), CharacterLimit(VOICES_DIR / "znaki.jsonl")
    text = sample_text()
    check_account(eleven_get(key, "/v1/user/subscription"), SAMPLES * len(text))
    voices = eleven_get(key, "/v2/voices", category="premade", page_size="100")["voices"]
    for number, voice in enumerate(pick_voices(voices), start=1):
        pcm, _, _ = await say(ElevenVoice(key, voice["id"], limit), text)
        path = VOICES_DIR / "probki" / f"{number}-{voice['nazwa'].split(' ')[0]}.wav"
        write_wav(path, pcm)
        print(f"{number}. {voice['nazwa']}: {voice['id']} -> {path}")
    print(f"Zużyte znaki ElevenLabs: {limit.used()} z {MOST_CHARACTERS}")


async def make_all(folder: Path, other: Voice) -> None:
    sentences, voices = load_sentences(), (GoogleVoice(), other)
    await record(folder, voices, sentences)
    make_pairs(folder, sentences, [voice.service for voice in voices])
    print(f"Par: {VOICE_PAIRS}, największa różnica głośności {check_pairs(folder):.2f} LU")
    rows = read_rows(folder / "pomiary.jsonl")
    for voice in voices:
        first = middle(rows, voice.service, "pierwszy_s")
        silence = middle(rows, voice.service, "cisza_s")
        print(f"  {voice.service}: pierwszy dźwięk po {first:.3f} s, potem cisza {silence:.3f} s")


async def compare_voices(name: str) -> None:
    key, limit = load_key(), CharacterLimit(VOICES_DIR / "znaki.jsonl")
    done = {
        (row["zdanie"], row["pomiar"])
        for row in read_rows(VOICES_DIR / "pomiary.jsonl")
        if row["usluga"] == ELEVEN
    }
    needed = sum(
        len(one.spoken)
        for one in load_sentences()
        for repeat in range(1, REPEATS + 1)
        if (one.id, repeat) not in done
    )
    if needed > limit.left():
        raise VoiceProblem(f"Potrzeba {needed} znaków, a zostało {limit.left()}.")
    if needed:
        check_account(eleven_get(key, "/v1/user/subscription"), needed)
    await make_all(VOICES_DIR, ElevenVoice(key, name, limit))
    print(f"Zużyte znaki ElevenLabs: {limit.used()} z {MOST_CHARACTERS}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("probki")
    commands.add_parser("proba")
    commands.add_parser("pary").add_argument("--glos", required=True)
    chosen = parser.parse_args()
    if chosen.command == "probki":
        asyncio.run(make_samples())
    elif chosen.command == "pary":
        asyncio.run(compare_voices(chosen.glos))
    else:
        asyncio.run(rehearse())


async def rehearse() -> None:
    """Drugi głos Google zamiast ElevenLabs. Sprawdza nagrania i stronę odsłuchu."""
    await make_all(REHEARSAL_DIR, GoogleVoice(REHEARSAL_VOICE, service="drugi"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (VoiceProblem, ConfigError) as error:
        sys.exit(f"BŁĄD  {error}")
