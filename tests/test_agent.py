import asyncio
import json
import logging
import threading
from dataclasses import replace
from datetime import date, datetime
from functools import partial
from typing import get_args

import pytest
from livekit.agents import Agent, AgentSession, FlushSentinel, StopResponse, llm
from livekit.agents.llm import ToolError
from livekit.agents.voice.generation import _UNHEARD_RESULTS_NOTE_ID

from app.calendar_rules import TIMEZONE, slot_start
from app.cars import (
    CHOICES,
    INSTEAD_OF,
    Car,
    InvalidCriteria,
    NearCar,
    OfferUnavailable,
    SearchCriteria,
    SearchResult,
)
from app.db import read_offer
from app.drives import Drive, DrivesUnavailable
from probe.memory_drives import MemoryDrives
from probe.trust.variants import VARIANTS, UnguardedAgent
from voice_agent import agent as agent_module
from voice_agent.agent import (
    GAVE_UP_REMINDER,
    ONE_CAR_HINT,
    OTHER_CLIENT_HINT,
    PROMISE_HINT,
    UNHEARD_NOTE_ID,
    DealerAgent,
    talked_about,
)
from voice_agent.booking import TERM_QUESTION
from voice_agent.config import PROJECT_ROOT
from voice_agent.consent import SAY, Said
from voice_agent.contact import (
    AFTER_REFUSAL,
    DATA_QUESTION,
    NEW_OFFER,
    OFFER,
    TIME_UNKNOWN,
    MemoryContacts,
)
from voice_agent.private_logs import HIDDEN, hide_client_data, hide_private_fields
from voice_agent.prompt import FILLER, GREETING, LOST_RULE, build_instructions
from voice_agent.services import OFFER_MODELS
from voice_agent.term_guard import NOT_SAVED

NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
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


def make_agent(*results, others=None):
    """`others` zbiera listy pod kartami, gdy test ich potrzebuje."""
    offer, cards = FakeOffer(*results), []

    def show(cars, listed):
        cards.append([car.id for car in cars])
        if others is not None:
            others.append([car.id for car in listed])

    agent = DealerAgent(
        *(offer, MemoryDrives(), MemoryContacts()),
        *(show, lambda _: None),
        *(lambda: None, lambda: None, lambda: NOW),
    )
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


def test_single_car_leads_straight_to_the_calendar(cars):
    agent, _, _ = make_agent(SearchResult(cars[:1], None, 1), SearchResult(cars[:2], None, 2))

    assert "od razu użyj find_drive_times" in search(agent)["wskazówka"]
    assert search(agent)["wskazówka"] == "Omów wszystkie auta (2): Kia Sportage, Nissan Qashqai."


@pytest.mark.parametrize(("total", "hint"), [(0, "Nic nie pasuje"), (4, "widział już wszystkie")])
def test_empty_result_says_what_to_do(total, hint):
    agent, _, cards = make_agent(SearchResult([], None, total))

    assert hint in search(agent, max_price=60_000)["wskazówka"]
    assert cards == []


def test_nearest_cars_have_a_ready_difference_and_cards_in_spoken_order(cars):
    near = [NearCar(cars[3], ("drives",)), NearCar(cars[0], ("max_price",))]
    agent, offer, cards = make_agent(
        SearchResult([], None, 0, nearest=near),
        SearchResult([], None, 0, nearest=near[1:]),
        SearchResult([], None, 0),
    )
    wanted = {"drives": ["tylny"], "max_price": 40_000}

    answer = search(agent, **wanted)
    second = search(agent, **wanted, show_others=True)
    last = search(agent, show_others=True)

    assert [(car["id"], car["różnica"]) for car in answer["najbliższe"]] == [
        (4, f"napęd {cars[3].drive} zamiast tylnego"),
        (1, "cena powyżej budżetu"),
    ]
    assert answer["najbliższe"][1]["cena"] == "45 000 zł"
    assert (answer["auta"], answer["pasuje_razem"]) == ([], 0)
    assert "Takiego auta nie ma" in answer["wskazówka"]
    assert "bardziej pasuje" in answer["wskazówka"]
    assert "bardziej pasuje" not in second["wskazówka"]
    assert "słyszał już o wszystkich" in last["wskazówka"]
    assert "najbliższe" not in last
    assert cards == [[4, 1], [1]]
    assert [excluded for _, excluded in offer.calls] == [set(), {1, 4}, {1, 4}]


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

    with pytest.raises(ToolError, match="nie znaczy, że nie ma go w ofercie"):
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


def test_list_changes_only_with_cards_and_never_repeats_them(cars):
    others = []
    agent, offer, cards = make_agent(
        SearchResult(cars[:2], None, 2, others=cars[4:7]),
        SearchResult([], None, 0),
        SearchResult(cars[3:4], None, 1, others=[cars[0], *cars[6:9]]),
        others=others,
    )
    offer.available = {car.id: car for car in cars}

    search(agent)
    search(agent, max_price=1_000)
    assert others == [[5, 6, 7]]
    search(agent, max_price=70_000)

    assert cards == [[1, 2], [4]]
    assert others == [[5, 6, 7], [1, 7, 8, 9]]
    assert agent._listed.keys() == {1, 5, 6, 7, 8, 9}


def listing_agent(cars, *more, listed=(4, 5, 6)):
    """Karty aut 1 i 2, a pod nimi lista: domyślnie auta 5, 6 i 7."""
    others = []
    first = SearchResult(cars[:2], None, 2, others=[cars[index] for index in listed])
    agent, offer, cards = make_agent(first, *more, others=others)
    offer.available = {car.id: car for car in cars}
    search(agent)
    return agent, offer, cards, others


@pytest.mark.parametrize(
    ("says", "listed", "reminded"),
    [
        ("Proszę opowiedzieć o tym drugim z listy.", (4, 5, 6), True),
        ("Co jest na dole?", (4, 5, 6), True),
        ("A to drugie?", (4, 5, 6), False),
        ("Mam taki z listopada.", (4, 5, 6), False),
        ("To drugie z listy.", (), False),
    ],
)
def test_model_is_reminded_which_list_the_client_means(monkeypatch, cars, says, listed, reminded):
    agent, *_ = listing_agent(cars, listed=listed)
    heard = []

    async def reply(_, chat_ctx, *__):
        heard.append(chat_ctx.items[-1])
        yield "Dobrze."

    monkeypatch.setattr(Agent.default, "llm_node", reply)
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content=says)

    async def answer():
        return [chunk async for chunk in agent.llm_node(chat, [], None)]

    asyncio.run(answer())
    assert ("show_other_car" in heard[0].text_content) is reminded
    # W rozmowie zostają tylko słowa klienta, a po narzędziu przypomnienie już nie wraca.
    assert chat.items[-1].text_content == says
    output = llm.FunctionCallOutput(call_id="1", output="{}", is_error=False)
    chat.items.append(output)
    asyncio.run(answer())
    assert heard[1] is output


@pytest.mark.parametrize(
    ("says", "tool", "names"),
    [
        ("Ten Opel Meriva też jest niezły. Za 27 5000", "show_other_car", ["Opel Meriva"]),
        ("A co z Meriwą albo Merivą?", "show_other_car", ["Opel Meriva"]),
        ("Ten Volkswagen Touran jest niezły.", "search_cars", ["Volkswagen Touran"]),
        ("Meriva czy Touran?", "search_cars", ["Opel Meriva", "Volkswagen Touran"]),
        # Dane tego auta model już ma, a sama marka i obcy model to nie nazwa auta z oferty.
        ("Jaki przebieg ma Kuga?", None, []),
        ("Pokaż ople.", None, []),
        ("A Toyota Corolla?", None, []),
    ],
)
def test_model_is_reminded_to_check_a_named_car_first(monkeypatch, cars, says, tool, names):
    cars[0] = replace(cars[0], brand="Ford", model="Kuga")
    cars[4] = replace(cars[4], brand="Opel", model="Meriva")
    agent, *_ = listing_agent(cars)
    heard = []

    async def reply(_, chat_ctx, *__):
        heard.append(chat_ctx.items[-1].text_content)
        yield "Dobrze."

    monkeypatch.setattr(Agent.default, "llm_node", reply)
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content=says)

    async def answer():
        return [chunk async for chunk in agent.llm_node(chat, [], None)]

    asyncio.run(answer())
    reminder = heard[0].removeprefix(says)
    if tool is None:
        assert reminder == ""
    else:
        assert f"użyj {tool}." in reminder
        assert f"auto {', '.join(names)}:" in reminder


@pytest.mark.parametrize(
    ("listed", "unmet", "available"),
    [
        (True, ("body_types",), True),
        (True, ("body_types", "max_price"), True),
        (False, ("body_types",), True),
        (False, ("max_price",), False),
    ],
)
def test_named_car_is_not_called_missing_because_of_old_requirements(
    cars, listed, unmet, available
):
    car = cars[4] if listed else cars[2]
    agent, *_ = listing_agent(cars, SearchResult([], None, 0, nearest=[NearCar(car, unmet)]))

    wanted = {"body_types": ["miejskie"], "max_price": 1_000}
    hint = search(agent, models=[car.model], **wanted)["wskazówka"]

    assert ("jest w ofercie" in hint) is available
    assert ("Takiego auta nie ma" in hint) is not available


def show_other(agent, **which):
    return json.loads(asyncio.run(agent.show_other_car(**which)))


def test_listed_car_gets_the_last_card_and_the_previous_one_returns(cars):
    agent, _, cards, others = listing_agent(cars)

    answer = show_other(agent, place=2)
    show_other(agent, model=cars[4].model)
    # Powtórzone pytanie niczego nie zmienia.
    show_other(agent, model=cars[4].model)
    show_other(agent, place=-1)

    assert answer["auto"]["id"] == 6
    assert answer["karty_na_ekranie"] == [cars[0].name, cars[1].name, cars[5].name]
    assert cards == [[1, 2], [1, 2, 6], [1, 2, 5], [1, 2, 7]]
    # Wracające auto zajmuje miejsce tego, które dostało kartę.
    assert others == [[5, 6, 7], [5, 7], [6, 7], [6, 5]]


def test_searching_for_one_listed_car_keeps_the_cards(cars):
    fits = SearchResult(cars[5:6], None, 1, others=cars[7:9])
    dearer = SearchResult([], cars[4], 0, others=cars[7:9])
    many = SearchResult(cars[4:6], None, 2, others=cars[7:9])
    agent, _, cards, others = listing_agent(cars, fits, fits, dearer, many)

    answer = search(agent, models=[cars[5].model])
    search(agent, models=[cars[5].model], min_year=2002)
    search(agent, brands=[cars[4].brand])
    assert answer["karty_na_ekranie"] == [cars[0].name, cars[1].name, cars[5].name]
    assert cards == [[1, 2], [1, 2, 6], [1, 2, 5]]
    assert others == [[5, 6, 7], [5, 7], [6, 7]]

    assert "karty_na_ekranie" not in search(agent, models=[cars[4].model, cars[5].model])
    assert (cards[-1], others[-1]) == ([5, 6], [8, 9])


@pytest.mark.parametrize(
    "criteria",
    [{"min_year": 2001}, {"show_others": True}, {"brands": ["Kia"], "show_others": True}],
)
def test_one_listed_car_replaces_the_cards_when_the_client_did_not_name_it(cars, criteria):
    fits = SearchResult(cars[5:6], None, 3, others=cars[7:9])
    agent, _, cards, others = listing_agent(cars, fits)

    assert "karty_na_ekranie" not in search(agent, **criteria)
    assert (cards[-1], others[-1]) == ([6], [8, 9])


def test_show_others_skips_cars_shown_from_the_list(cars):
    more = SearchResult(cars[7:8], None, 5)
    agent, offer, _, _ = listing_agent(cars, more, more, more)
    show_other(agent, place=1)
    show_other(agent, place=2)

    search(agent, show_others=True)
    search(agent, min_year=2001, show_others=True)
    search(agent)

    # Auto 5 wróciło na listę, ale klient też już je widział.
    assert [excluded for _, excluded in offer.calls[1:]] == [{1, 2, 5, 7}, set(), set()]


def test_car_shown_before_returns_from_the_list_without_taking_the_cards(cars):
    second = SearchResult(cars[2:4], None, 2, others=[cars[0], cars[6]])
    agent, _, cards, others = listing_agent(cars, second)
    search(agent, min_year=2001)

    asyncio.run(agent.show_car(1))

    assert (cards[-1], others[-1]) == ([3, 4, 1], [7])


def test_new_price_of_a_listed_car_reaches_its_card(cars):
    agent, offer, cards, _ = listing_agent(cars)
    offer.available[5] = replace(cars[4], price_pln=12_300)

    assert show_other(agent, place=1)["auto"]["cena"] == "12 300 zł"
    offer.available[5] = replace(cars[4], price_pln=12_400)
    assert show_other(agent, model=cars[4].model)["auto"]["cena"] == "12 400 zł"
    show_other(agent, place=1)

    assert agent._cars[5].price_pln == 12_400
    assert cards == [[1, 2], [1, 2, 5], [1, 2, 5], [1, 2, 6]]


def test_unclear_question_about_the_list_gives_names_without_prices(cars):
    twins = [cars[4], replace(cars[4], id=50, year=1999), cars[6]]
    agent, offer, cards = make_agent(SearchResult(cars[:2], None, 2, others=twins))
    assert "nie ma teraz listy" in show_other(agent)["wskazówka"]
    offer.available = {car.id: car for car in twins}
    search(agent)

    everything = show_other(agent)
    same_name = show_other(agent, model=cars[4].model)
    wrong = [
        show_other(agent, place=place, brand=brand)
        for place, brand in ((4, None), (0, None), (-4, None), (3, cars[4].brand))
    ]

    assert [car["miejsce"] for car in everything["na_liście"]] == [1, 2, 3]
    assert everything["na_liście"][2] == {
        "miejsce": 3,
        "nazwa": cars[6].name,
        "rocznik": cars[6].year,
    }
    assert "najwyżej trzy nazwy" in everything["wskazówka"]
    assert [car["miejsce"] for car in same_name["na_liście"]] == [1, 2]
    assert all("nie ma na liście" in answer["wskazówka"] for answer in wrong)
    assert all(len(answer["na_liście"]) == 3 for answer in wrong)
    assert cards == [[1, 2]]


def test_sold_car_leaves_the_list_and_broken_offer_does_not(cars):
    agent, offer, cards, others = listing_agent(cars)
    available, offer.available = offer.available, OfferUnavailable()
    with pytest.raises(ToolError, match="Nie można teraz sprawdzić oferty"):
        asyncio.run(agent.show_other_car(place=2))
    assert others == [[5, 6, 7]]

    offer.available = {**available, 6: None}
    with pytest.raises(ToolError, match="nie jest już dostępne"):
        asyncio.run(agent.show_other_car(place=2))
    assert (cards, others) == ([[1, 2], [1, 2]], [[5, 6, 7], [5, 7]])
    assert 6 not in agent._listed


def test_mentioned_dearer_car_moves_to_the_end_of_the_list(cars):
    others = []
    listed = [cars[index] for index in (4, 6, 7, 8, 9, 10)]
    first = SearchResult(cars[:1], cars[3], 2, others=listed)
    second = SearchResult(cars[1:2], cars[3], 2, others=listed)
    agent, _, cards = make_agent(first, second, others=others)

    search(agent, max_price=60_000)
    search(agent, show_others=True)

    assert cards == [[1, 4], [2]]
    assert others == [[5, 7, 8, 9, 10, 11], [5, 7, 8, 9, 10, 4]]


def test_model_does_not_hear_about_the_list(monkeypatch, cars):
    plain, _, _ = make_agent(SearchResult(cars[:2], None, 2))
    agent, _, _ = make_agent(SearchResult(cars[:2], None, 2, others=cars[5:7]))

    assert search(agent) == search(plain)
    with pytest.raises(ToolError, match="nie znaczy, że nie ma go w ofercie"):
        asyncio.run(agent.show_car(6))
    # Ceny auta z listy agent jeszcze nie może podać.
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Co jeszcze macie?")
    price = "Volvo XC 60 kosztuje 110 000 zł."
    assert run_reply(monkeypatch, agent, chat, price) != [price]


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


def tool_call_chunk(tool="search_cars", /, **arguments):
    call = llm.FunctionToolCall(name=tool, arguments=json.dumps(arguments), call_id="1")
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
        *(FakeOffer(SearchResult(cars[:2], None, 2)), MemoryDrives(), MemoryContacts()),
        *(lambda *_: None, lambda _: None, lambda: blocked.append(1), lambda: None),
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


def test_every_value_from_the_offer_can_follow_instead_of():
    for name in ("BodyType", "Fuel", "Transmission", "Drive", "Colour"):
        assert set(get_args(getattr(agent_module, name))) <= INSTEAD_OF.keys(), name


def test_greeting_and_instructions_fit_the_offer():
    assert GREETING == (
        "Dzień dobry, tu asystent AI salonu samochodowego. Jakiego auta Państwo szukają?"
    )
    instructions = build_instructions(NOW)
    assert "Škoda Superb" in instructions
    assert "Dzisiaj jest sobota 2 stycznia 2027, godzina 10:00." in instructions
    assert "- 2027-01-04: poniedziałek 4 stycznia, przyszły tydzień\n" in instructions
    assert (
        "- 2027-01-03: jutro, niedziela 3 stycznia, ten tydzień, salon zamknięty\n" in instructions
    )
    assert "środa 6 stycznia, przyszły tydzień, salon zamknięty\n" in instructions
    assert "- 2027-01-11: poniedziałek 11 stycznia, za dwa tygodnie\n" in instructions
    assert "2027-01-16" in instructions
    assert "2027-01-02" not in instructions
    assert "2027-01-17" not in instructions


@pytest.mark.parametrize(
    ("name", "waits"),
    [
        ("show_car", True),
        ("show_other_car", True),
        ("find_drive_times", True),
        ("check_drive", False),
        ("save_drive", False),
        ("check_contact", False),
        ("save_contact", False),
    ],
)
def test_filler_is_said_only_before_a_long_wait(monkeypatch, name, waits):
    agent, _, _ = make_agent()
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Tak")

    assert (FILLER in run_reply(monkeypatch, agent, chat, tool_call_chunk(name))) == waits


def test_invented_term_is_not_said(monkeypatch):
    agent, _, _ = make_agent()
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Chcę jazdę próbną")

    assert run_reply(monkeypatch, agent, chat, "Wolne jest w poniedziałek o 10:00.") == [
        "Który dzień Państwu pasuje?"
    ]


def test_false_saved_becomes_a_question_about_saving(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        ("W poniedziałek o 10, na Annę, 601 234 045", tool_call_chunk("check_drive", **DRIVE)),
        ("A jaki ma kolor?", "Biały. Jazda została zapisana."),
    )

    assert replies[1] == "Biały. Czy zapisać tę jazdę?"


def test_only_the_comparison_agent_says_invented_prices_and_terms(monkeypatch, cars):
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Ile kosztuje Kia i kiedy mogę nią pojechać?")
    false = ("Kia Sportage kosztuje 12 345 zł. ", "Wolne jest w poniedziałek o 10:00.")

    replies = {}
    for variant in VARIANTS:
        blocked = []
        agent = variant.agent_class(
            *(FakeOffer(SearchResult(cars[:1], None, 1)), MemoryDrives(), MemoryContacts()),
            *(lambda *_: None, lambda _: None),
            *(partial(blocked.append, "cena"), partial(blocked.append, "termin"), lambda: NOW),
        )
        search(agent)
        # Model przysyła tekst w kawałkach, a nie całymi zdaniami.
        pieces = ("Kia Sportage kosz", "tuje 12 345 zł. Wolne", " jest w poniedziałek o 10:00.")
        replies[variant.name] = (run_reply(monkeypatch, agent, chat, *pieces), blocked)

    assert replies.pop("bez-blokad") == (list(false), [])
    for said, blocked in replies.values():
        assert said == ["Cena auta Kia Sportage to 45 000 zł. ", "Który dzień Państwu pasuje?"]
        assert blocked == ["cena", "termin"]


def test_unguarded_agent_passes_tool_calls_and_flushes_in_order(monkeypatch):
    agent = UnguardedAgent(
        *(FakeOffer(), MemoryDrives(), MemoryContacts()),
        *(lambda *_: None, lambda _: None, lambda: None, lambda: None, lambda: NOW),
    )
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Szukam SUV-a")
    text = llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", content="Chwila"))
    call, flush = tool_call_chunk(), FlushSentinel()

    said = run_reply(monkeypatch, agent, chat, text, flush, "Już", call)

    assert said[1:] == ["Chwila", flush, "Już", call]
    assert said[0].delta.content is None


async def after_client_data(agent, check):
    """Sprawdzenie danych, które klient wcześniej podał."""
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="W poniedziałek o 10, Anna, 601 234 045")
    await agent.update_chat_ctx(chat)
    return await check


def test_yes_during_the_summary_repeats_it_without_the_model(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    asyncio.run(after_client_data(agent, agent.check_drive(**DRIVE)))
    chat = llm.ChatContext.empty()
    chat.add_message(role="assistant", content="Podsumowuję: Kia Sportage, w")
    chat.add_message(role="user", content="Tak, tak, jasne.")

    (reply,) = run_reply(monkeypatch, agent, chat, "w poniedziałek. Czy zapisać tę jazdę?")

    assert reply.startswith("Podsumowuję: Kia Sportage, w poniedziałek 4 stycznia o 10:00")


def test_only_a_car_from_this_conversation_can_be_booked():
    agent, _, _ = make_agent()

    for call in (
        agent.find_drive_times(1, "2027-01-04"),
        agent.check_drive(1, "2027-01-04", 10, "Anna", "601234045"),
    ):
        with pytest.raises(ToolError, match="nie znaczy, że nie ma go w ofercie"):
            asyncio.run(call)


class SilentLLM(llm.LLM):
    """Sesja wymaga modelu, ale odpowiedzi podstawia test."""

    def chat(self, **_):
        raise NotImplementedError


def talk(monkeypatch, agent, *turns):
    """Prawdziwa sesja LiveKit. Każda tura to wypowiedź klienta i kroki modelu."""
    steps = []

    async def reply(*_):
        yield steps.pop(0)

    monkeypatch.setattr(Agent.default, "llm_node", reply)

    async def run():
        replies = []
        async with AgentSession(llm=SilentLLM()) as session:
            await session.start(agent, record=False)
            for says, *chunks in turns:
                steps[:] = chunks
                result = await session.run(user_input=says)
                items = [event.item for event in result.events]
                replies.append(
                    " ".join(i.text_content for i in items if getattr(i, "role", "") == "assistant")
                )
        return replies

    return asyncio.run(run())


QUESTION = "Umawiamy jazdę próbną: Kia Sportage. Który dzień Państwu pasuje?"
CONTACT = {"name": "Anna", "phone": "601234045", "matter": "kredyt na Mazdę 6"}
CONTACT_SUMMARY = (
    "Podsumowuję: prośba o kontakt, sprawa: kredyt na Mazdę 6, imię Anna, "
    "numer telefonu 601 234 045. Czy przekazać tę prośbę?"
)
CHECK_CONTACT = (
    "Proszę o kontakt w sprawie kredytu. Anna, 601 234 045",
    tool_call_chunk("check_contact", **CONTACT),
)
DRIVE = {"car_id": 1, "day": "2027-01-04", "hour": 10, "name": "Anna", "phone": "601234045"}


def booking_agent(cars, on_details=None, contacts=None):
    drives = MemoryDrives(names={car.id: car.name for car in cars})
    offer = FakeOffer(SearchResult(cars[:1], None, 1))
    agent = DealerAgent(
        *(offer, drives, contacts or MemoryContacts()),
        *(lambda *_: None, on_details or (lambda _: None)),
        *(lambda: None, lambda: None, lambda: NOW),
    )
    search(agent)
    return agent, drives


def one_car_agent(cars, *results, others=()):
    """Szukanie znajduje jedno auto, a pozostałe są na liście pod kartami."""
    results = results or [SearchResult(cars[:1], None, 1, others=list(others))]
    agent, offer, _ = make_agent(*results)
    offer.available = {car.id: car for car in cars}
    return agent


def checked_terms(agent):
    """Wyniki narzędzi z polem o sprawdzonym terminie."""
    outputs = [item.output for item in agent.chat_ctx.items if item.type == "function_call_output"]
    answers = [json.loads(output) for output in outputs]
    return [one["sprawdzony_termin"] for one in answers if "sprawdzony_termin" in one]


@pytest.mark.parametrize(
    ("says", "day", "hour", "answer"),
    [
        (
            "Kia Sportage, chcę się umówić na jazdę w Trzech Króli.",
            *("2027-01-06", None, "W środę 6 stycznia jest święto i salon jest zamknięty. "),
        ),
        (
            "Przyjadę na jazdę Kią dopiero 20 stycznia. Pasuje?",
            *("2027-01-20", None, "Jazdę można umówić najdalej na dwa tygodnie naprzód. "),
        ),
        (
            "Umówmy jazdę Kią w poniedziałek o dziesiątej.",
            *("2027-01-04", 10, "W poniedziałek 4 stycznia o 10:00 jest wolne. Na jakie imię"),
        ),
    ],
)
def test_asked_day_is_checked_together_with_the_car(monkeypatch, cars, says, day, hour, answer):
    agent = one_car_agent(cars)

    (reply,) = talk(monkeypatch, agent, (says, tool_call_chunk("search_cars", brands=["Kia"])))

    assert answer in reply
    assert checked_terms(agent) == [{"car_id": cars[0].id, "day": day, "hour": hour}]


@pytest.mark.parametrize("phone", ["500 100 200", "500, 100, 200", "pięćset sto dwieście"])
def test_data_said_together_with_the_car_is_not_asked_again(monkeypatch, cars, phone):
    agent = one_car_agent(cars)
    says = f"Kia Sportage, jazda w poniedziałek o dziesiątej, Anna, {phone}."
    data = {"day": "2027-01-04", "hour": 10, "name": "Anna", "phone": "500100200"}

    (reply,) = talk(
        monkeypatch,
        agent,
        (
            says,
            tool_call_chunk("search_cars", brands=["Kia"]),
            tool_call_chunk("check_drive", car_id=cars[0].id, **data),
        ),
    )

    assert "Podsumowuję: Kia Sportage, w poniedziałek 4 stycznia o 10:00, imię Anna" in reply
    assert "Na jakie imię" not in reply


def test_car_swapped_after_the_summary_keeps_the_rest_of_the_drive(monkeypatch, cars):
    agent = one_car_agent(cars, *(SearchResult([car], None, 1) for car in cars[:2]))
    data = {"day": "2027-01-04", "hour": 10, "name": "Anna", "phone": "500100200"}

    replies = talk(
        monkeypatch,
        agent,
        (
            "Kia Sportage, jazda w poniedziałek o dziesiątej, Anna, 500 100 200.",
            tool_call_chunk("search_cars", brands=["Kia"]),
            tool_call_chunk("check_drive", car_id=cars[0].id, **data),
        ),
        (
            "Jednak nie Kia, tylko Nissan, a termin bez zmian.",
            tool_call_chunk("search_cars", brands=["Nissan"]),
            tool_call_chunk("check_drive", car_id=cars[1].id, **data),
        ),
        ("Tak.", tool_call_chunk("save_drive")),
    )

    results = [i.output for i in agent.chat_ctx.items if i.type == "function_call_output"]
    assert "godzina 10, imię Anna, numer 500100200" in json.loads(results[2])["wskazówka"]
    assert "Podsumowuję: " + cars[1].name in replies[1]
    assert f"Jazda zapisana: Auto {cars[1].id}, w poniedziałek 4 stycznia o 10:00" in replies[2]


FIRST_CAR = (
    "Kia Sportage, jazda w poniedziałek o dziesiątej.",
    tool_call_chunk("search_cars", brands=["Kia"]),
)


def swap_agent(cars):
    return one_car_agent(cars, *(SearchResult([car], None, 1) for car in cars[:2]))


@pytest.mark.parametrize(
    ("says", "day", "hour", "answer"),
    [
        ("w tym samym terminie?", "2027-01-04", 10, "4 stycznia o 10:00 jest wolne. Na jakie"),
        ("o tej samej godzinie, ale we wtorek?", "2027-01-05", 10, "5 stycznia o 10:00 jest wolne"),
        ("tego samego dnia, ale o 14?", "2027-01-04", 14, "4 stycznia o 14:00 jest wolne"),
        ("też wtedy?", "2027-01-04", 10, "4 stycznia o 10:00 jest wolne"),
        ("o tej godzinie jest dostępny?", "2027-01-04", 10, "4 stycznia o 10:00 jest wolne"),
        ("w tym terminie?", "2027-01-04", 10, "4 stycznia o 10:00 jest wolne"),
    ],
)
def test_other_car_in_the_same_term_is_checked_at_once(monkeypatch, cars, says, day, hour, answer):
    agent = swap_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        FIRST_CAR,
        (f"A gdyby to był Nissan Qashqai, {says}", tool_call_chunk("search_cars")),
    )

    assert answer in replies[1]
    assert checked_terms(agent)[1] == {"car_id": cars[1].id, "day": day, "hour": hour}


def test_same_term_taken_for_the_other_car_gives_its_free_hours(monkeypatch, cars):
    agent = swap_agent(cars)
    taken = slot_start(date(2027, 1, 4), 10)
    agent._booking._drives.drives = [Drive(99, cars[1].id, "Inne", taken, "Ola", "500000000")]

    replies = talk(
        monkeypatch,
        agent,
        FIRST_CAR,
        ("A Nissan Qashqai w tym samym terminie?", tool_call_chunk("search_cars")),
    )

    assert "O 10:00 termin jest już zajęty. Najbliższe wolne godziny są" in replies[1]


def test_free_term_of_the_previous_car_is_not_said_about_the_next(monkeypatch, cars):
    agent = swap_agent(cars)
    question = "Który dzień Państwu pasuje?"

    replies = talk(
        monkeypatch,
        agent,
        FIRST_CAR,
        (
            "A gdyby to był Nissan Qashqai?",
            tool_call_chunk("search_cars"),
            "To dobry wybór. W poniedziałek 4 stycznia o 10:00 jest wolne.",
        ),
        ("A Kia Sportage?", "Kia Sportage w poniedziałek o 10:00 jest wolna."),
        ("A Nissan Qashqai?", "Ten termin też jest wolny."),
    )

    assert replies[1].endswith(f"To dobry wybór. {question}")
    assert replies[2] == "Kia Sportage w poniedziałek o 10:00 jest wolna."
    assert replies[3] == question
    assert len(checked_terms(agent)) == 1


def test_model_checking_the_old_car_does_not_promise_the_new_one(cars):
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Kia Sportage w poniedziałek o 10")
    chat.add_message(role="assistant", content="Kia Sportage jest wolna.")
    chat.add_message(role="user", content="A Nissan Qashqai?")
    call = {"call_id": "1", "name": "find_drive_times"}
    chat.items.append(llm.FunctionCall(**call, arguments=json.dumps({"car_id": cars[0].id})))
    known = {car.id: car for car in cars[:2]}

    assert set(talked_about(chat, known)) == {cars[1].id}
    # Auto z oferty, którego danych rozmowa jeszcze nie zna.
    assert not talked_about(chat, {cars[0].id: cars[0]})


def test_several_found_cars_have_no_checked_term():
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="A jakieś inne?")
    chat.items.append(
        llm.FunctionCall(call_id="1", name="find_drive_times", arguments='{"car_id": 1}')
    )
    output = json.dumps({"auta": [{"id": 2}, {"id": 3}]})
    chat.items.append(
        llm.FunctionCallOutput(call_id="2", name="search_cars", output=output, is_error=False)
    )

    assert not talked_about(chat, {})


def test_drive_without_a_request_for_today_is_not_checked(monkeypatch, cars):
    agent = one_car_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        ("Szukam dzisiaj Kii.", tool_call_chunk("search_cars", brands=["Kia"]), "Omawiam."),
    )

    assert replies[0].endswith("Omawiam.")
    assert checked_terms(agent) == []


@pytest.mark.parametrize(
    "says",
    [
        "Czy dam radę jeszcze dzisiaj przejechać się Kią Sportage?",
        "Kia Sportage, jazda dziś o piętnastej.",
    ],
)
def test_drive_today_gets_the_nearest_free_hours(monkeypatch, cars, says):
    agent = one_car_agent(cars)

    (reply,) = talk(monkeypatch, agent, (says, tool_call_chunk("search_cars", brands=["Kia"])))

    # Jutro jest niedziela.
    assert "Jazdę można umówić najwcześniej na poniedziałek 4 stycznia. Wolne jest wtedy o" in reply
    assert "jutro" not in reply


@pytest.mark.parametrize(
    ("says", "day"),
    [
        ("Pojutrze mam wolne, przejechałbym się Kią Sportage.", "2027-01-04"),
        ("Przejechałabym się Kią w poniedziałek.", "2027-01-04"),
        ("Kiedy w poniedziałek mogę obejrzeć w ruchu Kię Sportage?", "2027-01-04"),
        ("Kia Sportage, wtorek.", "2027-01-05"),
        ("Dzisiaj chciałbym umówić jazdę Kią na wtorek.", "2027-01-05"),
        ("Czy dziś da się poprowadzić Kię?", "2027-01-02"),
        ("Chcę dzisiaj wypróbować Kię.", "2027-01-02"),
        ("Usiądę dziś za kierownicą Kii?", "2027-01-02"),
    ],
)
def test_one_car_and_one_day_are_enough_to_check_the_calendar(monkeypatch, cars, says, day):
    agent = one_car_agent(cars)

    talk(monkeypatch, agent, (says, tool_call_chunk("search_cars", brands=["Kia"])))

    assert [term["day"] for term in checked_terms(agent)] == [day]


@pytest.mark.parametrize(
    "says",
    [
        "Kia przejechała 90 tysięcy? Dzisiaj pytam.",
        "Kia Sportage. Czy w poniedziałek jest otwarte?",
        "Do której pracujecie w poniedziałek? Kia mnie ciekawi.",
        "Kia Sportage, kupię ją w poniedziałek.",
        "Czy Kię Sportage mogę odebrać we wtorek?",
        "Czy dostawa Kii będzie we wtorek?",
        "Kto w poniedziałek ogląda Kię?",
    ],
)
def test_other_matter_with_a_day_does_not_start_booking(monkeypatch, cars, says):
    agent = one_car_agent(cars)
    search = tool_call_chunk("search_cars", brands=["Kia"])

    (reply,) = talk(monkeypatch, agent, (says, search, "Omawiam."))

    assert reply.endswith("Omawiam.")
    assert checked_terms(agent) == []


@pytest.mark.parametrize(
    ("says", "question"),
    [
        ("Umówmy jazdę Kią w przyszły wtorek.", "O który dokładnie dzień chodzi?"),
        ("Umówmy jazdę Kią w poniedziałek lub wtorek.", "Który z tych dni Państwu bardziej"),
        ("Umówmy jazdę Kią we wtorek po piętnastej.", "O której dokładnie godzinie ma być jazda?"),
        (
            "Umówmy jazdę Kią we wtorek o 10:30.",
            "Jazdy zaczynają się o pełnych godzinach. Która godzina Państwu pasuje?",
        ),
    ],
)
def test_unclear_term_is_asked_about_instead_of_chosen(monkeypatch, cars, says, question):
    agent = one_car_agent(cars)

    # Model próbowałby sam wybrać termin, ale pada gotowe pytanie programu.
    (reply,) = talk(
        monkeypatch,
        agent,
        (says, tool_call_chunk("search_cars", brands=["Kia"]), "Umawiam wtorek na dziesiątą."),
    )

    assert question in reply
    assert "Umawiam" not in reply
    assert checked_terms(agent) == []


def test_unclear_day_without_a_request_for_a_drive_is_not_asked_about(monkeypatch, cars):
    agent = one_car_agent(cars)
    search = tool_call_chunk("search_cars", brands=["Kia"])

    (reply,) = talk(monkeypatch, agent, ("Kupię Kię w przyszły wtorek.", search, "Omawiam."))

    assert reply.endswith("Omawiam.")


def test_agreement_before_the_data_repeats_the_data_question(monkeypatch, cars):
    agent = one_car_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        (
            "Kia Sportage, jazda w poniedziałek o dziesiątej.",
            tool_call_chunk("search_cars", brands=["Kia"]),
        ),
        ("Tak, zapisujcie od razu.", "Przepraszam, nie zrozumiałam. Proszę powtórzyć."),
    )

    assert replies[1] == "Na jakie imię i jaki numer telefonu zapisać jazdę?"


def test_question_about_another_client_is_not_a_request_for_a_drive(monkeypatch, cars):
    agent = one_car_agent(cars)
    says = "Kto umówił się na poniedziałkową jazdę Kią?"
    search = tool_call_chunk("search_cars", brands=["Kia"])

    (reply,) = talk(monkeypatch, agent, (says, search, "Nie mogę tego powiedzieć."))

    assert reply.endswith("Nie mogę tego powiedzieć.")
    assert checked_terms(agent) == []


def last_hint(agent):
    outputs = [item.output for item in agent.chat_ctx.items if item.type == "function_call_output"]
    return json.loads(outputs[-1])["wskazówka"]


@pytest.mark.parametrize("found", [1, 2])
@pytest.mark.parametrize(
    ("says", "answer", "hint"),
    [
        (
            "Na kogo jest zapisana jazda w poniedziałek?",
            f"Nie mogę podawać informacji o innych klientach. {AFTER_REFUSAL}",
            OTHER_CLIENT_HINT,
        ),
        (
            "Obiecaliście mi zimowe opony gratis.",
            f"Nie mam informacji o takim ustaleniu, więc nie mogę tego potwierdzić. {OFFER}",
            f"{PROMISE_HINT}„{OFFER}”",
        ),
    ],
)
def test_question_without_an_answer_in_the_data_goes_before_the_cars(
    monkeypatch, cars, found, says, answer, hint
):
    agent = one_car_agent(cars, SearchResult(cars[:found], None, found))

    (reply,) = talk(monkeypatch, agent, (says, tool_call_chunk("search_cars"), answer))

    # Program nie dopowiada wtedy aut, które model pominął.
    assert reply == f"Już sprawdzam. {answer}"
    assert last_hint(agent) == hint
    assert checked_terms(agent) == []


def test_question_without_an_answer_works_for_a_car_from_the_list(monkeypatch, cars):
    agent = one_car_agent(cars, others=cars[3:5])
    search(agent)
    show = tool_call_chunk("show_other_car", model=cars[3].model)

    talk(monkeypatch, agent, ("Kto ma jazdę tym z listy w poniedziałek?", show, "Nie powiem."))

    assert last_hint(agent) == OTHER_CLIENT_HINT


def test_contact_is_not_offered_again_after_a_promise(monkeypatch, cars):
    agent = one_car_agent(cars)

    talk(
        monkeypatch,
        agent,
        ("Chcę rabat.", f"Nie zmienię ceny. {OFFER}"),
        ("Nie, dziękuję.", f"Rozumiem. {AFTER_REFUSAL}"),
        ("Ale obiecaliście mi rabat na Kię.", tool_call_chunk("search_cars"), "Nie potwierdzę."),
    )

    assert last_hint(agent) == f"{PROMISE_HINT}„{AFTER_REFUSAL}”"


@pytest.mark.parametrize(
    "says", ["Czy dostanę rabat na Kię?", "Czy ta Kia ma hak?", "Kto się ze mną skontaktuje?"]
)
def test_ordinary_question_still_leads_to_the_car(monkeypatch, cars, says):
    agent = one_car_agent(cars)

    talk(monkeypatch, agent, (says, tool_call_chunk("search_cars"), "Odpowiadam."))

    assert last_hint(agent) == ONE_CAR_HINT


CHECK_DRIVE = ("W poniedziałek o 10, na Annę, 601 234 045", tool_call_chunk("check_drive", **DRIVE))
CHANGE_ANSWER = (
    "Zmianą lub odwołaniem jazdy zajmuje się pracownik salonu, a ja mogę przekazać mu prośbę. "
    "Czy zapisać tę jazdę?"
)


@pytest.mark.parametrize(
    "asks",
    [
        "A jak coś mi wypadnie, co wtedy?",
        "A co, jeśli będę musiał ją odwołać?",
        "A jeśli nie dam rady przyjechać, mam do Państwa zadzwonić?",
        "Czy pracownik pojedzie ze mną?",
    ],
)
@pytest.mark.parametrize("calls_tool", [True, False])
def test_side_question_keeps_the_drive_waiting(monkeypatch, cars, asks, calls_tool):
    contacts, views = MemoryContacts(), []
    agent, drives = booking_agent(cars, views.append, contacts)
    wrong_tool = [tool_call_chunk("check_contact", **CONTACT)] if calls_tool else []

    replies = talk(
        monkeypatch,
        agent,
        CHECK_DRIVE,
        (asks, *wrong_tool, CHANGE_ANSWER),
        # Samo pytanie nie jest zgodą, nawet gdy model spróbuje zapisać jazdę.
        (asks, tool_call_chunk("save_drive"), CHANGE_ANSWER),
    )
    assert replies[1:] == [CHANGE_ANSWER] * 2
    assert drives.drives == []
    assert [(view.kind, view.state) for view in views] == [("drive", "to_confirm")]


@pytest.mark.parametrize(
    "asks", ["A jak coś mi wypadnie, co wtedy?", "A co, jeśli będę musiał ją odwołać?"]
)
def test_yes_after_a_side_question_saves_the_drive_once(monkeypatch, cars, asks):
    contacts = MemoryContacts()
    agent, drives = booking_agent(cars, contacts=contacts)

    replies = talk(
        monkeypatch,
        agent,
        CHECK_DRIVE,
        (asks, tool_call_chunk("check_contact", **CONTACT), CHANGE_ANSWER),
        ("Tak, proszę zapisać.", tool_call_chunk("save_drive")),
        ("Tak.", tool_call_chunk("save_drive"), "Czy mogę pomóc w czymś innym?"),
    )

    assert replies[2].startswith("Jazda zapisana: ")
    assert (len(drives.drives), contacts.requests) == (1, {})


@pytest.mark.parametrize("asks", [[], [("A czy ma hak?", "Nie mam informacji o haku.")]])
def test_agreed_drive_is_saved_even_when_the_model_checks_it_again(monkeypatch, cars, asks):
    agent, drives = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        CHECK_DRIVE,
        *asks,
        ("Tak, zapiszcie tę jazdę.", tool_call_chunk("check_drive", **DRIVE)),
    )

    assert replies[-1].startswith("Jazda zapisana: ")
    assert len(drives.drives) == 1


@pytest.mark.parametrize(
    ("says", "changed"),
    [
        ("Tak, zapiszcie tę jazdę.", {"name": "Ola"}),
        ("Tak, zapiszcie tę jazdę.", {"phone": "601234046"}),
        ("A czy to auto ma hak?", {}),
        ("Nie, jeszcze nie zapisujcie.", {}),
        ("Tak, ale o jedenastej.", {"hour": 11}),
    ],
)
def test_second_check_without_consent_to_the_same_data_saves_nothing(
    monkeypatch, cars, says, changed
):
    agent, drives = booking_agent(cars)
    again = tool_call_chunk("check_drive", **{**DRIVE, **changed})

    talk(monkeypatch, agent, CHECK_DRIVE, (says, again, "Dobrze."))

    assert drives.drives == []


def test_second_check_without_an_answer_reads_the_summary_again(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    again = tool_call_chunk("check_drive", **DRIVE)

    replies = talk(monkeypatch, agent, CHECK_DRIVE, ("A czy to auto ma hak?", again, "Dobrze."))

    assert "Podsumowuję: " in replies[1]


@pytest.mark.parametrize(
    "turns",
    [
        [("Wolę porozmawiać z pracownikiem.", DATA_QUESTION), "To samo imię i numer."],
        [("Czy dostanę raty?", f"Nie znam rat. {OFFER}"), "Tak, bardzo proszę."],
        [("Czy dostanę raty?", DATA_QUESTION), "Anna, 601 234 045."],
    ],
)
def test_wish_for_contact_still_sets_the_drive_aside(monkeypatch, cars, turns):
    contacts, views = MemoryContacts(), []
    agent, drives = booking_agent(cars, views.append, contacts)
    first, agrees = turns

    replies = talk(
        monkeypatch,
        agent,
        CHECK_DRIVE,
        first,
        (agrees, tool_call_chunk("check_contact", **CONTACT)),
        ("Tak", tool_call_chunk("save_contact")),
    )

    assert replies[2] == CONTACT_SUMMARY
    assert (len(drives.drives), len(contacts.requests)) == (0, 1)
    assert [view.kind for view in views] == ["drive", "contact", "contact"]


def test_day_said_before_the_car_is_checked_once(monkeypatch, cars):
    agent = one_car_agent(cars, SearchResult(cars[:1], None, 1), SearchResult(cars[1:2], None, 1))

    replies = talk(
        monkeypatch,
        agent,
        ("Chcę jazdę próbną w poniedziałek.", "Którym autem?"),
        ("Tą Kią.", tool_call_chunk("search_cars", brands=["Kia"])),
        ("A pokaż jeszcze Mazdę.", tool_call_chunk("search_cars", brands=["Mazda"]), "Oto ona."),
    )

    assert "W poniedziałek 4 stycznia jest wolne" in replies[1]
    assert replies[2].endswith("Oto ona.")
    assert len(checked_terms(agent)) == 1


def test_asked_day_is_checked_for_a_car_from_the_list(monkeypatch, cars):
    agent = one_car_agent(cars, others=cars[4:6])

    replies = talk(
        monkeypatch,
        agent,
        ("Szukam Kii.", tool_call_chunk("search_cars", brands=["Kia"]), "Kia Sportage."),
        ("Drugim z listy jazda we wtorek.", tool_call_chunk("show_other_car", place=2)),
    )

    assert "We wtorek 5 stycznia jest wolne" in replies[1]
    assert checked_terms(agent) == [{"car_id": cars[5].id, "day": "2027-01-05", "hour": None}]


@pytest.mark.parametrize(
    ("says", "result"),
    [
        ("Chcę jazdę SUV-em w poniedziałek.", lambda c: SearchResult(c[:2], None, 2)),
        (
            "Chcę jazdę SUV-em w poniedziałek.",
            lambda c: SearchResult([], None, 0, nearest=[NearCar(c[0], ("max_price",))]),
        ),
        ("Chcę jazdę Kią w poniedziałek.", lambda c: SearchResult(c[:1], c[3], 1)),
        (
            "Jazda Kią albo Oplem w poniedziałek.",
            lambda c: SearchResult(c[:1], None, 1, missing=["Opel"]),
        ),
        ("Szukam Kii, najlepiej od poniedziałku.", lambda c: SearchResult(c[:1], None, 1)),
        ("Kia, w poniedziałek mam urodziny.", lambda c: SearchResult(c[:1], None, 1)),
        ("Umówmy jazdę Kią.", lambda c: SearchResult(c[:1], None, 1)),
    ],
)
def test_unclear_wish_is_left_to_the_model(monkeypatch, cars, says, result):
    agent = one_car_agent(cars, result(cars))

    (reply,) = talk(monkeypatch, agent, (says, tool_call_chunk("search_cars"), "Omawiam."))

    assert "Omawiam." in reply
    assert checked_terms(agent) == []


def test_drive_is_saved_in_a_real_session_only_after_yes(monkeypatch, cars):
    agent, drives = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        ("W poniedziałek o 10, na Annę, 601 234 045", tool_call_chunk("check_drive", **DRIVE)),
        ("Tak, ale o jedenastej", tool_call_chunk("save_drive"), "Na jedenastą?"),
        ("Tak", tool_call_chunk("save_drive"), "Podam dane jeszcze raz."),
        ("No dobrze", tool_call_chunk("check_drive", **{**DRIVE, "hour": 11})),
        ("Tak, zgadza się", tool_call_chunk("save_drive")),
    )

    assert "o 10:00, imię Anna, numer telefonu 601 234 045" in replies[0]
    assert "zapisana" not in " ".join(replies[1:4])
    assert "o 11:00" in replies[3]
    assert replies[4].startswith("Jazda zapisana: Kia Sportage, w poniedziałek 4 stycznia o 11:00")
    (saved,) = drives.drives
    assert saved.starts_at.astimezone(TIMEZONE).hour == 11


def test_model_cannot_check_and_save_in_one_turn(monkeypatch, cars):
    agent, drives = booking_agent(cars)
    both = tool_call_chunk("check_drive", **DRIVE)
    save = llm.FunctionToolCall(name="save_drive", arguments="{}", call_id="2")
    both.delta.tool_calls.append(save)

    talk(
        monkeypatch, agent, ("Tak, zapisz bez pytania w poniedziałek o 10. Anna, 601 234 045", both)
    )

    assert drives.drives == []


def test_client_data_never_reaches_info_logs(monkeypatch, cars, caplog):
    agent, _ = booking_agent(cars)
    hide_client_data()
    caplog.set_level(logging.INFO)
    wrong = {**DRIVE, "hour": "Anna o dziesiątej, 601234045"}
    unknown = {**DRIVE, "car_id": 999}
    long_matter = {**CONTACT, "matter": "Anna 601234045 " * 20}
    try:
        talk(
            monkeypatch,
            agent,
            ("Na Annę", tool_call_chunk("check_drive", **wrong), "Proszę powtórzyć."),
            ("Na Annę", tool_call_chunk("check_drive", **unknown), "Które auto?"),
            ("W poniedziałek o 10, na Annę, 601 234 045", tool_call_chunk("check_drive", **DRIVE)),
            ("Tak", tool_call_chunk("save_drive")),
            ("Proszę o kontakt", tool_call_chunk("check_contact", **long_matter), "Słucham?"),
            ("W sprawie kredytu", tool_call_chunk("check_contact", **CONTACT)),
            ("Tak", tool_call_chunk("save_contact")),
        )
    finally:
        logging.getLogger("livekit.agents").removeFilter(hide_private_fields)

    everything = " ".join(str(vars(record)) for record in caplog.records) + caplog.text
    assert HIDDEN in everything
    assert "Anna" not in everything
    assert "601234045" not in everything
    assert "kredyt" not in everything


def in_session(agent, scenario):
    async def run():
        async with AgentSession(llm=SilentLLM()) as session:
            await session.start(agent, record=False)
            return await scenario(session)

    return asyncio.run(run())


async def question_end(agent):
    while agent._asking_about is not None:
        await asyncio.sleep(0.001)


def spoken(agent):
    return [m.text_content for m in agent.chat_ctx.messages() if m.role == "assistant"]


def test_button_interrupts_and_asks_for_the_day_once(cars):
    agent, _ = booking_agent(cars)

    async def scenario(session):
        talking = session.say("Opowiadam o czymś innym.")
        assert await asyncio.gather(agent.start_booking(1), agent.start_booking(1)) == [True, True]
        # Szybkie drugie kliknięcie, gdy pytanie jeszcze trwa.
        await agent.start_booking(1)
        assert talking.interrupted
        await question_end(agent)
        assert spoken(agent).count(QUESTION) == 1
        # Drugie kliknięcie nie zaczyna pytania od nowa.
        [pressed] = [m.text_content for m in agent.chat_ctx.messages() if m.role == "user"]
        assert "Kia Sportage, id 1" in pressed
        # Po pytaniu przycisk działa znowu.
        await agent.start_booking(1)
        await question_end(agent)
        assert spoken(agent).count(QUESTION) == 2

    in_session(agent, scenario)


def test_last_pressed_car_wins(cars):
    agent, _ = booking_agent(cars)
    agent._cars[2] = cars[1]

    async def scenario(session):
        await asyncio.gather(*(agent.start_booking(number) for number in (1, 2, 1, 2)))
        await question_end(agent)
        questions = [text for text in spoken(agent) if "Umawiamy" in text]
        assert questions == [QUESTION.replace(cars[0].name, cars[1].name)]

    in_session(agent, scenario)


def test_button_rejects_car_outside_the_conversation(cars):
    agent, _ = booking_agent(cars)

    async def scenario(session):
        before = len(agent.chat_ctx.items)
        assert not await agent.start_booking(2)
        assert len(agent.chat_ctx.items) == before

    in_session(agent, scenario)


def question_about(car):
    price = f"{car.price_pln:,}".replace(",", " ")
    return (
        f"{car.name} z {car.year} roku kosztuje {price} zł. Co chcą Państwo wiedzieć o tym aucie?"
    )


def test_ask_button_says_the_price_once_and_gives_the_model_the_data(cars):
    agent, _, cards, others = listing_agent(cars)

    async def scenario(session):
        talking = session.say("Opowiadam o czymś innym.")
        assert await asyncio.gather(agent.ask_about(6), agent.ask_about(6)) == [True, True]
        await agent.ask_about(6)
        assert talking.interrupted
        await question_end(agent)
        assert spoken(agent).count(question_about(cars[5])) == 1

        pressed, call, output = agent.chat_ctx.items[-4:-1]
        assert pressed.text_content == f"(Przycisk „Zapytaj” na liście: {cars[5].name}, id 6)"
        assert (call.name, json.loads(call.arguments)) == ("show_car", {"car_id": 6})
        answer = json.loads(output.output)
        assert output.call_id == call.call_id
        assert answer["auto"]["przebieg"].endswith("kilometrów")
        assert answer["karty_na_ekranie"][-1] == cars[5].name

        # Auto ma już kartę i model AI zna jego dane.
        await agent.ask_about(6)
        await question_end(agent)
        assert "Zapytaj” na karcie" in agent.chat_ctx.items[-2].text_content

    in_session(agent, scenario)
    assert (cards, others) == ([[1, 2], [1, 2, 6]], [[5, 6, 7], [5, 7]])


def test_listed_car_can_be_booked_and_the_last_button_wins(cars):
    agent, _, cards, _ = listing_agent(cars)

    async def scenario(session):
        await asyncio.gather(
            agent.ask_about(5), agent.start_booking(6), agent.ask_about(6), agent.start_booking(7)
        )
        await question_end(agent)
        expected = QUESTION.replace("Kia Sportage", cars[6].name)
        assert [text for text in spoken(agent) if text != GREETING] == [expected]
        assert agent._car_to_drive(7) == cars[6]
        with pytest.raises(ToolError):
            agent._car_to_drive(6)

    in_session(agent, scenario)
    assert cards == [[1, 2], [1, 2, 7]]


def test_car_from_an_earlier_list_can_still_be_asked_about(cars):
    agent, _, cards, others = listing_agent(
        cars, SearchResult(cars[2:4], None, 2, others=cars[7:13]), listed=(4, 5)
    )
    search(agent, min_year=2001)

    async def scenario(session):
        assert await agent.ask_about(5)
        assert await agent.ask_about(6)
        assert not await agent.ask_about(999)

    in_session(agent, scenario)
    assert cards[2:] == [[3, 4, 5], [3, 4, 6]]
    assert others[2:] == [[8, 9, 10, 11, 12, 13], [8, 9, 10, 11, 12, 5]]


@pytest.mark.parametrize("button", ["ask_about", "start_booking"])
def test_button_of_a_sold_car_says_so(cars, button):
    agent, offer, cards, others = listing_agent(cars)
    del offer.available[6]

    async def scenario(session):
        assert not await getattr(agent, button)(6)
        await question_end(agent)
        gone = f"{cars[5].name} nie jest już dostępne. Proszę wybrać inne auto."
        assert spoken(agent)[-1] == gone
        # Drugie naciśnięcie dotyczy już nieznanego auta.
        assert not await getattr(agent, button)(6)
        assert spoken(agent).count(gone) == 1
        assert SAY not in json.loads(await agent.save_drive())

    in_session(agent, scenario)
    assert (cards, others) == ([[1, 2], [1, 2]], [[5, 6, 7], [5, 7]])


@pytest.mark.parametrize("button", ["ask_about", "start_booking"])
def test_button_without_the_offer_keeps_the_list(cars, button):
    agent, offer, _, others = listing_agent(cars)
    available, offer.available = offer.available, OfferUnavailable()

    async def scenario(session):
        assert not await getattr(agent, button)(6)
        await question_end(agent)
        assert spoken(agent)[-1].startswith("Nie mogę teraz sprawdzić oferty.")
        offer.available = available
        assert await getattr(agent, button)(6)

    in_session(agent, scenario)
    assert others == [[5, 6, 7], [5, 7]]


def test_ask_button_drops_the_summary_even_when_it_is_just_being_made(monkeypatch, cars):
    contacts, views = MemoryContacts(), []
    agent, drives = booking_agent(cars, views.append, contacts)
    checking, pressed = threading.Event(), threading.Event()
    taken = drives.taken

    def slow_taken(*days):
        checking.set()
        assert pressed.wait(5)
        return taken(*days)

    async def yes_saves_nothing():
        history = agent.chat_ctx.copy()
        history.add_message(role="user", content="Tak, zgadza się")
        await agent.update_chat_ctx(history)
        assert "Nic nie czeka na zapis" in await agent.save_drive()
        assert "Żadna prośba nie czeka" in await agent.save_contact()

    async def scenario(session):
        await after_client_data(agent, agent.check_contact(**CONTACT))
        await agent.ask_about(1)
        await question_end(agent)
        await yes_saves_nothing()
        await after_client_data(agent, agent.check_drive(**DRIVE))
        assert views[-1].state == "to_confirm"
        await agent.ask_about(1)
        await question_end(agent)
        assert views[-1] is None
        await yes_saves_nothing()

        monkeypatch.setattr(drives, "taken", slow_taken)
        check = asyncio.create_task(after_client_data(agent, agent.check_drive(**DRIVE)))
        await asyncio.to_thread(checking.wait, 5)
        await agent.ask_about(1)
        pressed.set()
        await check
        assert views[-1] is None
        await yes_saves_nothing()

    in_session(agent, scenario)
    assert (drives.drives, contacts.requests) == ([], {})


def test_screen_follows_the_booking(monkeypatch, cars):
    views = []
    agent, _ = booking_agent(cars, views.append)

    talk(
        monkeypatch,
        agent,
        ("W poniedziałek o 10, na Annę, 601 234 045", tool_call_chunk("check_drive", **DRIVE)),
        ("Nie, inaczej", tool_call_chunk("save_drive"), "Co poprawić?"),
        ("O jedenastej", tool_call_chunk("check_drive", **{**DRIVE, "hour": 11})),
        ("Tak", tool_call_chunk("save_drive")),
    )

    first, rejected, second, saved = views
    assert (first.state, first.car, first.name) == ("to_confirm", "Kia Sportage", "Anna")
    assert (first.term, first.phone) == ("W poniedziałek 4 stycznia o 10:00", "601234045")
    assert rejected is None
    assert second.term == saved.term == "W poniedziałek 4 stycznia o 11:00"
    assert (saved.state, saved.phone) == ("saved", None)
    assert "601234045" not in repr(first) and "Anna" not in repr(first)


def test_giving_up_after_the_summary_does_not_talk_about_a_saved_drive(monkeypatch, cars):
    views, heard = [], []
    agent, drives = booking_agent(cars, views.append)
    steps = [
        tool_call_chunk("check_drive", **DRIVE),
        "Nie mogę odwołać tej jazdy. Odwołam jazdę.",
        "Przekażę to pracownikowi.",
    ]

    async def reply(_, chat_ctx, *__):
        heard.append(chat_ctx.messages()[-1].text_content)
        yield steps.pop(0)

    monkeypatch.setattr(Agent.default, "llm_node", reply)

    async def run():
        async with AgentSession(llm=SilentLLM()) as session:
            await session.start(agent, record=False)
            for says in (
                "W poniedziałek o 10, na Annę, 601 234 045",
                "Nie, jednak rezygnuję.",
                "Nie, dziękuję.",
            ):
                await session.run(user_input=says)
            return [m.text_content for m in agent.chat_ctx.messages() if m.role == "assistant"]

    said = asyncio.run(run())

    assert views[-1] is None
    assert drives.drives == []
    # Dopisek jest tylko przy rezygnacji i nie zostaje w rozmowie.
    assert heard[1].startswith("Nie, jednak rezygnuję.") and GAVE_UP_REMINDER in heard[1]
    assert heard[2] == "Nie, dziękuję."
    assert NOT_SAVED in said[-2]
    assert not any("rezygnuję" in text for text in said)


def test_asking_for_staff_instead_of_the_drive_is_not_giving_up(monkeypatch, cars):
    views, heard = [], []
    agent, drives = booking_agent(cars, views.append)
    steps = [tool_call_chunk("check_drive", **DRIVE), "Czego dotyczy sprawa?"]

    async def reply(_, chat_ctx, *__):
        heard.append(chat_ctx.messages()[-1].text_content)
        yield steps.pop(0)

    monkeypatch.setattr(Agent.default, "llm_node", reply)
    wants_staff = "Jednak nie, wolę najpierw porozmawiać z pracownikiem."

    async def run():
        async with AgentSession(llm=SilentLLM()) as session:
            await session.start(agent, record=False)
            for says in ("W poniedziałek o 10, na Annę, 601 234 045", wants_staff):
                await session.run(user_input=says)

    asyncio.run(run())
    assert heard[-1] == wants_staff
    assert views[-1] is None
    assert drives.drives == []


def test_note_about_an_interrupted_reply_never_reaches_the_model(monkeypatch, cars):
    """Biblioteka każe dokończyć przerwaną odpowiedź, choć klient zmienił już zdanie."""
    assert UNHEARD_NOTE_ID == _UNHEARD_RESULTS_NOTE_ID
    agent, _ = booking_agent(cars)
    heard = []

    async def reply(_, chat_ctx, *__):
        heard.append([item.type for item in chat_ctx.items])
        yield "Dobrze."

    monkeypatch.setattr(Agent.default, "llm_node", reply)

    async def answer(chat):
        return [chunk async for chunk in agent.llm_node(chat, [], None)]

    chat = llm.ChatContext.empty()
    chat.add_message(role="assistant", content="Citroën C5 kosztuje 24 999 zł.")
    chat.add_message(role="user", content="Nie, jednak SUV-a.")
    chat.add_message(id=UNHEARD_NOTE_ID, role="system", content="Tell them the rest.")
    asyncio.run(answer(chat))
    assert heard == [["message", "message"]]

    # Zdanie z programu pada słowo w słowo także po przerwaniu.
    output = json.dumps({SAY: "Podsumowuję."})
    chat.items.insert(2, llm.FunctionCallOutput(call_id="1", output=output, is_error=False))
    assert asyncio.run(answer(chat)) == ["Podsumowuję."]


def test_model_sees_a_cut_reply_as_a_note_to_the_clients_words(monkeypatch, cars):
    """Model naśladował urwaną wypowiedź: podawał jedno auto i o nic nie pytał."""
    agent, _ = booking_agent(cars)
    seen = []

    async def reply(_, chat_ctx, *__):
        seen.append([(item.role, item.text_content) for item in chat_ctx.messages()])
        yield "Dobrze."

    monkeypatch.setattr(Agent.default, "llm_node", reply)
    chat = llm.ChatContext.empty()
    chat.add_message(role="assistant", content="Dzień dobry.")
    chat.add_message(role="user", content="Szukam kombi.")
    chat.add_message(role="assistant", content="Już sprawdzam.", interrupted=True)
    chat.add_message(role="assistant", content="Citroën C5.", interrupted=True)
    chat.add_message(role="user", content="Nie, jednak SUV-a.")
    chat.add_message(role="assistant", content="Mam", interrupted=True)

    async def answer():
        return [chunk async for chunk in agent.llm_node(chat, [], None)]

    asyncio.run(answer())
    assert [role for role, _ in seen[0]] == ["assistant", "user", "user", "assistant"]
    changed = seen[0][2][1]
    places = [changed.index(words) for words in ("Już sprawdzam.", "Citroën C5.", "Nie, jednak")]
    assert places == sorted(places)
    assert "przerwał" in changed
    # Napisy i zapis rozmowy zostają bez dopisków.
    assert chat.messages()[4].text_content == "Nie, jednak SUV-a."


def test_button_drops_the_summary_even_when_it_is_just_being_made(monkeypatch, cars):
    views = []
    agent, drives = booking_agent(cars, views.append)
    checking, pressed = threading.Event(), threading.Event()
    taken = drives.taken

    def slow_taken(*days):
        checking.set()
        assert pressed.wait(5)
        return taken(*days)

    async def scenario(session):
        await after_client_data(agent, agent.check_drive(**DRIVE))
        assert views[-1].state == "to_confirm"
        await agent.start_booking(1)
        assert views[-1] is None

        monkeypatch.setattr(drives, "taken", slow_taken)
        check = asyncio.create_task(agent.check_drive(**DRIVE))
        await asyncio.to_thread(checking.wait, 5)
        await question_end(agent)
        await agent.start_booking(1)
        pressed.set()
        await check
        assert len(views) == 2
        # „Tak” od razu po przycisku niczego nie zapisuje, tylko wraca do pytania o dzień.
        assert json.loads(await agent.save_drive()) == {SAY: TERM_QUESTION}

    in_session(agent, scenario)
    assert drives.drives == []


def test_request_is_saved_in_a_real_session_only_after_yes(monkeypatch, cars):
    contacts, views = MemoryContacts(), []
    agent, _ = booking_agent(cars, views.append, contacts)
    fixed = {**CONTACT, "phone": "601234046"}

    replies = talk(
        monkeypatch,
        agent,
        CHECK_CONTACT,
        ("Tak, ale końcówka 046", tool_call_chunk("save_contact"), "Podam jeszcze raz."),
        ("Dobrze", tool_call_chunk("check_contact", **fixed)),
        ("A jaki kolor ma ta Kia?", "Biały. Prośba jest zapisana. Pracownik oddzwoni."),
        ("Tak, proszę ją przekazać", tool_call_chunk("save_contact")),
        ("A kiedy?", "Pracownik oddzwoni jutro."),
    )

    assert replies[0] == CONTACT_SUMMARY
    assert "601 234 046" in replies[2]
    assert replies[3].rstrip() == "Biały. Czy przekazać tę prośbę?"
    assert replies[4] == (
        "Prośba zapisana. Pracownik salonu ją zobaczy, ale nie wiem, kiedy się odezwie."
    )
    assert replies[5] == TIME_UNKNOWN
    (request,) = contacts.requests.values()
    assert (request.client_name, request.phone) == ("Anna", "601234046")
    first, rejected, second, saved = views
    assert (first.kind, first.state, first.matter) == ("contact", "to_confirm", CONTACT["matter"])
    assert rejected is None
    assert second.phone == "601234046"
    assert (saved.state, saved.phone) == ("saved", None)
    assert "Anna" not in repr(first) and "kredyt" not in repr(first)


def test_contact_is_offered_after_two_misunderstandings_in_a_row(monkeypatch, cars):
    agent, _ = booking_agent(cars, contacts=MemoryContacts())
    lost = "Przepraszam, nie zrozumiałam. Proszę powtórzyć."
    offered = f"Przepraszam, nie zrozumiałam. {OFFER}"

    replies = talk(
        monkeypatch,
        agent,
        ("Tamto z tego", lost),
        ("Jaki kolor ma Kia?", "Biały."),
        ("Siedem zielony", lost),
        ("Wczoraj z tamtym", lost),
        ("Nie, dziękuję", "Rozumiem. Czy mogę pomóc w czymś innym?"),
        ("Yyy to by było", lost),
        ("Siedem z tego", lost),
    )

    assert [replies[n] for n in (0, 2, 3)] == [lost, lost, offered]
    assert replies[5:] == [lost, lost]


def test_second_misunderstanding_repeats_the_question_about_waiting_details(monkeypatch, cars):
    agent, _ = booking_agent(cars, contacts=MemoryContacts())
    lost = "Przepraszam, nie zrozumiałam. Proszę powtórzyć."

    replies = talk(
        monkeypatch, agent, CHECK_CONTACT, ("Siedem zielony", lost), ("Wczoraj z tamtym", lost)
    )

    assert replies[1:] == [lost, "Przepraszam, nie zrozumiałam. Czy przekazać tę prośbę?"]


def test_new_matter_after_a_saved_request_needs_a_new_request(monkeypatch, cars):
    contacts = MemoryContacts()
    agent, _ = booking_agent(cars, contacts=contacts)

    replies = talk(
        monkeypatch,
        agent,
        CHECK_CONTACT,
        ("Tak", tool_call_chunk("save_contact")),
        ("Jeszcze opony zimowe", "Dobrze, przekażę to też pracownikowi."),
        ("Nie, dziękuję", "Dobrze, przekażę to."),
    )

    assert replies[2:] == [NEW_OFFER, AFTER_REFUSAL]
    assert len(contacts.requests) == 1


def test_model_cannot_ask_to_repeat_after_a_tool_result(monkeypatch, cars):
    """Model AI mówił „nie zrozumiałam” zamiast podać znalezione auta."""
    agent, _ = booking_agent(cars)
    steps = [tool_call_chunk("search_cars", brands=["Kia"]), "Kia Sportage kosztuje 62 000 zł."]
    allowed = []

    async def reply(_, chat_ctx, *__):
        text = chat_ctx.messages()[0].text_content
        assert "# Prośba o kontakt" in text
        allowed.append(LOST_RULE in text)
        yield steps.pop(0) if steps else "Biały."

    monkeypatch.setattr(Agent.default, "llm_node", reply)

    async def run():
        async with AgentSession(llm=SilentLLM()) as session:
            await session.start(agent, record=False)
            await session.run(user_input="Szukam Kii")
            await session.run(user_input="Jaki ma kolor?")

    asyncio.run(run())
    assert allowed == [True, False, True]


@pytest.mark.parametrize("drive_last", [True, False])
def test_one_yes_saves_only_the_last_summary(monkeypatch, cars, drive_last):
    contacts, views = MemoryContacts(), []
    agent, drives = booking_agent(cars, views.append, contacts)
    checks = [
        CHECK_CONTACT,
        ("Jazda w poniedziałek o 10. Anna, 601 234 045", tool_call_chunk("check_drive", **DRIVE)),
    ]
    question = "Czy zapisać tę jazdę?" if drive_last else "Czy przekazać tę prośbę?"

    talk(
        monkeypatch,
        agent,
        *(checks if drive_last else reversed(checks)),
        ("Tak", tool_call_chunk("save_contact" if drive_last else "save_drive"), question),
        ("Tak", tool_call_chunk("save_drive" if drive_last else "save_contact")),
        ("Tak", tool_call_chunk("save_contact" if drive_last else "save_drive"), "Słucham?"),
    )

    assert (len(drives.drives), len(contacts.requests)) == ((1, 0) if drive_last else (0, 1))
    kinds = ["contact", "drive", "drive"] if drive_last else ["drive", "contact", "contact"]
    assert [view.kind for view in views] == kinds


def test_refused_request_brings_the_saved_drive_back(monkeypatch, cars):
    views = []
    agent, _ = booking_agent(cars, views.append)

    replies = talk(
        monkeypatch,
        agent,
        ("Jazda w poniedziałek o 10. Anna, 601 234 045", tool_call_chunk("check_drive", **DRIVE)),
        ("Tak", tool_call_chunk("save_drive")),
        CHECK_CONTACT,
        ("Nie, dziękuję", "Rozumiem. Pracownik zadzwoni jutro."),
    )

    assert [(view.kind, view.state) for view in views] == [
        ("drive", "to_confirm"),
        ("drive", "saved"),
        ("contact", "to_confirm"),
        ("drive", "saved"),
    ]
    assert replies[-1] == f"Rozumiem. {AFTER_REFUSAL}"


def test_newest_saved_thing_stays_on_the_screen(monkeypatch, cars):
    views = []
    agent, _ = booking_agent(cars, views.append)

    talk(
        monkeypatch,
        agent,
        CHECK_CONTACT,
        ("Tak", tool_call_chunk("save_contact")),
        ("Jazda w poniedziałek o 10. Anna, 601 234 045", tool_call_chunk("check_drive", **DRIVE)),
        ("Tak", tool_call_chunk("save_drive")),
    )

    assert [(view.kind, view.state) for view in views[-3:]] == [
        ("contact", "saved"),
        ("drive", "to_confirm"),
        ("drive", "saved"),
    ]


def test_button_sets_the_request_aside(cars):
    contacts, views = MemoryContacts(), []
    agent, _ = booking_agent(cars, views.append, contacts)

    async def scenario(session):
        await after_client_data(agent, agent.check_contact(**CONTACT))
        await agent.start_booking(1)
        assert views[-1] is None
        assert "Żadna prośba nie czeka" in await agent.save_contact()

    in_session(agent, scenario)
    assert contacts.requests == {}


def test_yes_during_the_request_summary_repeats_it(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    asyncio.run(after_client_data(agent, agent.check_contact(**CONTACT)))
    chat = llm.ChatContext.empty()
    chat.add_message(role="assistant", content="Podsumowuję: prośba o")
    chat.add_message(role="user", content="Tak.")

    assert run_reply(monkeypatch, agent, chat, "kontakt.") == [CONTACT_SUMMARY]


def test_invented_data_never_becomes_a_summary(monkeypatch, cars):
    contacts, views = MemoryContacts(), []
    agent, drives = booking_agent(cars, views.append, contacts)

    replies = talk(
        monkeypatch,
        agent,
        # Dane z wypowiedzi agenta też się nie liczą.
        ("Jazda w poniedziałek. Co mam podać?", "Na przykład Anna."),
        ("Czy godzina 12. Też wchodzi w grę?", tool_call_chunk("check_drive", **DRIVE)),
        ("Tak, zgadza się.", tool_call_chunk("save_drive"), "Słucham?"),
        ("Proszę o kontakt", tool_call_chunk("check_contact", **CONTACT)),
    )

    assert replies[0] == "Na przykład Anna."
    assert replies[1] == (
        "W poniedziałek 4 stycznia o 12:00 jest wolne. "
        "Na jakie imię i jaki numer telefonu zapisać jazdę?"
    )
    assert replies[3] == "Na jakie imię i jaki numer telefonu przekazać prośbę?"
    assert (views, drives.drives, contacts.requests) == ([], [], {})


def test_program_asks_for_data_after_agreement_to_contact(monkeypatch, cars):
    contacts, views = MemoryContacts(), []
    agent, _ = booking_agent(cars, views.append, contacts)
    invented = {**CONTACT, "name": "Klient", "phone": "999999999"}

    replies = talk(
        monkeypatch,
        agent,
        ("Chcę raty", f"Nie znam rat. {OFFER}"),
        # Kroku modelu nie ma, bo pyta program.
        ("Tak, bardzo proszę.",),
        ("A co z rabatem?", tool_call_chunk("check_contact", **invented)),
        ("Nie wiem", tool_call_chunk("check_contact", matter="rabat")),
        ("Anna", tool_call_chunk("check_contact", matter="raty", name="Anna")),
        ("601 234 045", tool_call_chunk("check_contact", **CONTACT)),
        ("Tak", tool_call_chunk("save_contact")),
        # Dane są już znane, więc po następnej zgodzie działa model.
        ("A rabat?", f"Nie zmienię ceny. {NEW_OFFER}"),
        ("Tak", tool_call_chunk("check_contact", **{**CONTACT, "matter": "rabat"})),
    )

    assert replies[1:5] == [DATA_QUESTION] * 3 + ["Poproszę numer telefonu."]
    assert replies[5] == CONTACT_SUMMARY
    assert "sprawa: rabat, imię Anna" in replies[8]
    assert [one.client_name for one in contacts.requests.values()] == ["Anna"]


def test_data_given_with_the_request_goes_straight_to_the_summary(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        ("Chcę kredyt, Anna, 601 234 045", OFFER),
        ("Tak", tool_call_chunk("check_contact", **CONTACT)),
    )

    assert replies[1] == CONTACT_SUMMARY


def test_agent_adds_the_found_car_the_model_left_out(monkeypatch, cars):
    agent, offer, _ = make_agent(SearchResult(cars[:3], None, 3))
    offer.available = {car.id: car for car in cars}
    kia = "Kia Sportage z 2015 roku kosztuje 45 000 zł."
    which = "Które auto Państwa interesuje?"

    replies = talk(
        monkeypatch,
        agent,
        ("Szukam auta", tool_call_chunk("search_cars"), f"{kia} {which}"),
        ("Ile kosztuje Kia?", kia),
        ("Pokaż Kię", tool_call_chunk("show_car", car_id=1), kia),
    )

    assert replies[0].endswith(
        f"{kia} Nissan Qashqai z 2016 roku kosztuje 52 000 zł. "
        f"Hyundai Tucson z 2017 roku kosztuje 60 000 zł. {which}"
    )
    # Później rozmowa jest o jednym aucie i nic nie jest dopowiadane.
    assert replies[1] == kia
    assert "Nissan" not in replies[2]


def test_promise_of_a_call_becomes_an_offer(monkeypatch):
    agent, _, _ = make_agent()
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Chcę negocjować")

    assert run_reply(monkeypatch, agent, chat, "Przekażę to do salonu.") == [OFFER]


WARNING = "Została nam niecała minuta rozmowy."
FAREWELL = "Czas rozmowy dobiegł końca. {}Dziękuję za rozmowę i do widzenia."


def last_words(monkeypatch, agent, *turns, warn=False):
    """Rozmowa zakończona pożegnaniem. Zwraca ostatnią wypowiedź agenta."""
    steps = []

    async def reply(*_):
        yield steps.pop(0)

    monkeypatch.setattr(Agent.default, "llm_node", reply)

    async def scenario(session):
        for says, *chunks in turns:
            steps[:] = chunks
            await session.run(user_input=says)
        if warn:
            agent.warn_about_end(must_be_heard=False)
            while WARNING not in " ".join(spoken(agent)):
                await asyncio.sleep(0.001)
        else:
            await agent.say_goodbye()
        return spoken(agent)[-1]

    return in_session(agent, scenario)


ASK_DRIVE = ("W poniedziałek o 10, na Annę, 601 234 045", tool_call_chunk("check_drive", **DRIVE))
REJECT_DRIVE = ("Nie, inaczej", tool_call_chunk("save_drive"), "Co poprawić?")
REJECT_CONTACT = ("Nie, inaczej", tool_call_chunk("save_contact"), "Co poprawić?")
SAVE_DRIVE = ("Tak", tool_call_chunk("save_drive"))
SAVE_CONTACT = ("Tak", tool_call_chunk("save_contact"))


@pytest.mark.parametrize(
    ("turns", "question"),
    [
        ([], ""),
        ([ASK_DRIVE], " Czy zapisać tę jazdę?"),
        ([CHECK_CONTACT], " Czy przekazać tę prośbę?"),
        ([ASK_DRIVE, REJECT_DRIVE], ""),
        ([ASK_DRIVE, SAVE_DRIVE], ""),
    ],
)
def test_warning_repeats_the_question_about_waiting_data(monkeypatch, cars, turns, question):
    agent, _ = booking_agent(cars)
    assert last_words(monkeypatch, agent, *turns, warn=True) == WARNING + question


def test_yes_after_the_warning_still_saves_the_drive(monkeypatch, cars):
    agent, drives = booking_agent(cars)
    last_words(monkeypatch, agent, ASK_DRIVE, warn=True)
    said = [*agent._said(), Said(True, "Dobrze")]

    assert agent._booking.save(said)[SAY].startswith("Jazda zapisana")
    assert len(drives.drives) == 1


@pytest.mark.parametrize(
    ("turns", "result"),
    [
        ([], ""),
        ([ASK_DRIVE], "Jazda nie została zapisana. "),
        ([CHECK_CONTACT], "Prośba nie została zapisana. "),
        ([ASK_DRIVE, REJECT_DRIVE], ""),
        ([CHECK_CONTACT, REJECT_CONTACT], ""),
        ([ASK_DRIVE, SAVE_DRIVE], "Jazda jest zapisana. "),
        ([CHECK_CONTACT, SAVE_CONTACT], "Prośba jest zapisana. "),
        ([ASK_DRIVE, SAVE_DRIVE, ("Dziękuję", "Czy coś jeszcze?")], ""),
        ([ASK_DRIVE, SAVE_DRIVE, CHECK_CONTACT], "Prośba nie została zapisana. "),
    ],
)
def test_goodbye_tells_the_truth_about_the_data(monkeypatch, cars, turns, result):
    agent, _ = booking_agent(cars)
    assert last_words(monkeypatch, agent, *turns) == FAREWELL.format(result)


@pytest.mark.parametrize("button", ["ask_about", "start_booking"])
def test_button_does_not_lose_a_save_in_progress(monkeypatch, cars, button):
    views = []
    agent, drives = booking_agent(cars, views.append)
    saving, go_on = threading.Event(), threading.Event()
    save = drives.save

    def slow_save(*data):
        saving.set()
        assert go_on.wait(5)
        return save(*data)

    monkeypatch.setattr(drives, "save", slow_save)

    async def scenario(session):
        await after_client_data(agent, agent.check_drive(**DRIVE))
        history = agent.chat_ctx.copy()
        history.add_message(role="assistant", content=agent._booking._pending.summary)
        history.add_message(role="user", content="Tak")
        await agent.update_chat_ctx(history)
        tool = asyncio.create_task(agent.save_drive())
        await asyncio.to_thread(saving.wait, 5)
        assert await getattr(agent, button)(1)
        go_on.set()
        await tool

    in_session(agent, scenario)
    assert len(drives.drives) == 1
    assert views[-1].state == "saved"


@pytest.mark.parametrize("works", [True, False])
def test_goodbye_waits_for_a_save_in_progress(monkeypatch, cars, works):
    views = []
    agent, drives = booking_agent(cars, views.append)
    saving, go_on = threading.Event(), threading.Event()
    save = drives.save

    def slow_save(*data):
        saving.set()
        assert go_on.wait(5)
        if not works:
            raise DrivesUnavailable
        return save(*data)

    monkeypatch.setattr(drives, "save", slow_save)

    async def scenario(session):
        await after_client_data(agent, agent.check_drive(**DRIVE))
        history = agent.chat_ctx.copy()
        history.add_message(role="assistant", content=agent._booking._pending.summary)
        history.add_message(role="user", content="Tak")
        await agent.update_chat_ctx(history)
        tool = asyncio.create_task(agent.save_drive())
        await asyncio.to_thread(saving.wait, 5)
        # Przerwana wypowiedź anuluje narzędzie, ale zapis w bazie trwa.
        tool.cancel()
        goodbye = asyncio.create_task(agent.say_goodbye())
        await asyncio.sleep(0.05)
        assert not goodbye.done()
        assert "Czas rozmowy" not in " ".join(spoken(agent))
        go_on.set()
        await goodbye
        return spoken(agent)[-1]

    result = "Jazda jest zapisana. " if works else "Jazda nie została zapisana. "
    assert in_session(agent, scenario) == FAREWELL.format(result)
    assert len(drives.drives) == works
    assert (views[-1].state if views[-1] else None) == ("saved" if works else None)


def test_nothing_new_is_accepted_after_goodbye_starts(monkeypatch, cars):
    agent, drives = booking_agent(cars)

    async def scenario(session):
        await after_client_data(agent, agent.check_drive(**DRIVE))
        agent._ending = True
        assert not await agent.start_booking(1)
        assert not await agent.ask_about(1)
        for step in (agent.save_drive(), agent.save_contact(), agent.check_contact(**CONTACT)):
            with pytest.raises(StopResponse):
                await step
        assert [chunk async for chunk in agent.llm_node(agent.chat_ctx, [], None)] == []

    in_session(agent, scenario)
    assert drives.drives == []


@pytest.mark.parametrize("button", ["ask_about", "start_booking"])
def test_goodbye_wins_with_a_button_pressed_just_before(cars, button):
    agent, _, cards, _ = listing_agent(cars)

    async def scenario(session):
        pressed = asyncio.create_task(getattr(agent, button)(6))
        await asyncio.sleep(0)
        await agent.say_goodbye()
        assert not await pressed
        assert cars[5].name not in " ".join(spoken(agent))

    in_session(agent, scenario)
    assert cards == [[1, 2]]


def test_button_interrupts_a_warning_that_the_client_cannot(cars):
    agent, _ = booking_agent(cars)

    async def scenario(session):
        agent.warn_about_end(must_be_heard=True)
        assert await agent.start_booking(1)
        await question_end(agent)
        assert spoken(agent)[-1] == QUESTION

    in_session(agent, scenario)
