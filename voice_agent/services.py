from collections.abc import Sequence
from typing import Literal

from google.oauth2 import service_account
from livekit.agents import llm, stt, tts
from livekit.plugins import deepgram, google
from livekit.plugins.deepgram import stt_v2

from voice_agent.config import Settings

SttVariant = Literal["nova", "flux"]

LLM_MODEL = "gemini-3.5-flash-lite"
AGENT_VOICE = "pl-PL-Chirp3-HD-Aoede"

# Marki i modele z oferty testowej. Deepgram przyjmuje do 100 haseł.
OFFER_MODELS = {
    "Audi": ["A3", "A6", "Q5", "S3"],
    "BMW": ["Seria 3", "Seria 5", "Seria 7", "X5", "i3"],
    "Citroën": ["C5"],
    "Fiat": ["Freemont"],
    "Ford": ["Fiesta", "Focus", "Kuga", "Mondeo", "S-Max"],
    "Honda": ["Accord", "Civic"],
    "Hyundai": ["I30", "Tucson"],
    "Kia": ["Ceed", "Sportage"],
    "Mazda": ["3", "6", "CX-5"],
    "Mercedes-Benz": ["Klasa S"],
    "Mitsubishi": ["Outlander"],
    "Nissan": ["Qashqai"],
    "Opel": ["Astra", "Corsa", "Insignia", "Meriva", "Zafira"],
    "Peugeot": ["2008", "208", "3008", "308"],
    "Renault": ["Captur", "Scenic"],
    "Seat": ["Leon"],
    "Škoda": ["Fabia", "Scala", "Superb"],
    "Toyota": ["Auris", "Yaris"],
    "Volkswagen": ["Golf", "Passat", "Tiguan", "Touran"],
    "Volvo": ["XC 60"],
}
CAR_NAMES = [f"{brand} {model}" for brand, models in OFFER_MODELS.items() for model in models]
KEYTERMS = [*OFFER_MODELS, *CAR_NAMES]


# Deepgram przyjmuje podpowiedź języka także dla wersji v1.5, ale wtyczka 1.9.7 wysyła ją tylko
# dla nazwy bez wersji. Bez podpowiedzi Flux myli polski z czeskim lub hiszpańskim.
# https://developers.deepgram.com/docs/flux/language-prompting
stt_v2._language_hint_applies = lambda model: model.startswith("flux-general-multi")


def build_stt(
    settings: Settings, variant: SttVariant, keyterms: Sequence[str] = KEYTERMS
) -> stt.STT:
    if variant == "nova":
        return deepgram.STT(
            model="nova-3",
            language="pl",
            numerals=True,
            smart_format=True,
            keyterm=list(keyterms),
            mip_opt_out=True,
            api_key=settings.deepgram_api_key,
        )
    if variant == "flux":
        # Pełna nazwa z wersją jest konieczna: "flux-general-multi" nie zna polskiego.
        return deepgram.STTv2(
            model="flux-general-multi-v1.5",
            language_hint=["pl"],
            numerals=True,
            keyterm=list(keyterms),
            mip_opt_out=True,
            api_key=settings.deepgram_api_key,
        )
    raise ValueError(f"Nieznany wariant rozpoznawania mowy: {variant!r}. Użyj nova albo flux.")


def build_llm(settings: Settings) -> llm.LLM:
    return google.LLM(
        model=LLM_MODEL,
        vertexai=True,
        project=settings.google_cloud_project,
        location=settings.google_cloud_location,
        credentials=service_account.Credentials.from_service_account_file(
            settings.google_credentials_file,
            scopes=["https://www.googleapis.com/auth/cloud-platform"],
        ),
    )


def build_tts(settings: Settings, voice: str = AGENT_VOICE) -> tts.TTS:
    return google.TTS(
        language="pl-PL",
        voice_name=voice,
        credentials_file=str(settings.google_credentials_file),
    )
