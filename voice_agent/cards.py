"""Wymiana danych ze stroną klienta: karty, dane do sprawdzenia, przyciski i koniec."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from livekit import rtc

from app.cars import Car
from voice_agent.booking import DriveView
from voice_agent.contact import ContactView

SHOW_CARS = "showCars"
GET_CURRENT_CARS = "getCurrentCars"
SHOW_DETAILS = "showDetails"
GET_CURRENT_DETAILS = "getCurrentDetails"
BOOK_DRIVE = "bookDrive"
ASK_CAR = "askCar"
END_CONVERSATION = "endConversation"
TIME_LIMIT = "time_limit"
# Własne kody błędów dla strony. LiveKit zajmuje 1001-1999.
BAD_REQUEST = 400
UNKNOWN_CAR = 404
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


def describe_details(details: DriveView | ContactView | None) -> dict[str, Any] | None:
    """Pusty telefon nie trafia na stronę, więc po zapisie numeru nie ma już w danych."""
    if details is None:
        return None
    shown = {name: value for name, value in vars(details).items() if value is not None}
    return {"kind": details.kind, **shown}


class PageSender:
    """Pamięta ostatnie dane, żeby strona mogła o nie zapytać po powrocie połączenia."""

    def __init__(self, room: rtc.Room, show: str, get_current: str, **empty: Any) -> None:
        self._room = room
        self._method = show
        self._version = 0
        self._payload = json.dumps({"version": 0, **empty})
        self._sending: set[asyncio.Task[None]] = set()
        room.local_participant.register_rpc_method(get_current, self._current)

    def send(self, **values: Any) -> None:
        """Nie czeka na stronę: brak odpowiedzi nie może wstrzymać głosu."""
        self._version += 1
        message = {"version": self._version, **values}
        self._payload = json.dumps(message, ensure_ascii=False)
        for identity in self._room.remote_participants:
            task = asyncio.create_task(self._send(identity, self._payload))
            self._sending.add(task)
            task.add_done_callback(self._sending.discard)

    async def _send(self, identity: str, payload: str) -> None:
        try:
            await self._room.local_participant.perform_rpc(
                destination_identity=identity, method=self._method, payload=payload
            )
        except rtc.RpcError as error:
            # Strona sama poprosi o dane, gdy wróci połączenie.
            logger.warning("Strona nie potwierdziła %s (kod %s)", self._method, error.code)

    async def _current(self, _: rtc.RpcInvocationData) -> str:
        return self._payload


class CardSender(PageSender):
    def __init__(self, room: rtc.Room, photos: dict[int, dict[str, str]]) -> None:
        super().__init__(room, SHOW_CARS, GET_CURRENT_CARS, cars=[], others=[])
        self._photos = photos

    def show(self, cars: list[Car], others: list[Car]) -> None:
        """Lista idzie razem z kartami, więc zawsze do nich pasuje."""
        self.send(
            cars=[describe_card(car, self._photos) for car in cars],
            others=[describe_card(car, self._photos) for car in others],
        )


class DetailsSender(PageSender):
    """Jazda albo prośba o kontakt. Na ekranie jest zawsze najwyżej jedna."""

    def __init__(self, room: rtc.Room) -> None:
        super().__init__(room, SHOW_DETAILS, GET_CURRENT_DETAILS, details=None)

    def show(self, details: DriveView | ContactView | None) -> None:
        self.send(details=describe_details(details))


def read_car_id(payload: str) -> int | None:
    try:
        message = json.loads(payload)
    except ValueError:
        return None
    car_id = message.get("car_id") if isinstance(message, dict) else None
    # `True` to w Pythonie też liczba.
    return car_id if type(car_id) is int else None


def accept_button(room: rtc.Room, method: str, press: Callable[[int], Awaitable[bool]]) -> None:
    """Przycisk przy aucie. Strona może przysłać cokolwiek, więc dane są sprawdzane."""

    async def answer(data: rtc.RpcInvocationData) -> str:
        car_id = read_car_id(data.payload)
        if car_id is None:
            raise rtc.RpcError(BAD_REQUEST, "Nieprawidłowy numer auta")
        if not await press(car_id):
            raise rtc.RpcError(UNKNOWN_CAR, "Tego auta nie ma w rozmowie albo w ofercie")
        return "ok"

    room.local_participant.register_rpc_method(method, answer)


async def tell_time_is_up(room: rtc.Room) -> None:
    """Dzięki temu strona pokazuje koniec rozmowy, a nie awarię połączenia."""
    payload = json.dumps({"reason": TIME_LIMIT})

    async def tell(identity: str) -> None:
        try:
            await room.local_participant.perform_rpc(
                destination_identity=identity, method=END_CONVERSATION, payload=payload
            )
        except rtc.RpcError as error:
            # Strona rozłącza się od razu, więc jej odpowiedź może nie dojść.
            logger.info("Strona nie potwierdziła końca rozmowy (kod %s)", error.code)

    await asyncio.gather(*(tell(identity) for identity in list(room.remote_participants)))
