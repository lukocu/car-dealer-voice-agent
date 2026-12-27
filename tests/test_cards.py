import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from livekit import rtc

from app.cars import Car
from voice_agent.booking import DriveView
from voice_agent.cards import (
    CardSender,
    DetailsSender,
    accept_button,
    load_photos,
    tell_time_is_up,
)
from voice_agent.contact import ContactView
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
        self.used: list[str] = []
        self.methods = {}
        self.error = error
        self.answer = asyncio.Event()
        self.remote_participants = {"klient": object()}
        self.local_participant = SimpleNamespace(
            perform_rpc=self.perform_rpc, register_rpc_method=self.methods.__setitem__
        )

    async def perform_rpc(self, *, destination_identity, method, payload):
        assert destination_identity == "klient"
        self.used.append(method)
        self.sent.append(json.loads(payload))
        if self.error:
            raise self.error
        await self.answer.wait()
        return "ok"

    async def current(self, method: str = "getCurrentCars") -> dict:
        return json.loads(await self.methods[method](None))


def test_card_has_photo_with_author_or_no_photo():
    async def run():
        room = FakeRoom()
        sender = CardSender(room, load_photos(PHOTOS_FILE))
        sender.show([CAR, replace(CAR, id=1)], [replace(CAR, id=2)])
        await asyncio.sleep(0)
        return room.sent[0]

    message = asyncio.run(run())
    with_photo, without_photo = message["cars"]
    # Lista ma ten sam format co karty.
    assert message["others"] == [{**without_photo, "id": 2}]

    assert with_photo["price_pln"] == 62000
    assert with_photo["photo"]["url"] == "/photos/kia-sportage.jpg"
    assert with_photo["photo"]["author"] and with_photo["photo"]["license"]
    assert without_photo["photo"] is None


def test_version_grows_without_waiting_for_the_page():
    async def run():
        room = FakeRoom()
        sender = CardSender(room, {})
        assert await room.current() == {"version": 0, "cars": [], "others": []}
        sender.show([CAR], [])
        sender.show([CAR], [])
        await asyncio.sleep(0)
        assert [message["version"] for message in room.sent] == [1, 2]
        assert await room.current() == room.sent[1]
        assert room.used == ["showCars"] * 2

    asyncio.run(run())


def test_lost_page_can_ask_for_cards_later(caplog):
    async def run():
        room = FakeRoom(rtc.RpcError(1503, "Recipient disconnected"))
        CardSender(room, {}).show([CAR], [])
        await asyncio.sleep(0.01)
        assert (await room.current())["cars"][0]["id"] == CAR.id

    asyncio.run(run())
    assert "1503" in caplog.text


def test_longest_cards_fit_in_one_message():
    """LiveKit przyjmuje 15 KiB. Najwięcej to 5 kart i 6 aut na liście."""
    photos = load_photos(PHOTOS_FILE)
    longest = max(photos.values(), key=lambda photo: len(json.dumps(photo)))

    async def run():
        room = FakeRoom()
        CardSender(room, {CAR.id: longest}).show([CAR] * 5, [CAR] * 6)
        return await room.methods["getCurrentCars"](None)

    assert len(asyncio.run(run()).encode()) < 15 * 1024


TO_CONFIRM = DriveView("to_confirm", 70, "Kia Sportage", "W poniedziałek", "Anna", "601234045")
SAVED = DriveView("saved", 70, "Kia Sportage", "W poniedziałek", "Anna")


def test_saved_drive_replaces_the_phone_number():
    async def run():
        room = FakeRoom()
        sender = DetailsSender(room)
        assert await room.current("getCurrentDetails") == {"version": 0, "details": None}
        sender.show(TO_CONFIRM)
        sender.show(SAVED)
        await asyncio.sleep(0)
        assert room.used == ["showDetails"] * 2
        assert room.sent[0]["details"]["phone"] == "601234045"
        assert room.sent[0]["details"]["kind"] == "drive"
        assert "phone" not in room.sent[1]["details"]
        assert await room.current("getCurrentDetails") == room.sent[1]
        sender.show(None)
        assert await room.current("getCurrentDetails") == {"version": 3, "details": None}

    asyncio.run(run())


def test_request_uses_the_same_place_on_the_page():
    async def run():
        room = FakeRoom()
        sender = DetailsSender(room)
        sender.show(ContactView("to_confirm", "kredyt", "Anna", "601234045"))
        sender.show(ContactView("saved", "kredyt", "Anna"))
        await asyncio.sleep(0)
        return [message["details"] for message in room.sent]

    waiting, saved = asyncio.run(run())

    request = {"kind": "contact", "matter": "kredyt", "name": "Anna"}
    assert waiting == {**request, "state": "to_confirm", "phone": "601234045"}
    assert saved == {**request, "state": "saved"}


def press(payload, known=True, method="bookDrive"):
    pressed = []

    async def on_press(car_id):
        pressed.append(car_id)
        return known

    async def run():
        room = FakeRoom()
        accept_button(room, method, on_press)
        return await room.methods[method](SimpleNamespace(payload=payload))

    return asyncio.run(run()), pressed


@pytest.mark.parametrize("method", ["bookDrive", "askCar"])
def test_button_sends_the_car_id(method):
    assert press('{"car_id": 70}', method=method) == ("ok", [70])


@pytest.mark.parametrize(
    "payload", ["", "70", "[]", "{}", '{"car_id": "70"}', '{"car_id": true}', '{"car_id": 7.5}']
)
def test_bad_button_data_is_rejected(payload):
    with pytest.raises(rtc.RpcError) as error:
        press(payload)
    assert error.value.code == 400


def test_unknown_car_is_rejected():
    with pytest.raises(rtc.RpcError) as error:
        press('{"car_id": 999}', known=False)
    assert error.value.code == 404


@pytest.mark.parametrize("error", [None, rtc.RpcError(1503, "Recipient disconnected")])
def test_page_learns_that_time_is_up(error):
    async def run():
        room = FakeRoom(error)
        room.answer.set()
        await tell_time_is_up(room)
        assert (room.used, room.sent) == (["endConversation"], [{"reason": "time_limit"}])
        room.remote_participants.clear()
        await tell_time_is_up(room)
        assert len(room.sent) == 1

    asyncio.run(run())
