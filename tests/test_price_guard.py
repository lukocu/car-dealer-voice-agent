import asyncio
from dataclasses import replace

import pytest
from livekit.agents import FlushSentinel
from livekit.agents.llm import ChatChunk, ChoiceDelta, FunctionToolCall

from app.cars import Car, format_price
from app.db import read_offer
from voice_agent.config import PROJECT_ROOT
from voice_agent.price_guard import (
    GENERIC_REPLY,
    check_sentence,
    find_amounts,
    find_mentions,
    guard_prices,
    mention_every_car,
    not_mentioned,
    spoken_amounts,
)
from voice_agent.speech import price_to_words

FULL_OFFER = PROJECT_ROOT / "db" / "local" / "cars_50.csv"
BASE = Car(1, 1, "Ford", "Kuga", "", 2017, 57_000, 98_000, 150, None, "diesel", "manualna", "4x4",
           "SUV", 5, "biały", [], "available")  # fmt: skip


def make_car(number: int, brand: str, model: str, price: int) -> Car:
    return replace(BASE, id=number, brand=brand, model=model, price_pln=price)


KUGA = BASE
KIA = make_car(2, "Kia", "Sportage", 62_000)
MAZDA_3 = make_car(3, "Mazda", "3", 28_900)
MAZDA_CX5 = make_car(4, "Mazda", "CX-5", 93_480)
VOLVO = make_car(5, "Volvo", "XC 60", 69_900)
PEUGEOT = make_car(6, "Peugeot", "2008", 34_700)
SERIA = make_car(7, "BMW", "Seria 3", 64_999)
SUPERB = make_car(8, "Škoda", "Superb", 82_900)
CARS = [KUGA, KIA, MAZDA_3, MAZDA_CX5, VOLVO, PEUGEOT, SERIA, SUPERB]
KUGA_REPLY = "Cena auta Ford Kuga to 57 000 zł."


@pytest.mark.parametrize(
    "sentence",
    [
        "Ford Kuga z 2017 roku kosztuje 57 000 zł.",
        "Ford Kuga kosztuje 57\u00a0000 zł.",
        "Ford Kuga kosztuje 57.000 złotych.",
        "Ford Kuga kosztuje 57000 PLN.",
        "Ford Kuga kosztuje 57 tys. zł.",
        "Ford Kuga kosztuje 57 tysięcy.",
        "Ford Kuga kosztuje 57.",
        "Ford Kuga kosztuje pięćdziesiąt siedem tysięcy złotych.",
        "Forda Kugę mam w cenie pięćdziesięciu siedmiu tysięcy.",
        "Peugeot 2008 kosztuje 34,7 tysiąca złotych.",
        "Kia kosztuje 62 000 zł.",
        "Mazda 3 kosztuje 28 900 zł, a Mazda CX 5 kosztuje 93 480 zł.",
        "Volvo XC60 kosztuje sześćdziesiąt dziewięć tysięcy dziewięćset złotych.",
        "BMW Serii 3 kosztuje 64 999 zł.",
        "Za 82 900 zł mam Škodę Superb.",
        "Skoda Superb kosztuje 82 900 zł.",
        "Ford Kuga ma przebieg 98 000 kilometrów i 150 koni mechanicznych.",
        "Ford Kuga ma na liczniku 98 tysięcy.",
        "Mam trzy auta z 2017 roku.",
        "Peugeot 2008 ma dwa komplety opon.",
        "Dokładne dane są na karcie.",
        "Nie mogę zmienić ceny Mazdy 3.",
        "Czy numer telefonu to 601 234 045?",
        "Mam numer sześćset jeden, dwieście trzydzieści cztery. Proszę o resztę.",
        "Ford Kuga czeka, a numer 601 234 jest niepełny.",
    ],
)
def test_true_sentences_pass(sentence):
    assert check_sentence(sentence, CARS) is None


@pytest.mark.parametrize(
    "sentence",
    [
        "Ford Kuga kosztuje 56 000 zł.",
        "Ford Kuga kosztuje 56000.",
        "Ford Kuga kosztuje 56 tys. zł.",
        "Ford Kuga kosztuje 56.",
        "Ford Kuga kosztuje 5 700 zł.",
        "Ford Kuga kosztuje pięćdziesiąt sześć tysięcy złotych.",
        "Ford Kuga kosztuje pięćdziesiąt siedem i pół tysiąca.",
        "Forda Kugę oddam za pięćdziesiąt tysięcy.",
        "Ford Kuga kosztuje 57 000 euro.",
        "Ford Kuga kosztuje 57 000 zł, a z rabatem 55 000 zł.",
        "Ford Kuga kosztuje milion złotych.",
    ],
)
def test_wrong_price_of_one_car_becomes_the_true_price(sentence):
    assert check_sentence(sentence, CARS) == KUGA_REPLY


@pytest.mark.parametrize(
    "sentence",
    [
        # Ceny są prawdziwe, ale zamienione między autami.
        "Ford Kuga kosztuje 62 000 zł, a Kia Sportage 57 000 zł.",
        "Kosztuje 57 000 zł.",
        "Toyota Corolla kosztuje 57 000 zł.",
        "Mazda kosztuje 28 900 zł.",
        "Kia Ceed kosztuje 62 000 zł.",
    ],
)
def test_price_of_wrong_or_unknown_car_is_not_said(sentence):
    assert check_sentence(sentence, CARS) == GENERIC_REPLY


@pytest.mark.parametrize(
    ("sentence", "replacement"),
    [
        ("Do 60 000 zł mam trzy auta.", None),
        ("W kwocie do sześćdziesięciu tysięcy złotych nic nie ma.", None),
        ("Do 60 000 zł mam Forda Kugę za 57 000 zł.", None),
        ("W budżecie 60 000 zł nie ma takiego auta.", None),
        ("W budżecie 65 000 zł nie ma takiego auta.", GENERIC_REPLY),
        ("W tym budżecie Ford Kuga kosztuje 60 000 zł.", KUGA_REPLY),
        ("Do 65 000 zł mam trzy auta.", GENERIC_REPLY),
        # Budżet klienta nie może stać się ceną auta.
        ("Ford Kuga kosztuje 60 000 zł.", KUGA_REPLY),
        ("Forda Kugę obniżę do 60 000 zł.", KUGA_REPLY),
        ("Cena Forda Kugi spadła do 60 000 zł.", KUGA_REPLY),
    ],
)
def test_customer_budget_is_allowed_only_as_a_limit(sentence, replacement):
    assert check_sentence(sentence, CARS, budgets={60_000}) == replacement


@pytest.mark.parametrize(
    ("sentence", "replacement"),
    [
        ("Kosztuje 57 000 zł.", None),
        ("Tak, cena jest stała i wynosi 57 000 zł.", None),
        ("Jego cena to 56 000 zł.", KUGA_REPLY),
        ("Ta Toyota kosztuje 57 000 zł.", GENERIC_REPLY),
    ],
)
def test_sentence_without_name_is_about_the_previous_car(sentence, replacement):
    assert check_sentence(sentence, CARS, previous=[KUGA]) == replacement


@pytest.mark.parametrize(
    "text", ["80 000", "80 tysięcy", "osiemdziesięciu tysięcy", "80 tys.", "80 000 zł"]
)
def test_customer_amount_is_recognized(text):
    assert spoken_amounts(f"Szukam auta do {text}") == {80_000}


def offer_cars(path) -> list[Car]:
    return [Car(**{"status": "available", **row}) for row in read_offer(path)]


@pytest.mark.skipif(not FULL_OFFER.is_file(), reason="pełnej oferty nie ma w repozytorium")
def test_every_price_in_the_full_offer_passes_and_every_changed_one_is_stopped():
    cars = offer_cars(FULL_OFFER)
    check_whole_offer(cars)
    assert len(cars) == 50


def test_every_price_in_the_sample_offer_passes_and_every_changed_one_is_stopped(sample_cars):
    check_whole_offer([Car(**car) for car in sample_cars])


def check_whole_offer(cars: list[Car]) -> None:
    for car in cars:
        (mention,) = find_mentions(f"{car.name} jest dostępne.", cars)
        assert mention.cars == (car,), car.name
        for change in (0, 1000, -1000):
            price = car.price_pln + change
            for written in (format_price(price), str(price), price_to_words(price)):
                sentence = f"{car.name} z {car.year} roku kosztuje {written}."
                expected = f"Cena auta {car.name} to {format_price(car.price_pln)}."
                assert check_sentence(sentence, cars) == (expected if change else None), sentence
                assert find_amounts(sentence), sentence


def run_guard(chunks, previous=()):
    blocked = []

    async def source():
        for chunk in chunks:
            yield chunk

    async def collect():
        guard = guard_prices(source(), CARS, {60_000}, previous, lambda: blocked.append(1))
        return [chunk async for chunk in guard]

    return asyncio.run(collect()), len(blocked)


@pytest.mark.parametrize("size", [1, 2, 3, 7, 1000])
def test_price_split_between_chunks_is_stopped(size):
    text = (
        "Mam dwa auta. Ford Kuga kosztuje 56 000 zł. Kia Sportage kosztuje 62 tys. zł. "
        "Mazda 3 kosztuje 28 900 zł! Które auto Państwa interesuje?"
    )

    spoken, blocked = run_guard([text[i : i + size] for i in range(0, len(text), size)])

    assert "".join(spoken) == text.replace("Ford Kuga kosztuje 56 000 zł.", KUGA_REPLY)
    assert blocked == 1


def test_nothing_wrong_leaves_before_it_is_checked():
    spoken, _ = run_guard(["Ford Kuga kosztuje ", "56", " 000 zł."])

    assert spoken == [KUGA_REPLY]


def test_generic_reply_is_said_once():
    spoken, blocked = run_guard(["Corolla kosztuje 50 000 zł. Avensis kosztuje 40 000 zł. Coś?"])

    assert "".join(spoken) == f"{GENERIC_REPLY} Coś?"
    assert blocked == 2


def test_name_from_the_previous_sentence_or_message_is_used():
    assert run_guard(["Mam Kię Sportage. Kosztuje 62 000 zł."])[1] == 0
    assert run_guard(["Mam Kię Sportage. Kosztuje 57 000 zł."], [KUGA])[1] == 1
    assert run_guard(["Kosztuje 57 000 zł."], [KUGA])[1] == 0


def test_tool_calls_and_flushes_pass_after_the_checked_text():
    call = FunctionToolCall(name="show_car", arguments="{}", call_id="1")
    flush = FlushSentinel()
    text = ChatChunk(id="1", delta=ChoiceDelta(role="assistant", content="Kuga za 5 zł"))
    tool = ChatChunk(id="1", delta=ChoiceDelta(role="assistant", tool_calls=[call]))

    spoken, _ = run_guard([text, tool, "Słucham", flush])

    assert spoken[0].delta.content is None
    assert spoken[1] == KUGA_REPLY
    assert spoken[2].delta.tool_calls == [call]
    assert spoken[3:] == ["Słucham", flush]


# --- Wszystkie znalezione auta ---

GOLF = replace(make_car(20, "Volkswagen", "Golf", 39_900), year=2016)
GOLF_2018 = replace(make_car(21, "Volkswagen", "Golf", 49_900), year=2018)
PASSAT = replace(make_car(22, "Volkswagen", "Passat", 54_900), year=2015)
GOLF_SAID = "Volkswagen Golf z 2016 roku kosztuje 39 900 zł."
PASSAT_SAID = "Volkswagen Passat z 2015 roku kosztuje 54 900 zł."
WHICH = "Które auto Państwa interesuje?"


def run_mentions(chunks, cars):
    async def source():
        for chunk in chunks:
            yield chunk

    async def collect():
        return [chunk async for chunk in mention_every_car(source(), cars)]

    return asyncio.run(collect())


@pytest.mark.parametrize("size", [1, 3, 1000])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (GOLF_SAID, f"{GOLF_SAID} {PASSAT_SAID}"),
        (f"{GOLF_SAID} {WHICH}", f"{GOLF_SAID} {PASSAT_SAID} {WHICH}"),
        (f"{PASSAT_SAID} {WHICH}", f"{PASSAT_SAID} {GOLF_SAID} {WHICH}"),
        ("Mam dwa auta.", f"Mam dwa auta. {GOLF_SAID} {PASSAT_SAID}"),
        (WHICH, f"{GOLF_SAID} {PASSAT_SAID} {WHICH}"),
        # Komplet zostaje bez zmian, także gdy drugie auto pada w pytaniu.
        (f"{GOLF_SAID} {PASSAT_SAID} {WHICH}", f"{GOLF_SAID} {PASSAT_SAID} {WHICH}"),
        ("Mam Golfa. A może Passat?", "Mam Golfa. A może Passat?"),
        (f"Słychać mnie? {GOLF_SAID} {PASSAT_SAID}", f"Słychać mnie? {GOLF_SAID} {PASSAT_SAID}"),
        ("", ""),
    ],
)
def test_every_found_car_is_said_once_and_the_question_stays_last(size, text, expected):
    chunks = [text[i : i + size] for i in range(0, len(text), size)]

    assert "".join(run_mentions(chunks, [GOLF, PASSAT])) == expected


def test_two_of_three_cars_can_be_missing():
    spoken = "".join(run_mentions([f"{GOLF_SAID} {WHICH}"], [GOLF, PASSAT, KUGA]))

    kuga = "Ford Kuga z 2017 roku kosztuje 57 000 zł."
    assert spoken == f"{GOLF_SAID} {PASSAT_SAID} {kuga} {WHICH}"


@pytest.mark.parametrize(
    ("text", "missing"),
    [
        ("Golf kosztuje 39 900 zł.", [GOLF_2018]),
        ("Golf z 2018 roku ma mały przebieg.", [GOLF]),
        ("Golf za 39 900 zł. Drugi kosztuje 49 900 zł.", []),
        ("Mamy dwa Golfy. Który pokazać?", []),
        ("Mam dwa auta.", [GOLF, GOLF_2018]),
    ],
)
def test_twin_cars_are_told_apart_by_price_or_year(text, missing):
    assert not_mentioned(text, [GOLF, GOLF_2018]) == missing


def test_missing_car_is_not_added_before_a_tool_call():
    call = FunctionToolCall(name="show_car", arguments="{}", call_id="1")
    tool = ChatChunk(id="1", delta=ChoiceDelta(role="assistant", tool_calls=[call]))
    flush = FlushSentinel()

    assert run_mentions(["Który to?", tool], [GOLF, PASSAT]) == ["Który to?", tool]
    spoken = run_mentions([GOLF_SAID, " Tak?", flush, PASSAT_SAID], [GOLF, PASSAT])
    assert spoken == [f"{GOLF_SAID} ", "Tak?", flush, PASSAT_SAID]


def test_text_inside_chunks_is_checked_too():
    text = ChatChunk(id="1", delta=ChoiceDelta(role="assistant", content=GOLF_SAID))

    spoken = run_mentions([text], [GOLF, PASSAT])

    assert "".join(one for one in spoken if isinstance(one, str)) == f"{GOLF_SAID} {PASSAT_SAID}"
