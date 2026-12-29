"""Porównanie głosów bez sieci: limit znaków, losowanie, głośność i strona odsłuchu."""

import asyncio
import base64
import json
import math
import re
from array import array
from contextlib import asynccontextmanager

import pytest
import websockets
from fastapi.testclient import TestClient

from probe.trust import voices
from probe.trust.budget import append_row, read_rows
from probe.trust.listen import make_app
from probe.trust.rules import LEAST_VOICE_WINS, VOICE_PAIRS
from probe.trust.voices import (
    ELEVEN,
    GOOGLE,
    MOST_CHARACTERS,
    REPEATS,
    SAMPLE_RATE,
    CharacterLimit,
    ElevenVoice,
    Loudness,
    VoiceProblem,
    check_account,
    check_pairs,
    common_loudness,
    draw_key,
    load_sentences,
    make_pairs,
    order,
    pair_path,
    pick_voices,
    read_wav,
    record,
    sample_text,
    silence_before,
    voice_results,
    write_wav,
)

SENTENCES = load_sentences()
IDS = [one.id for one in SENTENCES]
KEY = "sk_bardzo_tajny_klucz"
FREE = {"tier": "free", "character_limit": 10_000, "character_count": 1_000}


def tone(amplitude, seconds=0.02):
    count = int(seconds * SAMPLE_RATE)
    return array("h", (round(amplitude * math.sin(i / 8)) for i in range(count))).tobytes()


def loudness(path):
    """Szczyt nagrania zamiast ffmpeg, żeby test działał wszędzie."""
    peak = 20 * math.log10(max(map(abs, read_wav(path))) / 32768)
    return Loudness(peak - 6, peak)


class FakeVoice:
    def __init__(self, service, amplitude, name="glos"):
        self.service, self.name, self.amplitude, self.said = service, name, amplitude, []

    @asynccontextmanager
    async def ready(self):
        async def speak(text):
            self.said.append(text)
            yield tone(self.amplitude)

        yield speak


def both():
    return FakeVoice(GOOGLE, 9000), FakeVoice(ELEVEN, 2000)


@pytest.fixture
def folder(tmp_path):
    asyncio.run(record(tmp_path, both(), SENTENCES))
    make_pairs(tmp_path, SENTENCES, (GOOGLE, ELEVEN), loudness)
    return tmp_path


# --- Zdania i limit ---


def test_sentences_are_ready_for_speech_and_fit_the_limit():
    assert len(SENTENCES) == len(set(IDS)) == VOICE_PAIRS
    assert len({one.kind for one in SENTENCES}) == 5
    assert sample_text() not in {one.spoken for one in SENTENCES}
    every = REPEATS * sum(len(one.spoken) for one in SENTENCES) + 3 * len(sample_text())
    assert every < 0.8 * MOST_CHARACTERS
    assert not any(re.search(r"\d zł|\d:\d|\d{3} \d", one.spoken) for one in SENTENCES)


def test_character_limit_survives_a_restart(tmp_path):
    CharacterLimit(tmp_path / "znaki.jsonl", 100).take(60)
    again = CharacterLimit(tmp_path / "znaki.jsonl", 100)

    with pytest.raises(VoiceProblem):
        again.take(41)
    again.take(40)
    assert again.left() == 0


def test_only_a_free_account_with_enough_characters():
    assert check_account(FREE, 9_000) == 9_000
    with pytest.raises(VoiceProblem):
        check_account(FREE, 9_001)
    with pytest.raises(VoiceProblem):
        check_account(FREE | {"tier": "starter"}, 10)


def test_samples_use_free_voices_and_prefer_polish():
    def voice(name, category="premade", gender="female", *languages):
        return {
            "voice_id": name.lower(),
            "name": name,
            "category": category,
            "labels": {"gender": gender},
            "verified_languages": [{"language": one} for one in languages],
        }

    found = pick_voices(
        [
            voice("Ada"),
            voice("Bob", gender="male"),
            voice("Cela", "premade", "female", "pl"),
            voice("Dora", "professional", "female", "pl"),
            voice("Ewa"),
        ]
    )

    assert [one["nazwa"] for one in found] == ["Cela", "Ada", "Ewa"]


# --- ElevenLabs ---


def talk_to(server_side, tmp_path, limit=1000):
    async def run():
        async with websockets.serve(server_side, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            characters = CharacterLimit(tmp_path / "znaki.jsonl", limit)
            voice = ElevenVoice(KEY, "glos-1", characters, f"ws://127.0.0.1:{port}")
            return await voices.say(voice, "Dzień dobry.")

    return asyncio.run(run())


def test_eleven_stream_follows_the_protocol(tmp_path):
    seen = []

    async def server_side(socket):
        seen.append(socket.request.headers["xi-api-key"])
        for _ in range(3):
            seen.append(json.loads(await socket.recv()))
        for part in (b"\1\0", b"\2\0"):
            await socket.send(json.dumps({"audio": base64.b64encode(part).decode()}))
        await socket.send(json.dumps({"is_final": True}))

    pcm, first, whole = talk_to(server_side, tmp_path)

    assert pcm == b"\1\0\2\0" and 0 < first <= whole
    assert seen == [
        KEY,
        {"voices": ["glos-1"]},
        {"inputs": [{"text": "Dzień dobry.", "voice_id": "glos-1"}]},
        {"close_socket": True},
    ]
    assert read_rows(tmp_path / "znaki.jsonl") == [{"znaki": 12}]


@pytest.mark.parametrize(
    "answer", [{"error": "quota_exceeded", "message": KEY, "code": 1008}, {"error": KEY + " 1"}]
)
def test_eleven_errors_never_show_the_key(tmp_path, answer):
    async def server_side(socket):
        await socket.recv()
        await socket.send(json.dumps(answer))
        await socket.wait_closed()

    with pytest.raises(VoiceProblem) as problem:
        talk_to(server_side, tmp_path)

    assert KEY not in str(problem.value)


def test_cut_off_recording_is_not_a_result(tmp_path):
    async def server_side(socket):
        await socket.recv()
        await socket.send(json.dumps({"audio": base64.b64encode(b"\1\0").decode()}))

    with pytest.raises(VoiceProblem):
        talk_to(server_side, tmp_path)


def test_nothing_is_sent_over_the_limit(tmp_path):
    received = []

    async def server_side(socket):
        async for message in socket:
            received.append(json.loads(message))

    with pytest.raises(VoiceProblem):
        talk_to(server_side, tmp_path, limit=5)
    assert received == [{"voices": ["glos-1"]}]


# --- Pomiary i pary ---


def test_services_take_turns():
    starts = [order((GOOGLE, ELEVEN), number, repeat)[0] for repeat in (1, 2) for number in (0, 1)]

    assert starts == [ELEVEN, GOOGLE, GOOGLE, ELEVEN]


def test_measurements_resume_without_repeating(tmp_path):
    first = both()
    asyncio.run(record(tmp_path, first, SENTENCES[:2]))
    path = tmp_path / "pomiary.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    assert len(lines) == 12
    path.write_text("".join(lines[:-1]), encoding="utf-8")

    second = both()
    asyncio.run(record(tmp_path, second, SENTENCES[:2]))

    assert len(read_rows(path)) == 12
    assert sum(len(one.said) for one in second) == 1


def test_another_voice_cannot_join_old_measurements(tmp_path):
    asyncio.run(record(tmp_path, both(), SENTENCES[:1]))

    with pytest.raises(VoiceProblem):
        changed = (FakeVoice(GOOGLE, 9000), FakeVoice(ELEVEN, 2000, "inny"))
        asyncio.run(record(tmp_path, changed, SENTENCES[:1]))


def test_leading_silence_is_measured():
    assert silence_before(bytes(2 * SAMPLE_RATE) + tone(5000)) == pytest.approx(1, abs=0.001)


def test_draw_is_balanced_and_complete():
    key = draw_key(IDS, (GOOGLE, ELEVEN))

    assert sorted(pair["zdanie"] for pair in key) == sorted(IDS)
    assert sum(pair["A"] == GOOGLE for pair in key) == VOICE_PAIRS / 2
    assert all({pair["A"], pair["B"]} == {GOOGLE, ELEVEN} for pair in key)


def test_pairs_are_equally_loud(folder):
    assert check_pairs(folder, loudness) < 0.05


def test_loud_peaks_lower_both_recordings():
    assert common_loudness([Loudness(-20, -5), Loudness(-20, -5)]) == -23
    assert common_loudness([Loudness(-20, 0), Loudness(-30, -1)]) == -30


def test_finished_draw_stays(folder):
    before = (folder / "klucz.json").read_text(encoding="utf-8")
    make_pairs(folder, SENTENCES, (GOOGLE, ELEVEN), loudness)

    assert (folder / "klucz.json").read_text(encoding="utf-8") == before


# --- Strona odsłuchu ---


@pytest.fixture
def client(folder):
    return TestClient(make_app(folder), base_url="http://127.0.0.1")


def test_page_does_not_reveal_the_service(client, folder):
    recording = client.get("/nagranie/1/A")
    seen = client.get("/").text + client.get("/oceny").text + str(recording.headers)
    names = " ".join(path.name for path in (folder / "pary").iterdir())

    for word in ("google", "eleven", "chirp", "aoede", "klucz", *IDS):
        assert word not in (seen + names).lower()
        assert word.encode() not in recording.content.lower()
    assert recording.content == pair_path(folder, 1, "A").read_bytes()
    assert client.get("/klucz.json").status_code == 404


def test_answers_are_saved_and_can_change(client, folder):
    assert client.put("/ocena/3", json={"wybor": "A", "zle": []}).status_code == 204
    assert client.put("/ocena/3", json={"wybor": "B", "zle": ["A", "A"]}).status_code == 204

    fresh = TestClient(make_app(folder), base_url="http://127.0.0.1").get("/oceny").json()
    assert fresh == {"total": 20, "answers": {"3": {"wybor": "B", "zle": ["A"]}}}


@pytest.mark.parametrize("number, choice", [(0, "A"), (21, "A"), (1, "C")])
def test_wrong_answers_are_refused(client, folder, number, choice):
    assert client.put(f"/ocena/{number}", json={"wybor": choice, "zle": []}).status_code == 422
    assert not (folder / "odpowiedzi.jsonl").exists()


def test_other_sites_cannot_reach_the_page(folder):
    assert TestClient(make_app(folder), base_url="http://obca.pl").get("/oceny").status_code == 400


# --- Wynik ---


def answer_all(folder, wins):
    key = json.loads((folder / "klucz.json").read_text(encoding="utf-8"))
    for number, pair in enumerate(key, start=1):
        side = next(side for side in "AB" if pair[side] == ELEVEN)
        choice = side if number <= wins else "bez_roznicy"
        wrong = [side] if number == 1 else []
        row = {"para": number, "wybor": choice, "zle": wrong}
        append_row(folder / "odpowiedzi.jsonl", row)


def test_costs_are_known_before_listening(tmp_path):
    result = voice_results(tmp_path)

    assert result["odsluch"] is None and result["zalecany"] is False
    assert result["miesiac_usd"] == {GOOGLE: 8.91, ELEVEN: 22.27}


def test_result_maps_sides_back_to_services(folder):
    answer_all(folder, LEAST_VOICE_WINS)
    found = voice_results(folder)

    assert found["odsluch"]["wygrane"] == {GOOGLE: 0, ELEVEN: 15, "bez_roznicy": 5}
    assert found["odsluch"]["bledy_wymowy"] == {GOOGLE: 0, ELEVEN: 1}
    assert found["odsluch"]["pomiary_na_usluge"] == 60
    # Wygrana nie wystarcza, bo rachunek przekracza 10 USD.
    assert found["zalecany"] is False


def test_unfinished_listening_has_no_result(folder):
    append_row(folder / "odpowiedzi.jsonl", {"para": 1, "wybor": "A", "zle": []})

    assert voice_results(folder)["odsluch"] is None


def test_wav_has_no_description(tmp_path):
    write_wav(tmp_path / "a.wav", tone(100))

    assert len((tmp_path / "a.wav").read_bytes()) == 44 + len(tone(100))
