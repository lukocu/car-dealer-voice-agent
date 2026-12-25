"""Wysyłanie kart aut na stronę klienta."""

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from livekit import rtc

from app.cars import Car

SHOW_CARS = "showCars"
GET_CURRENT_CARS = "getCurrentCars"
CARD_FIELDS = (
    "id",
    "brand",
    "model",
    "version",
    "year",
    "price_pln",
    "mileage_km",
    "power_hp",
    "fuel",
    "transmission",
    "colour",
)
PHOTO_FIELDS = ("title", "author", "license", "license_url", "source_url", "changes")

logger = logging.getLogger(__name__)


def load_photos(path: Path) -> dict[int, dict[str, str]]:
    """Zdjęcia według numeru auta, z adresem na stronie i danymi autora."""
    photos = json.loads(path.read_text(encoding="utf-8"))
    return {
        photo["car_id"]: {
            "url": f"/{photo['file']}",
            **{name: photo[name] for name in PHOTO_FIELDS},
        }
        for photo in photos
    }


def describe_card(car: Car, photos: dict[int, dict[str, str]]) -> dict[str, Any]:
    return {**{name: getattr(car, name) for name in CARD_FIELDS}, "photo": photos.get(car.id)}


class CardSender:
    """Pamięta ostatnie karty, żeby strona mogła o nie zapytać po powrocie połączenia."""

    def __init__(self, room: rtc.Room, photos: dict[int, dict[str, str]]) -> None:
        self._room = room
        self._photos = photos
        self._version = 0
        self._payload = json.dumps({"version": 0, "cars": []})
        self._sending: set[asyncio.Task[None]] = set()
        room.local_participant.register_rpc_method(GET_CURRENT_CARS, self._current)

    def show(self, cars: list[Car]) -> None:
        """Nie czeka na stronę: brak odpowiedzi nie może wstrzymać głosu."""
        self._version += 1
        cards = [describe_card(car, self._photos) for car in cars]
        self._payload = json.dumps({"version": self._version, "cars": cards}, ensure_ascii=False)
        for identity in self._room.remote_participants:
            task = asyncio.create_task(self._send(identity, self._payload))
            self._sending.add(task)
            task.add_done_callback(self._sending.discard)

    async def _send(self, identity: str, payload: str) -> None:
        try:
            await self._room.local_participant.perform_rpc(
                destination_identity=identity, method=SHOW_CARS, payload=payload
            )
        except rtc.RpcError as error:
            # Strona sama poprosi o karty, gdy wróci połączenie.
            logger.warning("Strona nie potwierdziła kart (kod %s)", error.code)

    async def _current(self, _: rtc.RpcInvocationData) -> str:
        return self._payload
