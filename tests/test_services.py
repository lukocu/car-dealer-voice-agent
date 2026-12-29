from pathlib import Path

import pytest

from voice_agent import services
from voice_agent.config import Settings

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


def test_keyterms_fit_deepgram_limit():
    assert "Škoda Superb" in services.KEYTERMS
    assert len(services.KEYTERMS) == len(set(services.KEYTERMS)) <= 100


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
