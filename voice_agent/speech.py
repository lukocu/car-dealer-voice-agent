"""Zamiana numeru telefonu na słowa, żeby głos czytał go trójkami, jak człowiek."""

import re
from collections.abc import AsyncIterable, AsyncIterator

ONES = (
    *("zero", "jeden", "dwa", "trzy", "cztery", "pięć", "sześć", "siedem", "osiem", "dziewięć"),
    *("dziesięć", "jedenaście", "dwanaście", "trzynaście", "czternaście", "piętnaście"),
    *("szesnaście", "siedemnaście", "osiemnaście", "dziewiętnaście"),
)
TENS = (
    *("", "", "dwadzieścia", "trzydzieści", "czterdzieści", "pięćdziesiąt"),
    *("sześćdziesiąt", "siedemdziesiąt", "osiemdziesiąt", "dziewięćdziesiąt"),
)
HUNDREDS = (
    *("", "sto", "dwieście", "trzysta", "czterysta", "pięćset"),
    *("sześćset", "siedemset", "osiemset", "dziewięćset"),
)

SEPARATOR = r"[ \u00a0.,-]{0,2}"
PHONE = re.compile(rf"(?<!\d)(\d{{3}}){SEPARATOR}(\d{{3}}){SEPARATOR}(\d{{3}})(?!\d)")
# Koniec fragmentu, który może być początkiem numeru dokończonego w następnym fragmencie.
UNFINISHED = re.compile(r"\d[\d \u00a0.,-]*$")


def group_to_words(group: str) -> str:
    """Trzy cyfry słowami. Zera z przodu muszą być słyszalne: „045” to „zero czterdzieści pięć”."""
    significant = group.lstrip("0")
    words = ["zero"] * (len(group) - len(significant))
    if significant:
        hundreds, rest = divmod(int(significant), 100)
        words.append(HUNDREDS[hundreds])
        if rest >= 20:
            words.append(TENS[rest // 10])
            rest %= 10
        if rest:
            words.append(ONES[rest])
    return " ".join(word for word in words if word)


def phone_to_words(text: str) -> str:
    return PHONE.sub(lambda match: ", ".join(map(group_to_words, match.groups())), text)


async def speak_phone_naturally(text: AsyncIterable[str]) -> AsyncIterator[str]:
    """Model AI wysyła tekst w kawałkach, więc numer przecięty w połowie czeka na resztę."""
    pending = ""
    async for chunk in text:
        pending += chunk
        unfinished = UNFINISHED.search(pending)
        end = unfinished.start() if unfinished else len(pending)
        if end:
            yield phone_to_words(pending[:end])
            pending = pending[end:]
    if pending:
        yield phone_to_words(pending)
