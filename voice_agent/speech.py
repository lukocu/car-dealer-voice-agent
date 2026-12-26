"""Zapis kwot, numerów, terminów i obcych nazw tak, żeby głos czytał je jak człowiek."""

import re
from collections.abc import AsyncIterable, AsyncIterator

from voice_agent.calendar_text import MONTHS, ordinal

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
# Dopełniacz, np. „do sześćdziesięciu tysięcy”. „Jeden” w liczbie złożonej się nie odmienia.
ONES_OF = (
    *("zera", "jeden", "dwóch", "trzech", "czterech", "pięciu", "sześciu", "siedmiu", "ośmiu"),
    *("dziewięciu", "dziesięciu", "jedenastu", "dwunastu", "trzynastu", "czternastu"),
    *("piętnastu", "szesnastu", "siedemnastu", "osiemnastu", "dziewiętnastu"),
)
TENS_OF = (
    *("", "", "dwudziestu", "trzydziestu", "czterdziestu", "pięćdziesięciu"),
    *("sześćdziesięciu", "siedemdziesięciu", "osiemdziesięciu", "dziewięćdziesięciu"),
)
HUNDREDS_OF = (
    *("", "stu", "dwustu", "trzystu", "czterystu", "pięciuset"),
    *("sześciuset", "siedmiuset", "ośmiuset", "dziewięciuset"),
)

SEPARATOR = r"[ \u00a0.,-]{0,2}"
PHONE = re.compile(rf"(?<!\d)(\d{{3}}){SEPARATOR}(\d{{3}}){SEPARATOR}(\d{{3}})(?!\d)")
PRICE = re.compile(r"(?<!\d)(\d{1,3}(?:[ \u00a0.]\d{3})|\d{1,6})[ \u00a0]?zł(?:otych|ote|oty)?\b")
# Po tych słowach kwota stoi w dopełniaczu.
GENITIVE_BEFORE = re.compile(
    r"\b(?:do|od|powyżej|poniżej|około|kwocie|kwoty|cenie|ceny|budżecie|budżetu)\s+$",
    re.IGNORECASE,
)
DAY_OF_MONTH = re.compile(rf"(?<![\d:.,])([1-9]|[12]\d|3[01])[ \u00a0]({'|'.join(MONTHS)})\b")
CLOCK = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")
# „O dziesiątej”, ale „na dziesiątą”, także przy kolejnych godzinach z listy.
HOUR_ACCUSATIVE = re.compile(
    r"\b(?:na|przed|godzinę)\s+(?:\d{1,2}:\d\d(?:,|\s+i|\s+lub|\s+albo)\s+)*$", re.IGNORECASE
)
HOUR_NAMED = re.compile(r"\bgodzina\s+$", re.IGNORECASE)
# Polski głos czyta te słowa po polsku, np. „AI” jako „a i”. Napisy pokazują zwykłą pisownię.
SAID_AS = {
    "4x4": "cztery na cztery",
    "AI": "ej aj",
    "Ceed": "Sid",
    "Civic": "Siwik",
    "Scenic": "Senik",
    "Sportage": "Sportejdż",
}
# Końcówka zostaje, np. „Civica” to „Siwika”, a „Sportage'a” to „Sportejdża”.
FOREIGN = re.compile(rf"\b({'|'.join(SAID_AS)})(?![A-Z])['’]?")
# Koniec fragmentu, który może być początkiem liczby albo słowa z następnego fragmentu.
UNFINISHED = re.compile(r"(?:(?<!\w)\d[\d \u00a0.,:-]*\w*|\w[\w'’-]*)$")
# Tyle znaków wystarczy, żeby zobaczyć słowo przed kwotą z poprzedniego fragmentu.
CONTEXT_CHARS = 30


def number_to_words(number: int, genitive: bool = False) -> list[str]:
    """Liczba od 1 do 999 słowami."""
    ones, tens, hundreds = (ONES_OF, TENS_OF, HUNDREDS_OF) if genitive else (ONES, TENS, HUNDREDS)
    words = [hundreds[number // 100]]
    rest = number % 100
    if rest >= 20:
        words.append(tens[rest // 10])
        rest %= 10
    if rest:
        words.append(ones[rest])
    return [word for word in words if word]


def is_few(number: int) -> bool:
    """Liczby, po których mówi się „tysiące” i „złote”, a nie „tysięcy” i „złotych”."""
    return number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14)


def price_to_words(price: int, genitive: bool = False) -> str:
    if price == 0:
        return "zero złotych"
    if price == 1:
        return "jednego złotego" if genitive else "jeden złoty"
    thousands, rest = divmod(price, 1000)
    words = []
    if thousands == 1:
        words.append("tysiąca" if genitive else "tysiąc")
    elif thousands:
        words += number_to_words(thousands, genitive)
        words.append("tysiące" if is_few(thousands) and not genitive else "tysięcy")
    if rest:
        words += number_to_words(rest, genitive)
    words.append("złote" if is_few(rest) and not genitive else "złotych")
    return " ".join(words)


def group_to_words(group: str) -> str:
    """Trzy cyfry słowami. Zera z przodu muszą być słyszalne: „045” to „zero czterdzieści pięć”."""
    significant = group.lstrip("0")
    words = ["zero"] * (len(group) - len(significant))
    if significant:
        words += number_to_words(int(significant))
    return " ".join(words)


def numbers_to_words(text: str, before: str = "") -> str:
    """Zamienia terminy, kwoty i numery. `before` to tekst tuż przed tym fragmentem."""

    def price(match: re.Match[str]) -> str:
        genitive = GENITIVE_BEFORE.search(before + text[: match.start()]) is not None
        return price_to_words(int(re.sub(r"\D", "", match[1])), genitive)

    def clock(match: re.Match[str]) -> str:
        said = before + match.string[: match.start()]
        ending = "ą" if HOUR_ACCUSATIVE.search(said) else "a" if HOUR_NAMED.search(said) else "ej"
        hour = ordinal(int(match[1]), ending)
        return hour if match[2] == "00" else f"{hour} {group_to_words(match[2])}"

    spoken = PRICE.sub(price, text)
    spoken = CLOCK.sub(clock, spoken)
    spoken = DAY_OF_MONTH.sub(lambda match: f"{ordinal(int(match[1]), 'ego')} {match[2]}", spoken)
    return PHONE.sub(lambda match: ", ".join(map(group_to_words, match.groups())), spoken)


def to_speech(text: str, before: str = "") -> str:
    return FOREIGN.sub(lambda match: SAID_AS[match[1]], numbers_to_words(text, before))


async def speak_naturally(text: AsyncIterable[str]) -> AsyncIterator[str]:
    """Model AI wysyła tekst w kawałkach, więc przecięta liczba albo słowo czeka na resztę."""
    pending = before = ""
    async for chunk in text:
        pending += chunk
        unfinished = UNFINISHED.search(pending)
        end = unfinished.start() if unfinished else len(pending)
        if end:
            yield to_speech(pending[:end], before)
            before = (before + pending[:end])[-CONTEXT_CHARS:]
            pending = pending[end:]
    if pending:
        yield to_speech(pending, before)
