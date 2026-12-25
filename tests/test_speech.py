import asyncio

import pytest

from voice_agent.speech import group_to_words, phone_to_words, speak_phone_naturally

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
    assert phone_to_words(f"Numer {number}. Zgadza się?") == f"Numer {SPOKEN}. Zgadza się?"


@pytest.mark.parametrize("text", ["Mazda CX-5, rok 2027", "12 345", "1234567890", "Słucham dalej."])
def test_other_text_stays_unchanged(text):
    assert phone_to_words(text) == text


@pytest.mark.parametrize("size", [1, 2, 5, 100])
def test_phone_split_between_chunks_is_not_lost(size):
    text = "Powtórzę: Ola, 123 456 789, wtorek. Czy się zgadza?"

    async def chunks():
        for start in range(0, len(text), size):
            yield text[start : start + size]

    async def collect():
        return "".join([part async for part in speak_phone_naturally(chunks())])

    assert asyncio.run(collect()) == text.replace("123 456 789", SPOKEN)


def test_phone_at_the_very_end_is_spoken():
    async def chunks():
        yield "Numer 123 456"
        yield " 789"

    async def collect():
        return "".join([part async for part in speak_phone_naturally(chunks())])

    assert asyncio.run(collect()) == f"Numer {SPOKEN}"
