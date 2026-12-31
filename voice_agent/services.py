from collections.abc import Sequence

from google.oauth2 import service_account
from livekit.agents import llm, stt, tts
from livekit.agents.types import APIConnectOptions
from livekit.plugins import deepgram, elevenlabs, google

from voice_agent.config import Settings

LLM_MODEL = "gemini-3.5-flash-lite"
AGENT_VOICE = "pl-PL-Chirp3-HD-Aoede"
ELEVEN_VOICE = "3U1eLgixPqHuRDH10Wyb"  # Julia, polski głos
# Google czasem nie odpowiada na pojedyncze pytanie, a następne obsługuje od razu.
# Domyślne 10 s czekania klient słyszał jako ciszę.
MODEL_RETRIES = APIConnectOptions(max_retry=4, retry_interval=1.0, timeout=4.0)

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


def build_stt(settings: Settings, keyterms: Sequence[str] = KEYTERMS) -> stt.STT:
    return deepgram.STT(
        model="nova-3",
        language="pl",
        numerals=True,
        smart_format=True,
        keyterm=list(keyterms),
        mip_opt_out=True,
        api_key=settings.deepgram_api_key,
    )


def build_eleven_stt(settings: Settings) -> stt.STT:
    return elevenlabs.STT(
        model="scribe_v3_live",
        language_code="pl",
        keyterms=KEYTERMS,
        tag_audio_events=False,
        include_timestamps=False,
        # Domyślne wartości oddają tekst około 1,5 s po końcu mowy, a te około 0,6 s.
        commit_strategy="turn_prediction",
        end_of_turn_threshold=0.7,
        server_vad={"vad_silence_threshold_secs": 0.5},
        api_key=settings.elevenlabs_api_key,
    )


def build_hearing(settings: Settings) -> stt.STT:
    """Gdy ElevenLabs zawiedzie, rozmowę przejmuje Deepgram."""
    if not settings.elevenlabs_api_key:
        return build_stt(settings)
    return stt.FallbackAdapter(
        [build_eleven_stt(settings), build_stt(settings)],
        attempt_timeout=4.0,
        retry_interval=0.5,
    )


def build_llm(
    settings: Settings, model: str = LLM_MODEL, thinking_level: str | None = None
) -> llm.LLM:
    """Bez `thinking_level` poziom myślenia wybiera wtyczka."""
    thinking = {"thinking_config": {"thinking_level": thinking_level}} if thinking_level else {}
    return google.LLM(
        model=model,
        vertexai=True,
        project=settings.google_cloud_project,
        location=settings.google_cloud_location,
        credentials=service_account.Credentials.from_service_account_file(
            settings.google_credentials_file,
            scopes=["https://www.googleapis.com/auth/cloud-platform"],
        ),
        **thinking,
    )


def build_tts(settings: Settings, voice: str = AGENT_VOICE) -> tts.TTS:
    return google.TTS(
        language="pl-PL",
        voice_name=voice,
        credentials_file=str(settings.google_credentials_file),
    )


def build_eleven_tts(settings: Settings) -> tts.TTS:
    return elevenlabs.TTS(
        model="eleven_v4_turbo",
        voice_id=ELEVEN_VOICE,
        language="pl",
        encoding="pcm_24000",
        api_key=settings.elevenlabs_api_key,
    )


def build_voice(settings: Settings) -> tts.TTS:
    """Gdy ElevenLabs zawiedzie, mówi głos Google."""
    if not settings.elevenlabs_api_key:
        return build_tts(settings)
    # Bez ponawiania, bo klient słyszałby wtedy kilka sekund ciszy.
    return tts.FallbackAdapter(
        [build_eleven_tts(settings), build_tts(settings)], max_retry_per_tts=0
    )
