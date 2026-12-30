"""Zapis i odczyt polskich dat i godzin. Napisy mają cyfry, a wymowę ustala `speech.py`."""

import re
import unicodedata
from collections.abc import Callable, Sequence
from datetime import date, timedelta

from app.calendar_rules import next_holiday

MONTHS = (
    *("stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca"),
    *("lipca", "sierpnia", "września", "października", "listopada", "grudnia"),
)
WEEKDAYS = ("poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela")
ON_WEEKDAY = (
    *("w poniedziałek", "we wtorek", "w środę", "w czwartek", "w piątek", "w sobotę"),
    "w niedzielę",
)
# Początki słów po `fold`, wspólne dla wszystkich przypadków.
WEEKDAY_STEMS = (
    *("poniedzial", "wtor", "srod", "czwart(?:ek|k)", "piat(?:ek|k)", "sobot", "niedziel"),
)

# Liczebniki porządkowe bez końcówki: „piąt” + „ego” i „piąt” + „ej”.
ORDINALS = (
    *("zerow", "pierwsz", "drug", "trzeci", "czwart", "piąt", "szóst", "siódm", "ósm"),
    *("dziewiąt", "dziesiąt", "jedenast", "dwunast", "trzynast", "czternast", "piętnast"),
    *("szesnast", "siedemnast", "osiemnast", "dziewiętnast", "dwudziest"),
)


def fold(text: str) -> str:
    """Małe litery bez polskich znaków. Długość się nie zmienia, więc pozycje pasują."""
    letters = (unicodedata.normalize("NFD", letter)[0].lower()[0] for letter in text)
    return "".join(letters).replace("ł", "l")


def ordinal(number: int, ending: str) -> str:
    """Liczebnik od 0 do 31 z końcówką „ego”, „ej”, „a” albo „ą”."""
    if number > 20 and number % 10:
        tens = "dwudziest" if number < 30 else "trzydziest"
        return f"{tens}{ending} {ordinal(number % 10, ending)}"
    if number == 30:
        return f"trzydziest{ending}"
    stem = ORDINALS[number]
    return stem + ("i" if stem == "drug" and ending.startswith("e") else "") + ending


def day_text(day: date) -> str:
    """Np. „w poniedziałek 5 stycznia”."""
    return f"{ON_WEEKDAY[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


def term_text(day: date, hour: int) -> str:
    """Np. „w poniedziałek 5 stycznia o 10:00”."""
    return f"{day_text(day)} o {hour}:00"


def hours_text(hours: Sequence[int]) -> str:
    """Np. „9:00, 13:00 i 16:00”."""
    *first, last = (f"{hour}:00" for hour in hours)
    return f"{', '.join(first)} i {last}" if first else last


# --- Odczyt ---

DAY_WORDS = {fold(ordinal(number, "ego")): number for number in range(1, 32)}
MONTH_NUMBERS = {fold(month): number for number, month in enumerate(MONTHS, 1)}
DATE = re.compile(
    r"(?<![\w:])(?P<day>\d{1,2}|"
    + "|".join(sorted(DAY_WORDS, key=len, reverse=True))
    + rf")\.?\s+(?P<month>{'|'.join(MONTH_NUMBERS)})(?!\w)(?:\s+(?P<year>20\d\d)(?!\d))?"
)
ISO_DATE = re.compile(r"(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)")
RELATIVE = re.compile(r"(?<!\w)(pojutrz\w*|jutr\w*)")

HOUR_WORDS = {
    fold(ordinal(number, ending)): number for number in range(7, 21) for ending in ("ej", "a", "ą")
}
CLOCK = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")
HOUR = rf"(?:\d{{1,2}}(?:[:.][0-5]\d)?(?![\d:])|(?:{'|'.join(HOUR_WORDS)})(?!\w))"
# To liczba czegoś, a nie godzina, np. „o 10 koni”.
NOT_HOUR = (
    r"(?!\s*(?:[.,]\d|\d|zl|tys|%|proc|kilo|km|kon|aut|sam|lat|rok|dni|minut|miesi|osob|cyfr|"
    + "|".join(MONTH_NUMBERS)
    + "))"
)
AFTER_PREPOSITION = re.compile(
    rf"(?<!\w)(?:o|godz(?:\.|\w*)(?:\s+(?:to|sa|na\s+przyklad|np\.?|woln\w*))*:?)\s+({HOUR}{NOT_HOUR}(?:(?:,|\s+(?:i|lub|albo|oraz|a|czy))"
    rf"(?:\s+o)?\s+{HOUR}{NOT_HOUR})*)"
)
ABOUT_HOURS = re.compile(r"(?<!\w)(?:godzin|woln|zajet)")
HOUR_RANGE = re.compile(
    rf"(?<!\w)(?:od|miedzy|pomiedzy)\s+({HOUR})\s+(?:do|a)\s+({HOUR}){NOT_HOUR}"
)


def read_hour(text: str) -> tuple[int, int]:
    """Godzina i minuty z „10”, „10:30” albo „dziesiatej”."""
    if text in HOUR_WORDS:
        return HOUR_WORDS[text], 0
    hour, _, minutes = text.replace(".", ":").partition(":")
    return int(hour), int(minutes or 0)


def find_hours(folded: str) -> set[tuple[int, int]]:
    """Godziny, o których mówi zdanie po `fold`."""
    found = {(int(hour), int(minutes)) for hour, minutes in CLOCK.findall(folded)}
    for listed in AFTER_PREPOSITION.findall(folded):
        found |= {read_hour(hour) for hour in re.findall(HOUR, listed)}
    if ABOUT_HOURS.search(folded):
        # „Wolna jest dziewiąta i jedenasta” nie ma przyimka przed godziną.
        found |= {
            (HOUR_WORDS[word], 0) for word in re.findall(r"\w+", folded) if word in HOUR_WORDS
        }
    return {(hour, minutes) for hour, minutes in found if hour < 24}


def find_dates(folded: str, today: date) -> list[date | None]:
    """Daty ze zdania po `fold`. None to dzień, którego nie ma w kalendarzu, np. 31 lutego."""
    found: list[date | None] = []
    for match in DATE.finditer(folded):
        day = DAY_WORDS.get(match["day"]) or int(match["day"])
        years = [int(match["year"])] if match["year"] else [today.year + n for n in (-1, 0, 1)]
        possible = [made for year in years if (made := make_date(year, match["month"], day))]
        found.append(min(possible, key=lambda made: abs(made - today), default=None))
    for year, month, day in ISO_DATE.findall(folded):
        try:
            found.append(date(int(year), int(month), int(day)))
        except ValueError:
            found.append(None)
    for word in RELATIVE.findall(folded):
        found.append(today + timedelta(days=2 if word.startswith("po") else 1))
    return found


def make_date(year: int, month: str, day: int) -> date | None:
    try:
        return date(year, MONTH_NUMBERS[month], day)
    except ValueError:
        return None


def find_weekdays(folded: str) -> list[int]:
    """Dni tygodnia w kolejności ze zdania. 0 to poniedziałek."""
    found = [
        (match.start(), number)
        for number, stem in enumerate(WEEKDAY_STEMS)
        for match in re.finditer(rf"(?<!\w){stem}", folded)
    ]
    return [number for _, number in sorted(found)]


# --- Jeden pewny termin z wypowiedzi klienta ---

HOLIDAY_NAMES = {
    r"(?<=w )nowy rok": "Nowy Rok",
    r"(?:trzech|3) kroli": "Trzech Króli",
    r"swiet\w+ pracy": "Święto Pracy",
    r"swiet\w+ konstytucji": "Święto Konstytucji",
    r"wniebowzieci\w+": "Wniebowzięcie",
    r"wszystkich swietych": "Wszystkich Świętych",
    r"swiet\w+ niepodleglosci": "Święto Niepodległości",
    r"wigili\w+": "Wigilia",
    r"boz\w+ narodzeni\w+": "Boże Narodzenie",
    r"wielkanocn\w+ poniedzial\w+|(?:poniedzial\w+ wielkanocn|lan\w+ poniedzial)\w+": (
        "Poniedziałek Wielkanocny"
    ),
    r"wielkanoc\w*": "Wielkanoc",
    r"zielon\w+ swiat\w+": "Zielone Świątki",
    r"boz\w+ cial\w+": "Boże Ciało",
}
WEEKDAY = rf"(?:{'|'.join(WEEKDAY_STEMS)})\w*"
BIG_DAYS, SMALL_DAYS = (
    "|".join(sorted(words, key=len, reverse=True))
    for words in (
        [word for word, number in DAY_WORDS.items() if number > 10],
        [word for word, number in DAY_WORDS.items() if number <= 10],
    )
)
# „Drugiego” bywa autem, więc mały numer jest dniem tylko w oczywistym miejscu. Po dniu tygodnia
# musi się z nim zgadzać: „w sobotę drugiego Passata” nie jest wtedy pewnym terminem.
DAY_ALONE = re.compile(
    rf"(?<!\w)(?:(?P<big>{BIG_DAYS})(?!\w)|{WEEKDAY},? (?P<named>{SMALL_DAYS})(?!\w)|"
    rf"(?:na|dnia) (?P<small>{SMALL_DAYS})(?=\s*(?:$|[.,?!;]|o\s|na\s|godz)))"
)
# Strażnik terminów tego nie czyta, bo „Czy mogę dziś w czymś pomóc?” nie jest terminem.
TODAY = re.compile(r"(?<!\w)dzis(?:iaj)?(?!\w)")
# „Dziś albo jutro” to nie jest jeden dzień.
TODAY_OR = re.compile(
    rf"(?<!\w)(?:albo|lub|ewentualnie|(?:{WEEKDAY}|jutro|pojutrze),? czy)\s+(?:na\s+)?dzis|"
    r"dzis(?:iaj)?,?\s+(?:albo|lub|czy|ewentualnie)(?!\w)"
)
# Klient przenosi termin na inne auto: „w tym samym terminie”, „też wtedy”.
SAME = r"(?:t(?:en|ym|ego|a|ej|e) sam\w*|identyczn\w+)"
SAME_TERM = re.compile(
    rf"(?<!\w)(?<!nie )(?<!nie w )(?<!nie o )(?<!nie na )"
    rf"(?:{SAME} (?:termin|godzin|dni|dzien|por)\w*|"
    r"(?:tez|takze|rowniez) (?:na )?wtedy|wtedy (?:tez|takze|rowniez)|"
    r"termin\w* (?:bez zmian|zosta\w+|ten sam))(?!\w)"
)
# Po takich słowach dzień nie jest pewny, więc rozmowę prowadzi model AI.
SMALL_HOURS = {fold(ordinal(number, "ej")): number + 12 for number in range(1, 7)}
ANY_HOUR = rf"(?:{HOUR}|(?:{'|'.join(SMALL_HOURS)})(?!\w))"
UNSURE = re.compile(
    r"(?<!\w)(?:nie|ani|oprocz|poza|za (?:\w+ )?(?:tydz|tyg|dni|dzien|miesi)\w*|"
    r"(?:przyszl|nastepn|kolejn|zeszl|ostatni|kazd)\w*|co (?:tydzien|" + WEEKDAY + r")|"
    r"wpol|pol do|kwadrans\w*|minut\w*)(?!\w)"
)
AROUND = r"(?<!\w)(?:po|przed|od|do|miedzy|pomiedzy|okolo|kolo|dopiero po)\s+"
AROUND_HOUR = re.compile(rf"{AROUND}{ANY_HOUR}{NOT_HOUR}")
AROUND_DAY = re.compile(rf"{AROUND}(?:swiet\w+\s+)?$")
# Zapis, którego nie czytamy: „szesnasty stycznia”, „15.01”, „w piątek 15”.
UNREAD_DAY = re.compile(
    r"(?<!\w)(?:(?:pierwsz|czwart|piat|szost|siodm|osm|\w+nast|\w*dziesiat|dwudziest|trzydziest)y|"
    rf"drugi|trzeci|{'|'.join(MONTH_NUMBERS)})(?!\w)|"
    rf"(?<![\d.])\d{{1,2}}[./](?:0[1-9]|1[0-2])(?!\d)|(?<!\w){WEEKDAY},? \d"
)
HOUR_ALONE = re.compile(
    rf"(?<!\w)na\s+({'|'.join(HOUR_WORDS)}|(?:[7-9]|1\d|20)(?=\s*(?:$|[.,?!;]|rano)))(?!\w)"
)
SMALL_HOUR = re.compile(rf"(?<!\w)(?:o|na|godzin\w*)\s+({'|'.join(SMALL_HOURS)})(?!\w)")


def find_client_term(text: str, today: date) -> tuple[date, int | None] | None:
    """Jedyny dzień, o którym mówi klient, i pełna godzina. Nic, gdy coś jest niejasne."""
    # „W środku” to nie środa.
    rest = re.sub(r"(?<!\w)srod(?:k|ow)\w*", ";", fold(text))
    if UNSURE.search(rest):
        return None
    has_today = TODAY.search(rest) is not None
    if TODAY_OR.search(rest) or re.search(rf"{AROUND}dzis", rest):
        return None
    rest = TODAY.sub(" ; ", rest)
    days: set[date | None] = set()

    def take(pattern: re.Pattern[str], read: Callable[[re.Match[str]], date | None]) -> None:
        """Czyta dni i usuwa je ze zdania, żeby nie pomylić ich z godziną."""
        nonlocal rest
        for match in pattern.finditer(rest):
            is_around = AROUND_DAY.search(rest[: match.start()])
            days.add(None if is_around else read(match))
        rest = pattern.sub(" ; ", rest)

    for name, holiday in HOLIDAY_NAMES.items():
        take(
            re.compile(rf"(?<!\w)(?:{name})(?!\w)"), lambda _, day=holiday: next_holiday(day, today)
        )
    for pattern in (DATE, ISO_DATE, RELATIVE):
        take(pattern, lambda match: find_dates(match[0], today)[0])
    weekdays = find_weekdays(rest)
    if re.search(rf"{AROUND}{WEEKDAY}", rest):
        return None

    def alone(match: re.Match[str]) -> date | None:
        return next_day(DAY_WORDS[match["big"] or match["named"] or match["small"]], today)

    take(DAY_ALONE, alone)
    if UNREAD_DAY.search(rest) or AROUND_HOUR.search(rest):
        return None
    if not days and len(set(weekdays)) == 1:
        ahead = (weekdays[0] - today.weekday()) % 7
        # „W sobotę” powiedziane w sobotę może znaczyć dziś albo za tydzień.
        days.add(today + timedelta(days=ahead) if ahead or has_today else None)
    if not days and not weekdays and has_today:
        days.add(today)
    day = days.pop() if len(days) == 1 else None
    if day is None or day < today or any(number != day.weekday() for number in weekdays):
        return None

    hours = _client_hours(rest)
    if len(hours) > 1 or any(minutes for _, minutes in hours):
        return None
    return day, _drive_hour(hours)


def find_same_term(
    text: str, today: date, last: tuple[date, int | None]
) -> tuple[date, int | None] | None:
    """Termin `last`, gdy klient się do niego odwołuje, ze zmianą, którą podał."""
    folded = fold(text)
    if not SAME_TERM.search(folded):
        return None
    rest = SAME_TERM.sub(" ; ", folded)
    if new := find_client_term(rest, today):
        return new[0], last[1] if new[1] is None else new[1]
    hours = _client_hours(rest)
    unclear = hours and (UNSURE.search(rest) or AROUND_HOUR.search(rest))
    if unclear or len(hours) > 1 or any(minutes for _, minutes in hours) or _names_day(rest):
        return None
    return last[0], _drive_hour(hours) if hours else last[1]


def _names_day(folded: str) -> bool:
    """Czy pada jakikolwiek dzień, także taki, którego nie umiemy pewnie odczytać."""
    patterns = (
        DATE,
        ISO_DATE,
        RELATIVE,
        TODAY,
        DAY_ALONE,
        UNREAD_DAY,
        *map(re.compile, HOLIDAY_NAMES),
    )
    return bool(find_weekdays(folded)) or any(one.search(folded) for one in patterns)


def _client_hours(rest: str) -> set[tuple[int, int]]:
    hours = find_hours(rest) | {read_hour(hour) for hour in HOUR_ALONE.findall(rest)}
    return hours | {(SMALL_HOURS[word], 0) for word in SMALL_HOUR.findall(rest)}


def _drive_hour(hours: set[tuple[int, int]]) -> int | None:
    """„O 3” przy jeździe próbnej to piętnasta."""
    return next((hour + 12 if 0 < hour < 7 else hour for hour, _ in hours), None)


def next_day(number: int, today: date) -> date:
    """Najbliższy przyszły dzień miesiąca o tym numerze."""
    day = today + timedelta(days=1)
    while day.day != number:
        day += timedelta(days=1)
    return day
