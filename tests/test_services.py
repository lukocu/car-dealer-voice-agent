from pathlib import Path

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
