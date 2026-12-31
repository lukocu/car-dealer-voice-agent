from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from voice_agent import services
from voice_agent.config import ConfigError, Settings, load_elevenlabs_key

SETTINGS = Settings(
    deepgram_api_key="klucz-testowy",
    google_credentials_file=Path("brak.json"),
    google_cloud_project="projekt",
    google_cloud_location="eu",
)


def test_stt_is_polish_and_private(monkeypatch):
    monkeypatch.setattr(services.deepgram, "STT", lambda **options: options)

    assert services.build_stt(SETTINGS) == {
        "model": "nova-3",
        "language": "pl",
        "smart_format": True,
        "numerals": True,
        "keyterm": services.KEYTERMS,
        "mip_opt_out": True,
        "api_key": "klucz-testowy",
    }


def test_elevenlabs_listens_in_polish_and_answers_quickly(monkeypatch):
    monkeypatch.setattr(services.elevenlabs, "STT", lambda **options: options)

    options = services.build_eleven_stt(replace(SETTINGS, elevenlabs_api_key="klucz-eleven"))

    assert options["model"] == "scribe_v3_live"
    assert options["language_code"] == "pl"
    assert options["keyterms"] == services.KEYTERMS
    assert options["end_of_turn_threshold"] == 0.7
    assert options["server_vad"] == {"vad_silence_threshold_secs": 0.5}
    assert options["api_key"] == "klucz-eleven"


def test_elevenlabs_speaks_with_a_polish_voice(monkeypatch):
    monkeypatch.setattr(services.elevenlabs, "TTS", lambda **options: options)

    options = services.build_eleven_tts(replace(SETTINGS, elevenlabs_api_key="klucz-eleven"))

    assert options == {
        "model": "eleven_v4_turbo",
        "voice_id": "3U1eLgixPqHuRDH10Wyb",
        "language": "pl",
        "encoding": "pcm_24000",
        "api_key": "klucz-eleven",
    }


@pytest.mark.parametrize("key", ["", "klucz-eleven"])
def test_google_and_deepgram_take_over_when_elevenlabs_fails(monkeypatch, key):
    built = []
    for name in ("build_eleven_stt", "build_stt", "build_eleven_tts", "build_tts"):
        monkeypatch.setattr(services, name, lambda _, name=name: built.append(name) or name)
    for module in (services.stt, services.tts):
        monkeypatch.setattr(
            module,
            "FallbackAdapter",
            lambda order, **options: SimpleNamespace(order=order, **options),
        )
    settings = replace(SETTINGS, elevenlabs_api_key=key)

    hearing, voice = services.build_hearing(settings), services.build_voice(settings)

    if not key:
        assert (hearing, voice, built) == ("build_stt", "build_tts", ["build_stt", "build_tts"])
        return
    assert hearing.order == ["build_eleven_stt", "build_stt"]
    assert voice.order == ["build_eleven_tts", "build_tts"]
    assert (hearing.retry_interval, voice.max_retry_per_tts) == (0.5, 0)


def test_elevenlabs_works_only_when_chosen():
    key = {"ELEVENLABS_API_KEY": "klucz-eleven"}

    assert load_elevenlabs_key(key) == ""
    assert load_elevenlabs_key(key | {"SPEECH_PROVIDER": "google"}) == ""
    assert load_elevenlabs_key(key | {"SPEECH_PROVIDER": "ElevenLabs"}) == "klucz-eleven"
    with pytest.raises(ConfigError, match="ELEVENLABS_API_KEY"):
        load_elevenlabs_key({"SPEECH_PROVIDER": "elevenlabs"})
    with pytest.raises(ConfigError, match="SPEECH_PROVIDER"):
        load_elevenlabs_key(key | {"SPEECH_PROVIDER": "elven"})


def test_keyterms_fit_deepgram_and_elevenlabs_limits():
    assert "Škoda Superb" in services.KEYTERMS
    assert len(services.KEYTERMS) == len(set(services.KEYTERMS)) <= 100
    assert sum(map(len, services.KEYTERMS)) <= 1000


@pytest.fixture
def llm_options(monkeypatch):
    """Zamiast modelu oddaje opcje, z którymi miał powstać."""
    monkeypatch.setattr(services.google, "LLM", lambda **options: options)
    monkeypatch.setattr(
        services.service_account.Credentials, "from_service_account_file", lambda *_, **__: "konto"
    )
    return lambda *arguments: services.build_llm(SETTINGS, *arguments)


def test_agent_model_stays_the_same_without_new_options(llm_options):
    assert llm_options() == {
        "model": "gemini-3.5-flash-lite",
        "vertexai": True,
        "project": "projekt",
        "location": "eu",
        "credentials": "konto",
    }


def test_comparison_can_choose_the_model_and_its_thinking(llm_options):
    assert llm_options("gemini-3.8-flash", "LOW") == llm_options() | {
        "model": "gemini-3.8-flash",
        "thinking_config": {"thinking_level": "LOW"},
    }
