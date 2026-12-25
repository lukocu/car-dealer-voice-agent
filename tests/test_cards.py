import asyncio
import json
from types import SimpleNamespace

from livekit import rtc

from app.cars import Car
from voice_agent.cards import CardSender, load_photos
from voice_agent.main import PHOTOS_FILE

CAR = Car(
    id=70,
    source_index=1,
    brand="Kia",
    model="Sportage",
    version="1.6",
    year=2014,
    price_pln=62000,
    mileage_km=26100,
    power_hp=135,
    engine_cm3=1591,
    fuel="benzyna",
    transmission="manualna",
    drive="przedni",
    body_type="SUV",
    doors=5,
    colour="czarny",
    features=["hak"],
    status="available",
)


class FakeRoom:
    """Strona, która może nie odpowiadać."""

    def __init__(self, error: Exception | None = None) -> None:
        self.sent: list[dict] = []
        self.methods = {}
        self.error = error
        self.answer = asyncio.Event()
        self.remote_participants = {"klient": object()}
        self.local_participant = SimpleNamespace(
            perform_rpc=self.perform_rpc, register_rpc_method=self.methods.__setitem__
        )

    async def perform_rpc(self, *, destination_identity, method, payload):
        assert (destination_identity, method) == ("klient", "showCars")
        self.sent.append(json.loads(payload))
        if self.error:
            raise self.error
        await self.answer.wait()
        return "ok"

    async def current(self) -> dict:
        return json.loads(await self.methods["getCurrentCars"](None))


def test_card_has_photo_with_author_or_no_photo():
    async def run():
        room = FakeRoom()
        sender = CardSender(room, load_photos(PHOTOS_FILE))
        sender.show([CAR, Car(**{**CAR.__dict__, "id": 1})])
        await asyncio.sleep(0)
        return room.sent[0]

    with_photo, without_photo = asyncio.run(run())["cars"]

    assert with_photo["price_pln"] == 62000
    assert with_photo["photo"]["url"] == "/photos/kia-sportage.jpg"
    assert with_photo["photo"]["author"] and with_photo["photo"]["license"]
    assert without_photo["photo"] is None


def test_version_grows_without_waiting_for_the_page():
    async def run():
        room = FakeRoom()
        sender = CardSender(room, {})
        assert await room.current() == {"version": 0, "cars": []}
        sender.show([CAR])
        sender.show([CAR])
        await asyncio.sleep(0)
        assert [message["version"] for message in room.sent] == [1, 2]
        assert await room.current() == room.sent[1]

    asyncio.run(run())


def test_lost_page_can_ask_for_cards_later(caplog):
    async def run():
        room = FakeRoom(rtc.RpcError(1503, "Recipient disconnected"))
        CardSender(room, {}).show([CAR])
        await asyncio.sleep(0.01)
        assert (await room.current())["cars"][0]["id"] == CAR.id

    asyncio.run(run())
    assert "1503" in caplog.text


def test_longest_cards_fit_in_one_message():
    """LiveKit przyjmuje do 15 KB."""
    photos = load_photos(PHOTOS_FILE)
    longest = max(photos.values(), key=lambda photo: len(json.dumps(photo)))

    async def run():
        room = FakeRoom()
        CardSender(room, {CAR.id: longest}).show([CAR] * 3)
        return await room.methods["getCurrentCars"](None)

    assert len(asyncio.run(run()).encode()) < 15_000
