import asyncio
from pathlib import Path

import aiohttp
import pytest

from voice_agent import services
from voice_agent.config import Settings

SETTINGS = Settings(
    deepgram_api_key="klucz-testowy",
    google_credentials_file=Path("brak.json"),
    google_cloud_project="projekt",
    google_cloud_location="eu",
)


@pytest.mark.parametrize(
    ("variant", "class_name", "expected"),
    [
        ("nova", "STT", {"model": "nova-3", "language": "pl", "smart_format": True}),
        ("flux", "STTv2", {"model": "flux-general-multi-v1.5", "language_hint": ["pl"]}),
    ],
)
def test_stt_variant_is_polish_and_private(monkeypatch, variant, class_name, expected):
    monkeypatch.setattr(services.deepgram, class_name, lambda **options: options)

    options = services.build_stt(SETTINGS, variant)

    assert options == {
        **expected,
        "numerals": True,
        "keyterm": services.KEYTERMS,
        "mip_opt_out": True,
        "api_key": "klucz-testowy",
    }


def test_flux_sends_polish_hint_to_deepgram():
    async def live_config() -> dict:
        async with aiohttp.ClientSession() as session:
            service = services.build_stt(SETTINGS, "flux")
            service._session = session
            # Bez połączenia: strumień jest tworzony i od razu zamykany.
            stream = service.stream()
            config = stream._live_config()
            await stream.aclose()
            return config

    assert asyncio.run(live_config())["language_hint"] == ["pl"]


def test_unknown_stt_variant_is_rejected():
    with pytest.raises(ValueError, match="nova albo flux"):
        services.build_stt(SETTINGS, "inny")


def test_keyterms_fit_deepgram_limit():
    assert "Škoda Superb" in services.KEYTERMS
    assert len(services.KEYTERMS) == len(set(services.KEYTERMS)) <= 100
