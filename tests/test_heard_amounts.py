"""Kwoty zniekształcone przez rozpoznawanie mowy. Zapisy pochodzą z prawdziwych nagrań testowych."""

import asyncio
import json

import pytest
from livekit.agents import Agent, llm

from app.cars import Car
from tests.test_agent import booking_agent, run_reply, talk, tool_call_chunk
from voice_agent.heard_amounts import (
    AMOUNT_AGAIN,
    AMOUNT_QUESTION,
    is_unclear_amount,
    whole_amounts,
)
from voice_agent.price_guard import spoken_amounts


@pytest.fixture
def cars(sample_cars) -> list[Car]:
    return [Car(**car) for car in sample_cars]


@pytest.mark.parametrize(
    ("heard", "whole", "amount"),
    [
        ("Do trzydziestu siedmiu 1000 złotych.", "Do trzydziestu siedmiu tysięcy złotych.", 37000),
        ("Trzydziestu siedmiu 1000 złotych.", "Trzydziestu siedmiu tysięcy złotych.", 37000),
        ("Około sześćdziesięciu pięciu 1000.", "Około sześćdziesięciu pięciu tysięcy.", 65000),
        ("Do stu dwudziestu 1000 zł", "Do stu dwudziestu tysięcy zł", 120000),
        ("Do 37 1000 zł", "Do 37 tysięcy zł", 37000),
        ("30 7000", "37000", 37000),
        ("Szukam auta do 30 7000 zł.", "Szukam auta do 37000 zł.", 37000),
        ("Do 100 20 5000.", "Do 125000.", 125000),
        ("Najwyżej 40? 2 I pół tysiąca.", "Najwyżej 42 I pół tysiąca.", 42500),
        ("Najwyżej 40 2 I pół tysiąca", "Najwyżej 42 I pół tysiąca", 42500),
        ("Do 30 7 tysięcy", "Do 37 tysięcy", 37000),
    ],
)
def test_split_amount_becomes_whole(heard, whole, amount):
    assert whole_amounts(heard) == whole
    assert spoken_amounts(whole) == {amount}


@pytest.mark.parametrize(
    "text",
    [
        *("Do 37000 zł.", "37. 000.", "1000 zł", "Do 30 000 zł", "Od 30000 do 40000 zł"),
        *("Od 30 do 50 tysięcy", "Peugeot 2008 albo 3008", "BMW 5, do 40 tysięcy"),
        *("601 230 7000", "Mój numer to 601 30 7000", "600 1, 230 4. 567.", "30 7000 123"),
        *("sześćset jeden 1000 234", "15. 30.", "Jutro o jedenastej 30."),
        "Mam na imię Kamil, numer to 600 1. 230 4. 567.",
    ],
)
def test_other_numbers_stay_as_they_were(text):
    assert whole_amounts(text) == text


@pytest.mark.parametrize(
    "text", ["Do 37 0 złoty", "37 0 zł", "Szukam auta do 37 0.", "Budżet mam około 65. 0"]
)
def test_lost_zeros_are_unclear(text):
    assert is_unclear_amount(text)


@pytest.mark.parametrize(
    "text",
    [
        *("Do 37000 zł", "Do 37 000 zł", "Do 37 tysięcy", "601 0", "Numer to 37 0", "do 15 00"),
        *("Do 37 0 1 2", "Do 0 zł", "O 15 0", "601 37 0 zł", "Do 37 0,5"),
    ],
)
def test_clear_amounts_and_phones_are_not_asked_about(text):
    assert not is_unclear_amount(text)


def test_agent_asks_for_the_lost_amount_and_does_not_repeat_itself(monkeypatch, cars):
    agent, _ = booking_agent(cars)

    replies = talk(
        monkeypatch,
        agent,
        ("Do 37 0 złoty", tool_call_chunk(max_price=37)),
        ("Do 37 0 zł.", tool_call_chunk(max_price=37)),
        ("Do 37 0 zł.", tool_call_chunk(max_price=37)),
        ("37", "Szukam do 37 tysięcy."),
    )

    assert replies[:3] == [AMOUNT_QUESTION, AMOUNT_AGAIN, AMOUNT_QUESTION]
    assert replies[3] == "Szukam do 37 tysięcy."


@pytest.mark.parametrize(
    ("text", "amount"), [("37.", 37000), ("Do 37", 37000), ("Trzydziestu siedmiu.", 37000)]
)
@pytest.mark.parametrize("heard", [AMOUNT_QUESTION, AMOUNT_AGAIN])
def test_bare_number_after_our_question_means_thousands(text, amount, heard):
    assert spoken_amounts(whole_amounts(text, heard)) == {amount}
    assert whole_amounts(text, "Która godzina Państwu pasuje?") == text


@pytest.mark.parametrize("text", ["37000", "37 tysięcy", "601 234 567", "Nie wiem", "37 i Kia"])
def test_other_answers_to_our_question_stay(text):
    assert whole_amounts(text, AMOUNT_QUESTION) == text


def test_model_and_program_read_the_repaired_amount(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    chat = llm.ChatContext.empty()
    chat.add_message(role="user", content="Do trzydziestu siedmiu 1000 złotych.")
    seen = []

    async def reply(_, chat_ctx, *rest):
        seen.append(json.dumps(chat_ctx.to_dict(), ensure_ascii=False))
        yield "Pokazuję auta do 37 000 zł."

    run_reply(monkeypatch, agent, chat)
    monkeypatch.setattr(Agent.default, "llm_node", reply)

    async def collect():
        return [chunk async for chunk in agent.llm_node(chat, [], None)]

    said = "".join(chunk for chunk in asyncio.run(collect()) if isinstance(chunk, str))

    assert "trzydziestu siedmiu tysięcy złotych" in seen[0]
    assert said == "Pokazuję auta do 37 000 zł."
    assert chat.items[0].text_content == "Do trzydziestu siedmiu 1000 złotych."
