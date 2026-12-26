"""Usuwa dane klienta z logów biblioteki LiveKit."""

import logging

from livekit.agents.telemetry.trace_types import ATTR_LK_ERROR

HIDDEN = "ukryte"
PRIVATE_PREFIX = "lk.pii."


def hide_private_fields(record: logging.LogRecord) -> bool:
    """Argumenty narzędzi zawierają imię i telefon, a treść błędu może je cytować."""
    for name in list(vars(record)):
        if name.startswith(PRIVATE_PREFIX) or name == ATTR_LK_ERROR:
            setattr(record, name, HIDDEN)
    return True


def hide_client_data() -> None:
    logging.getLogger("livekit.agents").addFilter(hide_private_fields)
