import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Zapisy rozmów. Czyta je agent i strona, która usuwa stare teksty.
SESSIONS_DIR = PROJECT_ROOT / "probe-results" / "sessions"
# Ta sama nazwa jest w tokenie rozmowy i przy starcie agenta.
AGENT_NAME = "car-dealer"
# Strona z FastAPI (8000) i z Vite w trybie pracy (5173).
LOCAL_ORIGINS = frozenset(
    f"http://{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (8000, 5173)
)


class ConfigError(Exception):
    """Błąd ustawień. Komunikat podaje nazwę pola, nigdy jego wartość."""


@dataclass(frozen=True)
class Settings:
    deepgram_api_key: str = field(repr=False)
    google_credentials_file: Path
    google_cloud_project: str
    google_cloud_location: str
    # Puste: agenta słucha Deepgram, a mówi głos Google.
    elevenlabs_api_key: str = field(default="", repr=False)


@dataclass(frozen=True)
class LiveKitSettings:
    url: str
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)


@dataclass(frozen=True)
class CalendarSettings:
    google_credentials_file: Path
    # Może zawierać adres e-mail pracownika.
    calendar_id: str = field(repr=False)


def read_env() -> dict[str, str | None]:
    """Czyta `.env`. Zmienne systemowe mają pierwszeństwo."""
    system = {name: value for name, value in os.environ.items() if value.strip()}
    return {**dotenv_values(PROJECT_ROOT / ".env"), **system}


def require(env: Mapping[str, str | None] | None, *names: str) -> dict[str, str]:
    """Zwraca podane pola albo zgłasza nazwy wszystkich pustych."""
    if env is None:
        env = read_env()
    values = {name: (env.get(name) or "").strip() for name in names}
    missing = [name for name in names if not values[name]]
    if missing:
        raise ConfigError(f"Uzupełnij w pliku .env: {', '.join(missing)}")
    return values


def load_database_url(env: Mapping[str, str | None] | None = None) -> str:
    return require(env, "DATABASE_URL")["DATABASE_URL"]


def load_livekit_settings(env: Mapping[str, str | None] | None = None) -> LiveKitSettings:
    return LiveKitSettings(
        *require(env, "LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET").values()
    )


def load_allowed_origins(env: Mapping[str, str | None] | None = None) -> frozenset[str]:
    """Adresy stron, które mogą zacząć rozmowę. `ALLOWED_ORIGINS` dodaje własne po przecinku."""
    extra = (read_env() if env is None else env).get("ALLOWED_ORIGINS") or ""
    return LOCAL_ORIGINS | {origin.strip() for origin in extra.split(",") if origin.strip()}


def ratings_enabled(env: Mapping[str, str | None] | None = None) -> bool:
    """Każdy wpis poza `1` wyłącza wysyłanie rozmów do oceny, także „nie” i „false”."""
    value = (read_env() if env is None else env).get("RATE_CONVERSATIONS") or ""
    return value.strip() in ("", "1")


def calendar_enabled(env: Mapping[str, str | None] | None = None) -> bool:
    """Puste lub `0` wyłącza. Pusta zmienna systemowa nie przesłania `.env`, a `0` tak."""
    value = (read_env() if env is None else env).get("GOOGLE_CALENDAR_ID") or ""
    return value.strip() not in ("", "0")


def load_calendar_settings(env: Mapping[str, str | None] | None = None) -> CalendarSettings:
    values = require(env, "GOOGLE_CALENDAR_ID", "GOOGLE_APPLICATION_CREDENTIALS")
    return CalendarSettings(
        google_credentials_file=find_credentials(values["GOOGLE_APPLICATION_CREDENTIALS"]),
        calendar_id=values["GOOGLE_CALENDAR_ID"],
    )


def find_credentials(path: str) -> Path:
    # Ścieżka względna liczy się od folderu projektu, nie od miejsca uruchomienia.
    file = PROJECT_ROOT / path
    if not file.is_file():
        raise ConfigError("GOOGLE_APPLICATION_CREDENTIALS nie wskazuje istniejącego pliku")
    return file


def load_elevenlabs_key(env: Mapping[str, str | None] | None = None) -> str:
    """Klucz jest potrzebny tylko przy `SPEECH_PROVIDER=elevenlabs`."""
    if env is None:
        env = read_env()
    provider = (env.get("SPEECH_PROVIDER") or "").strip().lower()
    if provider in ("", "google"):
        return ""
    if provider != "elevenlabs":
        raise ConfigError("SPEECH_PROVIDER przyjmuje tylko google albo elevenlabs")
    return require(env, "ELEVENLABS_API_KEY")["ELEVENLABS_API_KEY"]


def load_settings(env: Mapping[str, str | None] | None = None) -> Settings:
    values = require(
        env,
        "DEEPGRAM_API_KEY",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GOOGLE_CLOUD_PROJECT",
        "GOOGLE_CLOUD_LOCATION",
    )
    return Settings(
        deepgram_api_key=values["DEEPGRAM_API_KEY"],
        google_credentials_file=find_credentials(values["GOOGLE_APPLICATION_CREDENTIALS"]),
        google_cloud_project=values["GOOGLE_CLOUD_PROJECT"],
        google_cloud_location=values["GOOGLE_CLOUD_LOCATION"],
        elevenlabs_api_key=load_elevenlabs_key(env),
    )
