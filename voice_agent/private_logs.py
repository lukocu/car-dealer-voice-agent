"""Usuwa dane klienta z logów biblioteki LiveKit."""

import logging

from livekit.agents import APIError
from livekit.agents.telemetry.trace_types import ATTR_LK_ERROR

HIDDEN = "ukryte"
PRIVATE_PREFIX = "lk.pii."
# Filtr nie działa na loggery podrzędne, więc każda wtyczka potrzebuje własnego.
LOGGERS = (
    "livekit.agents",
    "livekit.plugins.deepgram",
    "livekit.plugins.elevenlabs",
    "livekit.plugins.google",
)


def hide_private_fields(record: logging.LogRecord) -> bool:
    """Argumenty narzędzi zawierają imię i telefon, a treść błędu może je cytować."""
    for name in list(vars(record)):
        if name.startswith(PRIVATE_PREFIX) or name == ATTR_LK_ERROR:
            setattr(record, name, HIDDEN)
    if record.exc_info and isinstance(error := record.exc_info[1], APIError):
        # Nieudany głos podaje w błędzie całe zdanie agenta. Rodzaj i kod błędu zostają.
        code = getattr(error, "status_code", "brak")
        hidden = APIError(f"{type(error).__name__}, kod {code}, treść {HIDDEN}")
        record.exc_info = (APIError, hidden, error.__traceback__)
        record.exc_text = None
    return True


def hide_client_data() -> None:
    for name in LOGGERS:
        logging.getLogger(name).addFilter(hide_private_fields)
