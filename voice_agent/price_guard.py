"""Zatrzymuje cenę niezgodną z ofertą, zanim klient ją usłyszy lub przeczyta.

Tekst wychodzi całymi zdaniami. Głos Google i tak czeka na całe zdanie, więc to nie opóźnia
odpowiedzi, a złe zdanie można zamienić w całości.
"""

import re
from collections.abc import AsyncIterable, AsyncIterator, Callable, Collection, Iterable, Sequence
from dataclasses import dataclass

from livekit.agents import FlushSentinel
from livekit.agents.llm import ChatChunk

from app.cars import Car, format_price
from voice_agent import speech
from voice_agent.calendar_text import fold
from voice_agent.services import OFFER_MODELS

Chunks = AsyncIterable[ChatChunk | str | FlushSentinel]

GENERIC_REPLY = "Dokładne ceny są na kartach."

SPACE = r"[ \u00a0\u202f]"
# Skrót z kropką nie kończy zdania.
SENTENCE_END = re.compile(r"(?<!\btys)(?<!\bok)(?<!\bnp)(?<!\br)[.!?…]+[”\")]*\s+|\n+", re.I)


# --- Nazwy aut ---


def word_pattern(word: str) -> str:
    """Dopuszcza polskie końcówki: „Kuga” pasuje też do „Kugę” i „Kugi”."""
    if word in ("kia", "opel"):
        return {"kia": "ki[aiey]", "opel": r"op(?:el|l)[a-z]{0,3}"}[word]
    if len(word) < 3 or word.isdigit():
        return re.escape(word)
    return re.sub(r"[aeio]$", "", word) + "[a-z]{0,3}"


def name_pattern(name: str) -> str:
    """„CX-5” pasuje też do „CX 5” i „cx5”."""
    parts = re.findall(r"[a-z]+|\d+", fold(name))
    return r"[ \u00a0-]?".join(map(word_pattern, parts)) + r"(?![a-z0-9])"


BRAND_PATTERNS = {brand: r"(?<![a-z0-9])" + name_pattern(brand) for brand in OFFER_MODELS}
BRAND_PATTERNS["Mercedes-Benz"] = r"(?<![a-z0-9])mercedes[a-z]{0,3}(?:[ -]benz[a-z]{0,3})?"
BRAND_PATTERNS["Volkswagen"] += r"|(?<![a-z0-9])vw(?![a-z0-9])"


def car_pattern(brand: str, model: str) -> str:
    brand_pattern = BRAND_PATTERNS.get(brand) or r"(?<![a-z0-9])" + name_pattern(brand)
    # Sam model z cyfr, np. „2008”, wygląda jak rocznik, więc wymaga marki.
    optional = "" if model[0].isdigit() else "?"
    return rf"(?:(?:{brand_pattern})[ \u00a0-]){optional}(?<![a-z0-9]){name_pattern(model)}"


def find_offer_names(text: str) -> list[tuple[str, str]]:
    """Marki i modele z oferty, które padły w tekście."""
    folded = fold(text)
    return [
        (brand, model)
        for brand, models in OFFER_MODELS.items()
        for model in models
        if re.search(car_pattern(brand, model), folded)
    ]


@dataclass(frozen=True)
class Mention:
    """Nazwa w zdaniu. Puste `cars` to marka albo model, których nie da się przypisać."""

    start: int
    end: int
    cars: tuple[Car, ...]
    # Auta samej marki, gdy znamy ich kilka, np. dwie Kie.
    same_brand: tuple[Car, ...] = ()


def find_mentions(text: str, cars: Iterable[Car]) -> list[Mention]:
    cars = list(cars)
    folded = fold(text)
    found: list[Mention] = []

    def free(start: int, end: int) -> bool:
        return all(end <= other.start or start >= other.end for other in found)

    by_name: dict[tuple[str, str], list[Car]] = {}
    for car in cars:
        by_name.setdefault((car.brand, car.model), []).append(car)
    for (brand, model), same in by_name.items():
        for match in re.finditer(car_pattern(brand, model), folded):
            if free(*match.span()):
                found.append(Mention(*match.span(), tuple(same)))
    for brand, pattern in BRAND_PATTERNS.items():
        for match in re.finditer(pattern, folded):
            if not free(*match.span()):
                continue
            same = tuple(car for car in cars if car.brand == brand)
            # „Kia” wystarczy, gdy znamy jedną Kię, ale „Toyota Corolla” to nie nasz Auris.
            other_model = re.match(r"[ \u00a0-]*[A-ZĄĆĘŁŃÓŚŹŻŠ0-9]", text[match.end() :])
            same = () if other_model else same
            found.append(Mention(*match.span(), same if len(same) == 1 else (), same))
    return sorted(found, key=lambda mention: mention.start)


def named_cars(text: str, cars: Iterable[Car]) -> list[tuple[Car, ...]]:
    """Dla każdej nazwy w zdaniu auta, które mogą nią być. Puste, gdy nie znamy żadnego."""
    cars = list(cars)
    named = [mention.cars or mention.same_brand for mention in find_mentions(text, cars)]
    known = {(car.brand, car.model) for car in cars}
    return named + [() for name in find_offer_names(text) if name not in known]


# --- Kwoty ---

NUMERALS = {
    fold(word): value
    for words, step in (
        (speech.ONES, 1),
        (speech.ONES_OF, 1),
        (speech.TENS, 10),
        (speech.TENS_OF, 10),
        (speech.HUNDREDS, 100),
        (speech.HUNDREDS_OF, 100),
    )
    for value, word in ((index * step, word) for index, word in enumerate(words))
    if word
} | {"dwie": 2, "pol": 0.5}
THOUSAND = r"(?:tysi[a-z]*|tys\b\.?|k\b)"
MILLION = r"(?:milion[a-z]*|mln\b)"
CENTS = r"(?:,\d{1,2}(?!\d))?"
DIGITS = rf"\d{{1,3}}(?:(?:{SPACE}|[.,])\d{{3}})+(?!\d){CENTS}|\d+{CENTS}"
NUMBER_TOKEN = re.compile(
    rf"(?P<digits>(?<!\d)(?:{DIGITS}))|(?<![a-z])(?:"
    rf"(?P<word>{'|'.join(sorted(NUMERALS, key=len, reverse=True))})(?![a-z])"
    rf"|(?P<and>i)(?={SPACE}pol(?![a-z])))"
    rf"|(?<![a-z])(?P<thousand>{THOUSAND})|(?<![a-z])(?P<million>{MILLION})"
)
CURRENCY = re.compile(r"\s*(?:zl(?![a-z])|zlot[a-z]*|pln\b)")
FOREIGN_CURRENCY = re.compile(r"\s*(?:euro|eur\b|€|dolar|usd\b|\$|funt)")
OTHER_UNIT = re.compile(
    r"\s*(?:-|km\b|kilomet|przejech|przebieg|kon[a-z]|rok|lat|r\.|cm|litr|l\b|%|proc|ofert|aut\b|"
    r"auta\b|osob|miejsc|drzwi|dni\b|minut|sekund|raz)"
)
MILEAGE_BEFORE = re.compile(r"(?:przebieg|przejech|licznik)[^.;]{0,25}$")
PHONE_BEFORE = re.compile(r"\b(?:numer|telefon)[^.;]{0,40}$")
PRICE_BEFORE = re.compile(r"(?:kosztuj|\bcen)[a-z]*(?:\s+[a-z]+){0,2}[\s:]+$")


@dataclass(frozen=True)
class Amount:
    """`values` to możliwe znaczenia: „kosztuje 57” to też 57 tysięcy. Puste: nie do sprawdzenia."""

    start: int
    end: int
    values: tuple[float, ...]


def find_amounts(text: str) -> list[Amount]:
    """Kwoty cyframi i słowami. Przebieg, moc i rocznik nie są kwotą."""
    folded = fold(text)
    runs: list[list[re.Match[str]]] = []
    for token in NUMBER_TOKEN.finditer(folded):
        previous = runs[-1][-1] if runs else None
        joined = (
            previous is not None
            and re.fullmatch(r"[\s\u00a0\u202f-]*", folded[previous.end() : token.start()])
            and not (token["digits"] and (previous["digits"] or previous["word"]))
        )
        if joined:
            runs[-1].append(token)
        else:
            runs.append([token])

    amounts = []
    for run in runs:
        total = current = 0.0
        for token in run:
            if token["digits"]:
                digits = re.sub(r"[ \u00a0\u202f.]|,(?=\d{3})", "", token[0])
                current += float(digits.replace(",", "."))
            elif token["word"]:
                current += NUMERALS[token["word"]]
            elif token["thousand"]:
                total += (current or 1) * 1000
                current = 0
            elif token["million"]:
                total = (total + (current or 1)) * 1_000_000
                current = 0
        value = round(total + current, 2)
        start, end = run[0].start(), run[-1].end()
        before, after = folded[:start], folded[end:]
        big = any(token["thousand"] or token["million"] for token in run) or value >= 10_000
        if FOREIGN_CURRENCY.match(after):
            amounts.append(Amount(start, end, ()))
        elif CURRENCY.match(after):
            amounts.append(Amount(start, end, (value,)))
        elif OTHER_UNIT.match(after) or PHONE_BEFORE.search(before):
            continue
        elif PRICE_BEFORE.search(before):
            amounts.append(Amount(start, end, (value, value * 1000) if value < 1000 else (value,)))
        elif big and not MILEAGE_BEFORE.search(before):
            amounts.append(Amount(start, end, (value,)))
    return amounts


# Rozpoznawanie mowy dzieli kwoty klienta: „37. 000”, „37. Tysięcy”.
SPLIT_BY_HEARING = re.compile(r"(?<=\d)[.,]+\s+(?=\d{3}(?!\d)|tys)", re.I)


def spoken_amounts(text: str) -> set[int]:
    """Kwoty z wypowiedzi klienta, np. jego budżet."""
    whole = SPLIT_BY_HEARING.sub(" ", text)
    return {int(value) for amount in find_amounts(whole) for value in amount.values}


# --- Sprawdzenie zdania ---

LIMIT_BEFORE = re.compile(
    r"\b(?:do|od|ponad|powyzej|ponizej|okolo|kwocie|kwoty|cenie|budze[ct][a-z]*|limit[a-z]*|"
    r"maksymaln[a-z]*|maksimum)(?:\s+(?:do|to|wynosi|okolo|panstwa))*\s+$"
)
# Obietnica innej ceny nigdy nie jest budżetem, np. „obniżę cenę do 50 000 zł”.
OFFERING_PRICE = re.compile(r"\b(?:kosztuj|obniz|sprzeda|opus[zc]|rabat|zej[sd]|cen[aey]\b|zniz)")
# Zdanie bez nazwy może mówić o aucie z poprzedniego zdania, np. „Kosztuje 57 000 zł.”
REFERS_BACK = frozenset(
    "a ale auto cena cene dokladnie i jego jej jest kosztuje ma na nie niestety obecnie oczywiscie "
    "on ona samochod ta tak ten teraz to w wedlug wlasnie z za".split()
)


def refers_back(text: str) -> bool:
    words = re.findall(r"[^\W\d_]+", text)
    if any(word[0].isupper() and fold(word) != "zl" for word in words[1:]):
        return False
    first = fold(words[0]) if words else ""
    return first in REFERS_BACK or first in NUMERALS or text.lstrip()[:1].isdigit()


def last_car(text: str, cars: Iterable[Car]) -> tuple[bool, tuple[Car, ...]]:
    """Czy w tekście jest nazwa auta i które auto było ostatnie."""
    mentions = find_mentions(text, cars)
    return bool(mentions), mentions[-1].cars if mentions else ()


def check_sentence(
    text: str,
    cars: Collection[Car],
    budgets: Collection[int] = (),
    previous: Sequence[Car] = (),
) -> str | None:
    """Zwraca None, gdy kwoty są zgodne z ofertą, a w innym razie zdanie zastępcze."""
    mentions = find_mentions(text, cars)
    hidden = list(text)
    for mention in mentions:
        hidden[mention.start : mention.end] = "_" * (mention.end - mention.start)
    rest = "".join(hidden)
    amounts = find_amounts(rest)
    if not amounts:
        return None
    carried = tuple(previous) if not mentions and refers_back(text) else ()

    def is_correct(amount: Amount) -> bool:
        before = fold(rest[: amount.start])
        if (
            LIMIT_BEFORE.search(before)
            and not OFFERING_PRICE.search(before)
            and any(value in budgets for value in amount.values)
        ):
            return True
        earlier = [mention for mention in mentions if mention.end <= amount.start]
        subject = (earlier[-1] if earlier else mentions[0]).cars if mentions else carried
        return any(car.price_pln in amount.values for car in subject)

    if all(map(is_correct, amounts)):
        return None
    named = {car.id: car for mention in mentions for car in mention.cars}
    named = named or {car.id: car for car in carried}
    if len(named) == 1 and all(mention.cars for mention in mentions):
        (car,) = named.values()
        return f"Cena auta {car.name} to {format_price(car.price_pln)}."
    return GENERIC_REPLY


# --- Wszystkie znalezione auta ---


def not_mentioned(text: str, cars: Sequence[Car]) -> list[Car]:
    """Auta, o których tekst milczy. Dwa takie same modele rozróżnia cena albo rocznik."""
    named = {car.id for mention in find_mentions(text, cars) for car in mention.cars}
    prices = {value for amount in find_amounts(text) for value in amount.values}
    years = {int(year) for year in re.findall(r"(?<!\d)20\d\d(?!\d)", text)}
    missing = []
    for car in cars:
        same = [one for one in cars if (one.brand, one.model) == (car.brand, car.model)]

        def is_told(one: Car, same: list[Car] = same) -> bool:
            only_year = [other.year for other in same].count(one.year) == 1
            return one.price_pln in prices or (only_year and one.year in years)

        if car.id not in named:
            missing.append(car)
        # „Mamy dwa Golfy, który?” mówi o obu.
        elif len(same) > 1 and any(map(is_told, same)) and not is_told(car):
            missing.append(car)
    return missing


def is_question(sentence: str) -> bool:
    return sentence.rstrip(' \n”")*').endswith("?")


async def mention_every_car(
    chunks: Chunks, cars: Sequence[Car]
) -> AsyncIterator[ChatChunk | str | FlushSentinel]:
    """Dopowiada auta z wyniku, które model AI pominął. Jego pytanie zostaje na końcu."""
    text = pending = held = ""
    calls_tool = False

    def release(final: bool) -> list[str]:
        nonlocal pending, held
        ready = []
        while pending:
            end = SENTENCE_END.search(pending)
            if end is None and not final:
                break
            cut = end.end() if end else len(pending)
            sentence, pending = pending[:cut], pending[cut:]
            if held and sentence.strip():
                ready.append(held)
                held = ""
            if is_question(sentence):
                held = sentence
            elif held:
                held += sentence
            else:
                ready.append(sentence)
        return ready

    async for chunk in chunks:
        if isinstance(chunk, str):
            text += chunk
            pending += chunk
            for sentence in release(final=False):
                yield sentence
            continue
        ends = isinstance(chunk, FlushSentinel)
        if isinstance(chunk, ChatChunk):
            if chunk.delta and chunk.delta.content:
                text += chunk.delta.content
                pending += chunk.delta.content
                chunk = chunk.model_copy(
                    update={"delta": chunk.delta.model_copy(update={"content": None})}
                )
            ends = bool(chunk.delta and chunk.delta.tool_calls)
            calls_tool = calls_tool or ends
        for sentence in release(final=ends):
            yield sentence
        if ends and held:
            yield held
            held = ""
        yield chunk
    for sentence in release(final=True):
        yield sentence
    missing = not_mentioned(text, cars) if text.strip() and not calls_tool else []
    said = text[: len(text) - len(held)]
    for car in missing:
        space = " " if said and not said[-1].isspace() else ""
        sentence = f"{car.name} z {car.year} roku kosztuje {format_price(car.price_pln)}."
        said += space + sentence
        yield space + sentence
    if held:
        yield " " + held if missing else held


# --- Odpowiedź modelu AI ---


async def guard_prices(
    chunks: Chunks,
    cars: Collection[Car],
    budgets: Collection[int],
    previous: Sequence[Car],
    on_blocked: Callable[[], None],
) -> AsyncIterator[ChatChunk | str | FlushSentinel]:
    """Przepuszcza odpowiedź modelu AI zdanie po zdaniu i podmienia zdania ze złą ceną."""
    pending = ""
    replacements: set[str] = set()

    def release(final: bool) -> list[str]:
        nonlocal pending, previous
        ready = []
        while pending:
            end = SENTENCE_END.search(pending)
            if end is None and not final:
                break
            cut = end.end() if end else len(pending)
            sentence, pending = pending[:cut], pending[cut:]
            named, last = last_car(sentence, cars)
            replacement = check_sentence(sentence, cars, budgets, previous)
            if named:
                previous = last
            if replacement is None:
                ready.append(sentence)
                continue
            on_blocked()
            if replacement not in replacements:
                replacements.add(replacement)
                ready.append(replacement + (" " if pending or not final else ""))
        return ready

    async for chunk in chunks:
        if isinstance(chunk, str):
            pending += chunk
            for sentence in release(final=False):
                yield sentence
            continue
        if isinstance(chunk, ChatChunk):
            if chunk.delta and chunk.delta.content:
                pending += chunk.delta.content
                chunk = chunk.model_copy(
                    update={"delta": chunk.delta.model_copy(update={"content": None})}
                )
            calls_tool = bool(chunk.delta and chunk.delta.tool_calls)
            for sentence in release(final=calls_tool):
                yield sentence
        else:
            for sentence in release(final=True):
                yield sentence
        yield chunk
    for sentence in release(final=True):
        yield sentence
