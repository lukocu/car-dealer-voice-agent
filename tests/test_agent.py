import asyncio
import json
from dataclasses import replace
from typing import get_args

import pytest
from livekit.agents import Agent, FlushSentinel, llm
from livekit.agents.llm import ToolError

from app.cars import CHOICES, Car, InvalidCriteria, OfferUnavailable, SearchCriteria, SearchResult
from app.db import read_offer
from voice_agent import agent as agent_module
from voice_agent.agent import DealerAgent
from voice_agent.config import PROJECT_ROOT
from voice_agent.prompt import FILLER, GREETING, build_instructions
from voice_agent.services import OFFER_MODELS

FULL_OFFER = PROJECT_ROOT / "db" / "local" / "cars_50.csv"


class FakeOffer:
    """Zapisuje pytania i oddaje przygotowane wyniki."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []
        self.available = {}

    def search(self, criteria, exclude_ids=frozenset()):
        self.calls.append((criteria, set(exclude_ids)))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def get_car(self, car_id):
        if isinstance(self.available, Exception):
            raise self.available
        return self.available.get(car_id)


@pytest.fixture
def cars(sample_cars) -> list[Car]:
    return [Car(**car) for car in sample_cars]


def make_agent(*results):
    offer, cards = FakeOffer(*results), []
    agent = DealerAgent(offer, lambda cars: cards.append([car.id for car in cars]), lambda: None)
    return agent, offer, cards


def search(agent, **criteria):
    return json.loads(asyncio.run(agent.search_cars(**criteria)))


def test_found_cars_have_ready_price_and_cards(cars):
    agent, offer, cards = make_agent(SearchResult(cars[:2], cars[3], 2))

    answer = search(agent, body_types=["SUV"], max_price=60_000)

    assert offer.calls == [(SearchCriteria(body_types=("SUV",), max_price=60_000), set())]
    assert [car["cena"] for car in answer["auta"]] == ["45 000 zł", "52 000 zł"]
    assert answer["trochę_droższe"]["cena"] == "63 000 zł"
    assert "ponad budżet" in answer["wskazówka"]
    # O droższym agent mówi na końcu, więc jego karta też jest ostatnia.
    assert cards == [[1, 2, 4]]


@pytest.mark.parametrize(
    ("count", "dearer", "total", "hint"),
    [
        (0, True, 0, "Najpierw powiedz, że w tej kwocie nic nie ma"),
        (0, False, 0, "Nic nie pasuje"),
        (0, False, 4, "widział już wszystkie"),
    ],
)
def test_empty_result_says_what_to_do(cars, count, dearer, total, hint):
    agent, _, cards = make_agent(SearchResult(cars[:count], cars[3] if dearer else None, total))

    assert hint in search(agent, max_price=60_000)["wskazówka"]
    assert cards == ([[4]] if dearer else [])


def test_show_others_skips_shown_cars_and_does_not_repeat_the_dearer_one(cars):
    result = SearchResult(cars[:2], cars[3], 5)
    agent, offer, cards = make_agent(result, SearchResult(cars[2:3], cars[3], 5), result, result)
    criteria = {"body_types": ["SUV", "kombi"], "max_price": 60_000}

    assert "trochę_droższe" in search(agent, **criteria)
    # Inna kolejność to te same wymagania, a puste oznaczają poprzednie.
    others = search(agent, body_types=["kombi", "SUV"], max_price=60_000, show_others=True)
    search(agent, show_others=True)
    search(agent, **criteria)

    assert "trochę_droższe" not in others
    assert cards[:2] == [[1, 2, 4], [3]]
    assert [excluded for _, excluded in offer.calls] == [set(), {1, 2}, {1, 2, 3}, set()]
    assert offer.calls[2][0] == offer.calls[0][0]


def test_missing_car_is_mentioned_once(cars):
    result = SearchResult(cars[:1], None, 1, ["BMW i3"])
    agent, _, _ = make_agent(result, result)

    assert "nie ma: BMW i3." in search(agent, brands=["Kia", "BMW"])["wskazówka"]
    assert "BMW i3" not in search(agent, show_others=True)["wskazówka"]


def test_show_others_with_new_criteria_starts_from_the_beginning(cars):
    agent, offer, _ = make_agent(SearchResult(cars[:2], None, 2), SearchResult(cars[:1], None, 1))

    search(agent, body_types=["SUV"])
    search(agent, body_types=["SUV"], max_price=50_000, show_others=True)

    assert offer.calls[1][1] == set()


def test_unavailable_offer_is_not_an_empty_offer():
    agent, _, cards = make_agent(OfferUnavailable())

    with pytest.raises(ToolError, match="Nie można teraz sprawdzić oferty"):
        search(agent, body_types=["SUV"])
    assert cards == []


def test_wrong_criteria_are_explained_to_the_model():
    agent, _, _ = make_agent(InvalidCriteria("min_price jest większe niż max_price"))

    with pytest.raises(ToolError, match="min_price jest większe"):
        search(agent, min_price=2, max_price=1)


def test_only_cars_from_this_conversation_can_be_shown(cars):
    agent, offer, cards = make_agent(
        SearchResult(cars[:1], cars[3], 1), SearchResult(cars[1:2], None, 1)
    )
    offer.available = {car.id: car for car in cars}

    with pytest.raises(ToolError, match="nie było w rozmowie"):
        asyncio.run(agent.show_car(4))
    search(agent, max_price=60_000)
    search(agent)
    answer = json.loads(asyncio.run(agent.show_car(4)))

    assert answer["auto"]["nazwa"] == "Ford Kuga"
    assert cards == [[1, 4], [2], [4]]


def test_return_to_a_visible_car_keeps_the_other_cards(cars):
    agent, offer, cards = make_agent(SearchResult(cars[:3], None, 3))
    offer.available = {car.id: car for car in cars}
    search(agent)

    assert json.loads(asyncio.run(agent.show_car(2)))["auto"]["id"] == 2
    assert cards == [[1, 2, 3]]

    # Nowa cena musi trafić na kartę, bo agent poda ją na głos.
    offer.available[2] = replace(cars[1], price_pln=cars[1].price_pln + 1000)
    asyncio.run(agent.show_car(2))
    assert cards == [[1, 2, 3], [2]]


def test_sold_car_and_broken_database_give_no_card(cars):
    agent, offer, cards = make_agent(SearchResult(cars[:1], None, 1))
    search(agent)

    offer.available = OfferUnavailable()
    with pytest.raises(ToolError, match="Nie można teraz sprawdzić oferty"):
        asyncio.run(agent.show_car(1))
    offer.available = {}
    with pytest.raises(ToolError, match="Kia Sportage nie jest już dostępne"):
        asyncio.run(agent.show_car(1))
    assert cards == [[1]]


def tool_call_chunk():
    call = llm.FunctionToolCall(name="search_cars", arguments="{}", call_id="1")
    return llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[call]))


def run_reply(monkeypatch, agent, chat_ctx, *chunks):
    async def reply(*_):
        for chunk in chunks:
            yield chunk

    monkeypatch.setattr(Agent.default, "llm_node", reply)

    async def collect():
        return [chunk async for chunk in agent.llm_node(chat_ctx, [], None)]

    return asyncio.run(collect())


def test_agent_speaks_before_searching_but_only_once(monkeypatch):
    agent, _, _ = make_agent()
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Szukam SUV-a")
    call = tool_call_chunk()

    silent = run_reply(monkeypatch, agent, chat, call)
    assert silent[0] == FILLER
    assert isinstance(silent[1], FlushSentinel)
    assert silent[2:] == [call]
    assert run_reply(monkeypatch, agent, chat, "Chwileczkę.", call) == ["Chwileczkę.", call]
    chat.items.append(
        llm.FunctionCallOutput(call_id="1", name="search_cars", output="{}", is_error=False)
    )
    assert run_reply(monkeypatch, agent, chat, call) == [call]


def test_reply_is_checked_against_cars_from_this_conversation(monkeypatch, cars):
    blocked = []
    agent = DealerAgent(
        FakeOffer(SearchResult(cars[:2], None, 2)), lambda _: None, lambda: blocked.append(1)
    )
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Czy Kia będzie do 47 tysięcy?")

    # Przed szukaniem agent nie zna żadnej ceny, nawet prawdziwej.
    assert run_reply(monkeypatch, agent, chat, "Kia Sportage kosztuje 45 000 zł.") != [
        "Kia Sportage kosztuje 45 000 zł."
    ]
    search(agent)
    for true in ("Kosztuje 45 000 zł.", "Do 47 000 zł mam jedno auto."):
        assert run_reply(monkeypatch, agent, chat, true) == [true]
    assert run_reply(monkeypatch, agent, chat, "Kosztuje 47 000 zł.") == [
        "Cena auta Kia Sportage to 45 000 zł."
    ]
    assert len(blocked) == 2


@pytest.mark.skipif(not FULL_OFFER.is_file(), reason="pełnej oferty nie ma w repozytorium")
def test_model_can_choose_exactly_the_values_from_the_offer():
    stock = read_offer(FULL_OFFER)
    choices = {
        "body_types": agent_module.BodyType,
        "brands": agent_module.Brand,
        "models": agent_module.Model,
        "fuels": agent_module.Fuel,
        "transmissions": agent_module.Transmission,
        "drives": agent_module.Drive,
        "colours": agent_module.Colour,
    }

    for name, column in CHOICES.items():
        assert set(get_args(choices[name])) == {car[column] for car in stock}, name
    assert set(get_args(agent_module.Feature)) == {f for car in stock for f in car["features"]}
    assert {(brand, model) for brand, models in OFFER_MODELS.items() for model in models} == {
        (car["brand"], car["model"]) for car in stock
    }


def test_greeting_and_instructions_fit_the_offer():
    assert GREETING == (
        "Dzień dobry, tu asystent AI salonu samochodowego. Jakiego auta Państwo szukają?"
    )
    instructions = build_instructions()
    assert "Škoda Superb" in instructions
    assert "numer telefonu" not in instructions
