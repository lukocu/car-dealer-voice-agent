import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ConfigError(Exception):
    """Błąd ustawień. Komunikat podaje nazwę pola, nigdy jego wartość."""


@dataclass(frozen=True)
class Settings:
    deepgram_api_key: str = field(repr=False)
    google_credentials_file: Path
    google_cloud_project: str
    google_cloud_location: str


def load_settings(env: Mapping[str, str | None] | None = None) -> Settings:
    """Czyta ustawienia z `.env`. Zmienne systemowe mają pierwszeństwo."""
    if env is None:
        system = {name: value for name, value in os.environ.items() if value.strip()}
        env = {**dotenv_values(PROJECT_ROOT / ".env"), **system}

    names = (
        "DEEPGRAM_API_KEY",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GOOGLE_CLOUD_PROJECT",
        "GOOGLE_CLOUD_LOCATION",
    )
    values = {name: (env.get(name) or "").strip() for name in names}
    missing = [name for name in names if not values[name]]
    if missing:
        raise ConfigError(f"Uzupełnij w pliku .env: {', '.join(missing)}")

    # Ścieżka względna liczy się od folderu projektu, nie od miejsca uruchomienia.
    credentials_file = PROJECT_ROOT / values["GOOGLE_APPLICATION_CREDENTIALS"]
    if not credentials_file.is_file():
        raise ConfigError("GOOGLE_APPLICATION_CREDENTIALS nie wskazuje istniejącego pliku")

    return Settings(
        deepgram_api_key=values["DEEPGRAM_API_KEY"],
        google_credentials_file=credentials_file,
        google_cloud_project=values["GOOGLE_CLOUD_PROJECT"],
        google_cloud_location=values["GOOGLE_CLOUD_LOCATION"],
    )
