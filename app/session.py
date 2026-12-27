"""Wejście do jednej rozmowy: nowy pokój i token, który działa tylko w nim."""

import secrets
from datetime import timedelta

from livekit import api

from voice_agent.config import AGENT_NAME, LiveKitSettings

# Krócej niż rezerwacja miejsca w `app/links.py`.
TOKEN_LIFETIME = timedelta(minutes=2)
# Agent sam kończy rozmowę po 60 s bez klienta. LiveKit czeka trochę dłużej.
EMPTY_ROOM_S = 75


def new_room() -> str:
    return f"rozmowa-{secrets.token_urlsafe(16)}"


def create_session(settings: LiveKitSettings, room: str) -> dict[str, str]:
    """Miejsce na rozmowę w tym pokoju musi być już zarezerwowane."""
    token = (
        api.AccessToken(settings.api_key, settings.api_secret)
        .with_identity(f"klient-{secrets.token_urlsafe(8)}")
        .with_ttl(TOKEN_LIFETIME)
        .with_grants(api.VideoGrants(room_join=True, room=room, can_publish_sources=["microphone"]))
        .with_room_config(
            api.RoomConfiguration(
                empty_timeout=EMPTY_ROOM_S,
                departure_timeout=EMPTY_ROOM_S,
                # Klient i agent.
                max_participants=2,
                agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME)],
            )
        )
        .to_jwt()
    )
    return {"server_url": settings.url, "participant_token": token}
