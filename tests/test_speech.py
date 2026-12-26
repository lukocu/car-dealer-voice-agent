import asyncio

import pytest

from voice_agent.speech import (
    group_to_words,
    numbers_to_words,
    price_to_words,
    speak_naturally,
)

SPOKEN = "sto dwadzieścia trzy, czterysta pięćdziesiąt sześć, siedemset osiemdziesiąt dziewięć"


@pytest.mark.parametrize(
    ("group", "words"),
    [
        ("123", "sto dwadzieścia trzy"),
        ("601", "sześćset jeden"),
        ("512", "pięćset dwanaście"),
        ("700", "siedemset"),
        ("840", "osiemset czterdzieści"),
        ("045", "zero czterdzieści pięć"),
        ("007", "zero zero siedem"),
        ("000", "zero zero zero"),
    ],
)
def test_three_digits_are_read_like_a_person_would(group, words):
    assert group_to_words(group) == words


@pytest.mark.parametrize("number", ["123 456 789", "123456789", "123-456-789", "123, 456, 789"])
def test_phone_is_read_in_groups(number):
    assert numbers_to_words(f"Numer {number}. Zgadza się?") == f"Numer {SPOKEN}. Zgadza się?"


@pytest.mark.parametrize("text", ["Mazda CX-5, rok 2027", "12 345", "1234567890", "Słucham dalej."])
def test_other_text_stays_unchanged(text):
    assert numbers_to_words(text) == text


@pytest.mark.parametrize("size", [1, 2, 5, 100])
def test_phone_split_between_chunks_is_not_lost(size):
    text = "Powtórzę: Ola, 123 456 789, wtorek. Czy się zgadza?"

    async def chunks():
        for start in range(0, len(text), size):
            yield text[start : start + size]

    async def collect():
        return "".join([part async for part in speak_naturally(chunks())])

    assert asyncio.run(collect()) == text.replace("123 456 789", SPOKEN)


def test_phone_at_the_very_end_is_spoken():
    async def chunks():
        yield "Numer 123 456"
        yield " 789"

    async def collect():
        return "".join([part async for part in speak_naturally(chunks())])

    assert asyncio.run(collect()) == f"Numer {SPOKEN}"


@pytest.mark.parametrize(
    ("price", "words"),
    [
        (57_000, "pięćdziesiąt siedem tysięcy złotych"),
        (62_000, "sześćdziesiąt dwa tysiące złotych"),
        (112_000, "sto dwanaście tysięcy złotych"),
        (121_000, "sto dwadzieścia jeden tysięcy złotych"),
        (82_900, "osiemdziesiąt dwa tysiące dziewięćset złotych"),
        (93_482, "dziewięćdziesiąt trzy tysiące czterysta osiemdziesiąt dwa złote"),
        (239_999, "dwieście trzydzieści dziewięć tysięcy dziewięćset dziewięćdziesiąt dziewięć"
                  " złotych"),
        (1_000, "tysiąc złotych"),
        (1, "jeden złoty"),
        (0, "zero złotych"),
    ],
)  # fmt: skip
def test_price_has_correct_polish_forms(price, words):
    assert price_to_words(price) == words


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Do 62 000 zł.", "Do sześćdziesięciu dwóch tysięcy złotych."),
        ("W kwocie 121 000 zł", "W kwocie stu dwudziestu jeden tysięcy złotych"),
        ("poniżej 1000 zł", "poniżej tysiąca złotych"),
        ("Kosztuje 57000 złotych, tak", "Kosztuje pięćdziesiąt siedem tysięcy złotych, tak"),
        ("Kosztuje 57.000 zł", "Kosztuje pięćdziesiąt siedem tysięcy złotych"),
        ("Mazda 3 z 2018 roku, 57 000 km", "Mazda 3 z 2018 roku, 57 000 km"),
    ],
)
def test_price_is_spoken_in_the_right_case(text, spoken):
    assert numbers_to_words(text) == spoken


@pytest.mark.parametrize("size", [1, 2, 3, 5, 100])
def test_price_split_between_chunks_sounds_the_same(size):
    text = "Do 62 000 zł mam Mazdę 3 za 28 900 złotych. Peugeot 2008 kosztuje 34 700 zł"

    async def chunks():
        for start in range(0, len(text), size):
            yield text[start : start + size]

    async def collect():
        return "".join([part async for part in speak_naturally(chunks())])

    assert asyncio.run(collect()) == (
        "Do sześćdziesięciu dwóch tysięcy złotych mam Mazdę 3 za dwadzieścia osiem tysięcy "
        "dziewięćset złotych. Peugeot 2008 kosztuje trzydzieści cztery tysiące siedemset złotych"
    )


@pytest.mark.parametrize("size", [1, 3, 100])
@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Tu asystent AI salonu.", "Tu asystent ej aj salonu."),
        ("Rozmawiasz z AI", "Rozmawiasz z ej aj"),
        ("Napęd przedni zamiast 4x4.", "Napęd przedni zamiast cztery na cztery."),
        ("Kia Sportage i Kia Ceed", "Kia Sportejdż i Kia Sid"),
        ("Nie ma Sportage'a ani Civica.", "Nie ma Sportejdża ani Siwika."),
        ("Marka AIWA, Ford S-Max, Mazda CX-5", "Marka AIWA, Ford S-Max, Mazda CX-5"),
    ],
)
def test_foreign_words_are_spelled_the_way_they_sound(text, spoken, size):
    async def chunks():
        for start in range(0, len(text), size):
            yield text[start : start + size]

    async def collect():
        return "".join([part async for part in speak_naturally(chunks())])

    assert asyncio.run(collect()) == spoken


@pytest.mark.parametrize("size", [1, 2, 3, 7, 100])
@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("w poniedziałek 5 stycznia o 10:00", "w poniedziałek piątego stycznia o dziesiątej"),
        ("O 9:00, 13:00 i 16:00.", "O dziewiątej, trzynastej i szesnastej."),
        ("Od 9:00 do 17:00", "Od dziewiątej do siedemnastej"),
        ("na 11:00 lub 12:00", "na jedenastą lub dwunastą"),
        ("Godzina 14:00", "Godzina czternasta"),
        ("o 9:30, 21 lutego", "o dziewiątej trzydzieści, dwudziestego pierwszego lutego"),
        ("2 i 3 marca, 30 maja", "2 i trzeciego marca, trzydziestego maja"),
        ("o 10:00, numer telefonu 123 456 789.", f"o dziesiątej, numer telefonu {SPOKEN}."),
        ("Do 62 000 zł, 5 stycznia", "Do sześćdziesięciu dwóch tysięcy złotych, piątego stycznia"),
        ("Rok 2017, 5 aut, skala 1:43:20", "Rok 2017, 5 aut, skala 1:43:20"),
    ],
)
def test_term_is_read_like_a_person_would(text, spoken, size):
    async def chunks():
        for start in range(0, len(text), size):
            yield text[start : start + size]

    async def collect():
        return "".join([part async for part in speak_naturally(chunks())])

    assert asyncio.run(collect()) == spoken
