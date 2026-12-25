"""Ocena zapisu mowy: ta sama treść liczy się bez względu na sposób zapisu."""

import re
import unicodedata

UNITS = "zero jeden dwa trzy cztery piec szesc siedem osiem dziewiec dziesiec jedenascie dwanascie"
TEENS = "trzynascie czternascie pietnascie szesnascie siedemnascie osiemnascie dziewietnascie"
TENS = (
    "dwadziescia trzydziesci czterdziesci piecdziesiat szescdziesiat siedemdziesiat "
    "osiemdziesiat dziewiecdziesiat"
)
HUNDREDS = "sto dwiescie trzysta czterysta piecset szescset siedemset osiemset dziewiecset"
CARDINALS = {
    **{word: value for value, word in enumerate(f"{UNITS} {TEENS}".split())},
    **{word: value * 10 for value, word in enumerate(TENS.split(), start=2)},
    **{word: value * 100 for value, word in enumerate(HUNDREDS.split(), start=1)},
    "jedna": 1,
    "jedno": 1,
    "dwie": 2,
}
THOUSANDS = {"tysiac", "tysiace", "tysiecy", "1000"}
ORDINAL_STEMS = (
    "pierwsz drug trzeci czwart piat szost siodm osm dziewiat dziesiat jedenast dwunast trzynast "
    "czternast pietnast szesnast siedemnast osiemnast dziewietnast dwudziest"
).split()
ORDINALS = {
    stem + ending: value
    for value, stem in enumerate(ORDINAL_STEMS, start=1)
    for ending in ("", "a", "y", "i", "ej", "iej", "ego", "iego")
} | {f"trzydziest{ending}": 30 for ending in ("a", "y", "ej", "ego")}

MONTHS = (
    "stycznia lutego marca kwietnia maja czerwca lipca sierpnia wrzesnia pazdziernika "
    "listopada grudnia"
).split()
DAYS = {
    "poniedzialek": r"poniedzial\w+",
    "wtorek": r"wtor(?:ek|ku|kiem)",
    "sroda": r"srod\w+",
    "czwartek": r"czwart(?:ek|ku|kiem)",
    "piatek": r"piat(?:ek|ku|kiem)",
    "sobota": r"sobot\w+",
    "niedziela": r"niedziel\w+",
    "dzis": r"dzis(?:iaj)?",
    "jutro": r"jutro",
    "pojutrze": r"pojutrze",
}
CAR_ALIASES = {"volkswagen": ["vw"], "ceed": ["cee d"], "opel": ["opl(?:a|em|u|owi)"]}


def score(category: str, transcript: str, expected: str | dict[str, str]) -> bool:
    if category == "phone":
        return expected in _phone_readings(transcript)
    if category == "date":
        return _same_day(transcript, expected["day"]) and _same_time(transcript, expected["time"])
    if category == "car":
        text = " ".join(_tokens(transcript))
        return all(_mentions(text, expected[part]) for part in ("brand", "model"))
    raise ValueError(f"Nieznana kategoria: {category!r}")


def _fold(text: str) -> str:
    """Małe litery bez znaków diakrytycznych."""
    decomposed = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _tokens(text: str, merge: bool = True) -> list[str]:
    """Dzieli tekst na słowa i liczby. „Pięćset dwanaście”, „500 12” i „512” dają „512”."""
    result: list[str] = []
    for token in re.findall(r"[a-z]+|\d+", _fold(text)):
        number = CARDINALS.get(token, ORDINALS.get(token))
        token = token if number is None else str(number)
        previous = result[-1] if result else ""
        if merge and previous.isdigit() and not previous.startswith("0"):
            if token in THOUSANDS and int(previous) < 1000:
                result[-1] = str(int(previous) * 1000)
                continue
            if token.isdigit() and not token.startswith("0") and _joins(int(previous), int(token)):
                result[-1] = str(int(previous) + int(token))
                continue
        result.append("1000" if token in THOUSANDS else token)
    return result


def _joins(previous: int, number: int) -> bool:
    return (
        (previous >= 1000 and previous % 1000 == 0 and number < 1000)
        or (previous >= 100 and previous % 100 == 0 and number < 100)
        or (previous % 100 >= 20 and previous % 10 == 0 and number < 10)
    )


def _phone_readings(transcript: str) -> set[str]:
    return {
        "".join(token for token in _tokens(transcript, merge) if token.isdigit())
        for merge in (True, False)
    }


def _split_date(transcript: str) -> tuple[list[str], str]:
    """Zwraca znalezione dni i resztę tekstu, w której została już tylko godzina."""
    text = re.sub(
        r"(?<!\bo )\b(\d{1,2})\.(0[1-9]|1[0-2])\b(?:\.\d{4})?",
        lambda match: f"{match[1]} {MONTHS[int(match[2]) - 1]}",
        _fold(transcript),
    )
    text = " ".join(_tokens(text))
    calendar = rf"\b(\d{{1,2}}) ({'|'.join(MONTHS)})\b"
    days = [f"{int(day)} {month}" for day, month in re.findall(calendar, text)]
    following = "przyszly " if re.search(r"\b(?:przyszl|nastepn)\w+", text) else ""
    days += [following + name for name, form in DAYS.items() if re.search(rf"\b{form}\b", text)]
    return days, re.sub(calendar, "", text)


def _same_day(transcript: str, expected: str) -> bool:
    return _split_date(transcript)[0] == [_fold(expected)]


def _same_time(transcript: str, expected: str) -> bool:
    spoken = _parse_time(_split_date(transcript)[1])
    hour, minute = map(int, expected.split(":"))
    # „O piątej po południu” model może zapisać jako 17:00.
    hours = {hour, hour + 12} if hour < 12 else {hour}
    return spoken is not None and spoken[0] in hours and spoken[1] == minute


def _parse_time(text: str) -> tuple[int, int] | None:
    numbers = re.findall(r"\d+", text)
    if len(numbers) == 1:
        hour = int(numbers[0])
        if re.search(r"\b(?:w ?)?pol do \d", text):
            return hour - 1, 30
        if re.search(r"\bza kwadrans \d", text):
            return hour - 1, 45
        if re.search(r"\bkwadrans po \d", text):
            return hour, 15
        return (hour, 0) if hour < 24 else None
    if len(numbers) == 2:
        if re.search(r"\bza \d+ \d", text):
            return int(numbers[1]) - 1, 60 - int(numbers[0])
        if len(numbers[1]) == 2:
            return int(numbers[0]), int(numbers[1])
    return None


def _mentions(text: str, name: str) -> bool:
    folded = _fold(name)
    options = [" ?".join(map(_inflected, re.findall(r"[a-z]+|\d+", folded)))]
    options += CAR_ALIASES.get(folded, [])
    return re.search(rf"\b(?:{'|'.join(options)})\b", text) is not None


def _inflected(word: str) -> str:
    """Wzorzec z polskimi końcówkami: Škoda, Škody, Škodę; Golf, Golfa."""
    if len(word) <= 2 or word.isdigit() or word == "bmw":
        return word
    if word[-1] in "aeiouy":
        return rf"(?:{word}a?|{word[:-1]}(?:a|e|i|y|o|ie))"
    return rf"{word}(?:a|u|em|owi|ie|e|y|i)?"
