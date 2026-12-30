"""Zapis i odczyt polskich dat i godzin. Napisy mają cyfry, a wymowę ustala `speech.py`."""

import re
import unicodedata
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from enum import Enum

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
WEEKDAY_NAMES = (*("poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"),)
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


def day_name(day: date) -> str:
    """Np. „poniedziałek 5 stycznia”, w mianowniku."""
    return f"{WEEKDAY_NAMES[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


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
PLAIN_DAYS = "|".join(fold(ordinal(number, "ego")) for number in range(4, 11))
# „Drugiego” bywa autem, więc mały numer jest dniem tylko w oczywistym miejscu. Po dniu tygodnia
# musi się z nim zgadzać: „w sobotę drugiego Passata” nie jest wtedy pewnym terminem.
DAY_ALONE = re.compile(
    rf"(?<!\w)(?:(?P<big>{BIG_DAYS})(?!\w)|{WEEKDAY},? (?P<named>{SMALL_DAYS})(?!\w)|"
    rf"(?:na|dnia) (?P<small>{SMALL_DAYS})(?=\s*(?:$|[.,?!;]|o\s|na\s|godz))|"
    # „To ósmego, ta sama godzina”: ósmego auta nikt tu nie wybiera.
    r"(?:^|(?<=[.,?!;])\s*)(?:(?:to|a|moze|jednak|wole|raczej|no|dobrze|wiec) )*"
    rf"(?P<plain>{PLAIN_DAYS})(?=\s*(?:$|[.,?!;]|o\s|na\s|godz)))"
)
# Strażnik terminów tego nie czyta, bo „Czy mogę dziś w czymś pomóc?” nie jest terminem.
TODAY = re.compile(r"(?<!\w)dzis(?:iaj)?(?!\w)")
# „Dziś albo jutro” to nie jest jeden dzień.
TODAY_OR = re.compile(
    rf"(?<!\w)(?:albo|lub|ewentualnie|(?:{WEEKDAY}|jutro|pojutrze),? czy)\s+(?:na\s+)?dzis|"
    r"dzis(?:iaj)?,?\s+(?:albo|lub|czy|ewentualnie)(?!\w)"
)
# „Dziś dzwonię, a jazda w piątek” to piątek, ale „w piątek, a najlepiej dziś” to dwa dni.
RATHER_TODAY = re.compile(
    r"(?<!\w)(?:najlepiej|najchetniej|wolal\w*|moze|jednak)(?: jeszcze)? dzis"
)
# Klient przenosi termin na inne auto: „w tym samym terminie”, „o tej godzinie”, „też wtedy”.
SAME = r"(?:t(?:en|ym|ego|a|ej|e) sam\w*|identyczn\w+)"
# Bez słowa „sam” liczy się tylko przyimek. „O tej godzinie nie mogę” to odmowa.
THIS_TERM = (
    r"(?:o tej (?:godzinie|porze)|na te godzine|(?:w tym|na ten) (?:termin\w*|dzien|dniu)|"
    r"w ten dzien|tego dnia)(?!,? (?:\w+ ){0,2}nie(?!\w))"
)
SAME_TERM = re.compile(
    rf"(?<!\w)(?<!nie )(?<!nie w )(?<!nie o )(?<!nie na )"
    rf"(?:{SAME} (?:termin|godzin|dni|dzien|por)\w*|"
    rf"{THIS_TERM}|"
    r"(?:tez|takze|rowniez) (?:na )?wtedy|wtedy (?:tez|takze|rowniez)|"
    r"termin\w* (?:bez zmian|zosta\w+|ten sam))(?!\w)"
)
SMALL_HOURS = {
    fold(ordinal(number, ending)): number for number in range(1, 7) for ending in ("ej", "a")
}
ANY_HOUR = rf"(?:{HOUR}|(?:{'|'.join(SMALL_HOURS)})(?!\w))"
# Po takich słowach dzień nie jest pewny, więc trzeba o niego zapytać.
NEGATION = r"(?:nie|ani|oprocz|poza)"
UNSURE = re.compile(
    rf"(?<!\w)(?:{NEGATION}|za (?:\w+ )?(?:tydz|tyg|dni|dzien|miesi)\w*|najpozniej|"
    rf"(?:przyszl|nastepn|kolejn|zeszl|ostatni|kazd)\w*|co (?:tydzien|{WEEKDAY})|"
    r"wypadl\w*|(?:jestem|mam) (?:\w+ )?zajet\w*)(?!\w)"
)
AROUND = r"(?<!\w)(?:po|przed|od|do|miedzy|pomiedzy|okolo|kolo|dopiero po)\s+"
AROUND_DAY = re.compile(rf"{AROUND}(?:swiet\w+\s+)?$")
# Klient mówi o czasie jazdy, ale nie o jednym dniu.
VAGUE_DAY = re.compile(
    r"(?<!\w)(?:weekend\w*|kazd\w+ d(?:zien|nia)|dzien miesiaca|kiedy indziej|"
    r"majowk\w*|(?:po|przed) swiet\w+|za [^.;?!]{0,25}(?:dni|miesiac\w*)|"
    rf"(?:koniec|koncu|polow\w+|poczat\w+) (?:miesiaca|tygodnia|{'|'.join(MONTH_NUMBERS)})|"
    rf"(?:po|przed) \w+(?:ym|im) (?:{'|'.join(MONTH_NUMBERS)})|"
    r"tygodni(?:u|a)|w (?:styczniu|lutym|marcu|kwietniu|maju|czerwcu|lipcu|sierpniu|wrzesniu|"
    r"pazdzierniku|listopadzie|grudniu))(?!\w)"
)
# Zapis dnia, którego nie czytamy, np. samo „szesnasty” albo „od stycznia”.
UNREAD_DAY = re.compile(
    rf"(?<!\w)(?:\w+nasty|\w*dziesiaty|dwudziesty|trzydziesty|{'|'.join(MONTH_NUMBERS)})(?!\w)"
)
WEEKDAY_NUMBER = re.compile(rf"(?<!\w)({WEEKDAY}),? (\d{{1,2}})(?![\d:]){NOT_HOUR}")

# „15 albo 16 września”, „15-16 września”.
ONE_OF_DATES = re.compile(
    rf"(?<!\w)(?:\d{{1,2}}|{'|'.join(DAY_WORDS)})(?:,? (?:albo|lub|czy|i|ewentualnie) | ?- ?)"
    rf"(?:\d{{1,2}}|{'|'.join(DAY_WORDS)}) (?:{'|'.join(MONTH_NUMBERS)})(?!\w)"
)

# Ujednolicanie zapisu: „15-go” i „piętnasty września” to „piętnastego”, „10-tej” to „10”.
GENITIVE = {word.replace("iego", "i").replace("ego", "y"): word for word in DAY_WORDS}
NOMINATIVE = "|".join(sorted(GENITIVE, key=len, reverse=True))
NOMINATIVE_DAY = re.compile(
    rf"(?<!\w)({NOMINATIVE})(?= (?:albo|lub|czy|i) (?:{NOMINATIVE}) (?:{'|'.join(MONTH_NUMBERS)}))|"
    rf"(?<!\w)({NOMINATIVE})(?=\s+(?:{'|'.join(MONTH_NUMBERS)})(?!\w))|"
    rf"(?<!\w)({WEEKDAY},? )({NOMINATIVE})(?!\w)|(?<!\w)(\w+nasty|dwudziesty(?: \w+[yi])?)(?= o )"
)
DAY_ENDING = re.compile(r"(?<!\w)([12]?\d|3[01])-?(?:t|st|m)?e?go(?!\w)")
HOUR_ENDING = re.compile(r"(?<!\w)(\d{1,2})-?(?:t|st|m)(?:ej|a)(?!\w)")
FULL_HOUR = re.compile(
    rf"(?<!\w)((?:{'|'.join((*HOUR_WORDS, *SMALL_HOURS))})(?= zero)|(?:o|na|godzin\w*) \d{{1,2}})"
    r" (?:zero zero|00)(?![\w:])"
)
# „15.09” to data, ale „o 15.09” to godzina.
NUMERIC_DATE = re.compile(
    r"(?<![\d.,:/])(?<!\w\d )(?<!\bo )(?<!\bgodz )(?<!\bgodz\. )(\d{1,2})[./]"
    r"(?:(0[1-9]|1[0-2])|([1-9])(?=[./]\d))(?:[./](?:20)?(\d\d))?(?![\d/]|[.,]\d)"
    r"(?!\s*(?:zl|tys|l(?!\w)|litr|kon|km|mln|proc|%))"
)
# „Piętnastego dziewiątego” to piętnasty września.
MONTH_WORDS = {word: number for word, number in DAY_WORDS.items() if number <= 12}
EITHER_FORM = "|".join(sorted((*DAY_WORDS, *GENITIVE), key=len, reverse=True))
EITHER_MONTH = "|".join(
    (
        *MONTH_WORDS,
        *(
            GENITIVE.keys()
            & {word for word, genitive in GENITIVE.items() if genitive in MONTH_WORDS}
        ),
    )
)
SPOKEN_DATE = re.compile(
    rf"(?<!\w)({EITHER_FORM}) ({EITHER_MONTH})(?=\s*(?:$|[.,?!;]|o\s|na\s|godz))"
)

DAY_COUNTS = {
    word: number
    for number, word in enumerate(
        (
            *("jeden", "dwa", "trzy", "cztery", "piec", "szesc", "siedem", "osiem", "dziewiec"),
            *("dziesiec", "jedenascie", "dwanascie", "trzynascie", "czternascie"),
        ),
        1,
    )
}
COUNT = rf"(?:{'|'.join(DAY_COUNTS)}|\d{{1,2}})"
# Przesunięcie względem terminu, o którym już była mowa.
SHIFT_DAY = re.compile(
    rf"(?<!\w)(?:({COUNT}) )?(dzien|dni|tydzien|tygodni\w*) (pozniej|wczesniej)(?!\w)|"
    r"(?<!\w)(?:nastepn|kolejn)(?:ego dnia|y dzien)(?!\w)"
)
SHIFT_HOUR = re.compile(rf"(?<!\w)(?:({COUNT}|dwie) )?godzin[eya]? (pozniej|wczesniej)(?!\w)")
IN_DAYS = re.compile(rf"(?<!\w)za (?:({COUNT}) )?(?:dni|dzien)(?!\w)(?! robocz)")
# „Za tydzień” liczy się od dziś, a „w przyszłym tygodniu” od poniedziałku.
IN_WEEKS = re.compile(rf"(?<!\w)za (?:({COUNT}) )?(?:tydzien|tygodni\w*)(?!\w)")
THIS_WEEK = re.compile(r"(?<!\w)(?:w )?tym (?:samym )?tygodniu(?!\w)")
NEXT_WEEK = re.compile(
    r"(?<!\w)(?:w |na )?(?:przyszl|nastepn|kolejn)(?:ym tygodniu|y tydzien)(?!\w)"
)

# Miejsce po usuniętym dniu. Zaraz po nim sama liczba może być godziną: „jutro 10”.
GAP = " ;@ "
MINUTE_WORDS = (
    r"(?:zero \w+|piec|dziesiec|pietnascie|(?:dwadziescia|trzydziesci|czterdziesci|piecdziesiat)"
    r"(?: piec)?)"
)
MINUTES = re.compile(
    rf"(?<!\w)(?:(?:{'|'.join((*HOUR_WORDS, *SMALL_HOURS))}) (?:i )?{MINUTE_WORDS}|"
    rf"(?:o|na|godzin\w*) \d{{1,2}} (?:[0-5]\d(?!\d)(?! \d)|{MINUTE_WORDS})){NOT_HOUR}(?!\w)|"
    r"(?<!\w)(?:wpol|pol do|(?:kwadrans|minut)\w*)(?!\w)|"
    r"(?<![\d.,:])(?:0?[7-9]|1\d|20)\.(?:15|30|45)(?![\d.])(?!\s*(?:zl|tys|l(?!\w)|litr|proc|%))"
)
ANY_HOUR = rf"(?:{HOUR}|(?:{'|'.join(SMALL_HOURS)})(?!\w))"
AROUND_HOUR = re.compile(
    rf"{AROUND}{ANY_HOUR}{NOT_HOUR}|(?<!\w)(?:okolo|kolo|w okolic\w+|w granicach) poludnia|"
    r"(?<!\w)(?:gdzies|mniej wiecej|w okolic\w+|w granicach|najwczesniej|najpozniej|niz) "
    rf"(?:tak )?(?:(?:o|na|w) )?(?:{ANY_HOUR}{NOT_HOUR}|poludni)|"
    rf"(?<!\w){ANY_HOUR},? (?:albo|lub|czy|ewentualnie) (?:troche |nieco )?(?:pozniej|wczesniej)|"
    r"(?<!\w)za (?:\w+ )?godzin\w*|(?<!\w)o polnocy"
)
# Za samą godziną nie stoi rzecz, którą liczebnik opisuje: „ósma generacja”.
AFTER_HOUR = (
    r"(?=\s*(?:$|[.,?!;]|(?:rano|wieczor\w*|po poludniu|w|we|na|jest|bedzie|bylaby|byloby|pasuj\w*|"
    r"wchodzi|moze|tez|mi|czy|albo|lub|poprosze|prosze|brzmi|wydaje|by|odpowiada|najlepsz\w*|idealn\w*|super|"
    rf"swietn\w*|wystarczy|{WEEKDAY})(?!\w)))"
)
HOUR_ALONE = re.compile(
    rf"(?<!\w)na\s+({'|'.join(HOUR_WORDS)}|(?:[1-9]|1\d|20)(?=\s*(?:$|[.,?!;]|rano)))(?!\w)|"
    rf";@\s+(?:,\s*)?([7-9]|1\d|20){AFTER_HOUR}(?![.,]\d)"
)
HOUR_WITHOUT_PREPOSITION = re.compile(
    r"(?<!\w)(?<!generacja )(?<!wersja )(?<!klasa )(?<!seria )"
    rf"({'|'.join(HOUR_WORDS)})(?!\w){AFTER_HOUR}"
)
SMALL_HOUR = re.compile(
    rf"(?<!\w)(?:(?:o|godzin\w*)\s+({'|'.join(SMALL_HOURS)})(?!\w)|"
    rf"na\s+({'|'.join(SMALL_HOURS)}){AFTER_HOUR}|({'|'.join(SMALL_HOURS)}) po poludniu)"
)
NOON = re.compile(r"(?<!\w)w (?:samo )?poludnie(?!\w)")
MORNING = re.compile(r"(?<!\w)(?:rano|z rana|nad ranem|w nocy)(?!\w)")
EVENING = re.compile(r"(?<!\w)(?:wieczor\w*|po poludniu)(?!\w)")

# Poprawka w jednym zdaniu: „nie w piątek, tylko w sobotę”, „w sobotę, a nie w piątek”.
TERM_START = (
    r"(?:w|we|o|na|za|jutro|pojutrze|dzis|dzisiaj|\d{1,2}|"
    + "|".join((WEEKDAY, *sorted(DAY_WORDS, key=len, reverse=True)))
    + r")(?!\w)"
)
NOT_THIS_BUT = re.compile(
    r"(?<!\w)nie (?!tylko)[^.;?!]{1,60}?,? (?:tylko|lecz|ale)(?= (?:moze |raczej |juz )?"
    rf"{TERM_START})"
)
AND_NOT = re.compile(rf"(?<=\w)(?:, | )a nie (?={TERM_START})[^,.;?!]*")
INSTEAD_OF = re.compile(
    rf"(?<!\w)zamiast (?:(?:w|we|na) )?(?:{WEEKDAY}|jutra|pojutrza)|"
    # „Zmieńmy piątek na czwartek”, „przełóżmy z piątku na czwartek”.
    rf"(?<!\w)(?:zmie[nm]|zamie[nm]|przeloz|przesun)\w* (?:\w+ )?{WEEKDAY}(?= na )"
)
CLAUSE = re.compile(r"(?:[^,.;?!]|\.(?=\d))+")
# „A siedemnasta nie wchodzi w grę?” to pytanie o siedemnastą, a nie rezygnacja z niej.
NEGATIVE_QUESTION = re.compile(
    r"(?<!\w)nie (?=(?:wchodz\w*|da sie|dalo\w*|mozna|mogl\w*|moze|bylo\w*|bedzie|jest)(?!\w)"
    r"[^.?!;,]*\?)"
)
HARMLESS = re.compile(
    r"(?<!\w)(?:nie ma (?:problemu|sprawy)|nie mam nic przeciwko|(?:czemu|dlaczego) nie|"
    # W wolny dzień klient właśnie ma czas, a zostawiona godzina to nie odmowa.
    r"nie (?:pracuje|pracujemy)|nie zmieni\w* (?:\w+ )?godzin\w*|godzin\w* nie zmieni\w*)(?!\w)"
)
REFUSES = re.compile(
    r"(?<!\w)(?:nie (?:moge|dam rady|da rady|pasuj\w*|odpowiada|mam czasu|bedzie mnie|"
    r"(?:dojad|przyjad|dotr|zdaz)\w*)|odpada|"
    r"wypadl\w*|(?:jestem|mam) (?:\w+ )?zajet\w*)"
    r"(?!\w)"
)
WANTS = re.compile(
    r"(?<!\w)(?:tylko|moze|chyba|jednak|wole|wolal|chc|pasuj|poprosz|prosz|niech|umow|umaw|zapis|"
    r"rezerw|zarezerw|jazd|przeja|przeje)"
)
OR = re.compile(r"(?<!\w)(?:albo|lub|czy|ewentualnie)(?!\w)")
CHOICE = re.compile(r"[,.;?!](?!\d)|(?<!\w)(?:albo|lub|czy|ewentualnie|i|oraz|a)(?!\w)")


class PartOfDay(Enum):
    """Pora dnia, o którą prosi klient, słowami do zdania „W piątek … nie ma wolnych godzin”."""

    MORNING = "przed południem"
    AFTERNOON = "po południu"
    LATE = "późnym popołudniem"

    @property
    def hours(self) -> range:
        return PART_HOURS[self]


PART_HOURS = {
    PartOfDay.MORNING: range(0, 12),
    PartOfDay.AFTERNOON: range(13, 24),
    # Salon zamyka się przed wieczorem, więc najbliżej są ostatnie godziny.
    PartOfDay.LATE: range(15, 24),
}
PARTS = {
    PartOfDay.MORNING: re.compile(
        r"(?<!\w)(?:rano|z(?: samego)? rana|(?:wczesnym|bladym) (?:rankiem|switem)|poran\w*|"
        r"przed poludniem|do poludnia|przedpoludni\w*)(?!\w)"
    ),
    PartOfDay.AFTERNOON: re.compile(r"(?<!\w)(?:po poludniu|popoludni\w*)(?!\w)"),
    PartOfDay.LATE: re.compile(
        r"(?<!\w)(?:wieczor\w*|po pracy|po robocie|poznym popoludniem|pozno po poludniu)(?!\w)"
    ),
}
ANY_PART = re.compile(
    r"(?<!\w)(?:obojetn\w*|wszystko jedno|dowoln\w*|kiedykolwiek|bez roznicy|"
    r"inn\w+ (?:godzin\w*|por\w*)|(?:cala|calej|caly) (?:dzien|dobe))(?!\w)"
)
# „Rano pracuję”, „nie rano” i „oddzwońcie po południu” nie są prośbą o tę porę jazdy.
NOT_A_WISH = re.compile(
    r"(?<!\w)(?:nie|(?<!po )prac\w*|zajet\w*|(?:za|od|prze)?dzwon\w*|kontakt\w*)(?!\w)"
)
PART_CLAUSE = re.compile(r"[,.;:?!]|(?<!\w)(?:ale|tylko|wiec)(?!\w)")


def read_part_of_day(texts: Sequence[str]) -> PartOfDay | None:
    """Ostatnia pora dnia, o którą prosił klient. Dwie różne naraz znaczą, że pasuje każda."""
    for text in reversed(texts):
        folded = fold(text)
        wishes = [one for one in PART_CLAUSE.split(folded) if not NOT_A_WISH.search(one)]
        named = {part for part, words in PARTS.items() for one in wishes if words.search(one)}
        if PartOfDay.LATE in named:
            named.discard(PartOfDay.AFTERNOON)
        if named or ANY_PART.search(folded):
            return named.pop() if len(named) == 1 else None
        if any(words.search(folded) for words in PARTS.values()):
            # Klient mówi, że ta pora odpada, więc wcześniejsza prośba już nie obowiązuje.
            return None
    return None


class Unclear(Enum):
    """Dlaczego termin klienta wymaga pytania."""

    DAY = "day"
    SEVERAL_DAYS = "several_days"
    HOUR = "hour"
    MINUTES = "minutes"


Term = tuple[date, int | None]


def find_client_term(text: str, today: date) -> Term | None:
    """Jedyny dzień, o którym mówi klient, i pełna godzina. Nic, gdy coś jest niejasne."""
    term = read_client_term(text, today)
    return None if isinstance(term, Unclear) else term


def read_client_term(text: str, today: date) -> Term | Unclear | None:
    """Pewny termin klienta albo powód, żeby o niego dopytać. Nic, gdy nie pada żaden dzień."""
    day, hour = read_day_and_hour(text, today)
    if day is None or isinstance(day, Unclear):
        return day
    return hour if isinstance(hour, Unclear) else (day, hour)


def read_day_and_hour(text: str, today: date) -> tuple[date | Unclear | None, int | Unclear | None]:
    """Dzień i godzina klienta osobno, bo klient może podać tylko jedno z nich."""
    # „W środku” to nie środa.
    folded = re.sub(r"(?<!\w)srod(?:k|ow)\w*", ";", fold(text))
    folded = NEGATIVE_QUESTION.sub("", folded)
    rest = _drop_corrected(_unify(folded))
    if not _names_day(rest):
        # „Trzynasta tego dnia” to nadal sama godzina.
        return None, _read_hour(SAME_TERM.sub(" ; ", rest))
    day, rest = _read_day(rest, today)
    if isinstance(day, Unclear) and len(find_hours(folded)) != 1:
        # „W piątek 15” nie mówi, czy to dzień, czy godzina.
        return day, None
    return day, _read_hour(rest)


def read_named_days(text: str, today: date) -> set[date]:
    """Dni do wyboru, np. ósmy i jedenasty z „w piątek ósmego lub w poniedziałek jedenastego”."""
    parts = CHOICE.split(fold(text))
    days = (read_day_and_hour(part, today)[0] for part in parts)
    return {day for day in days if isinstance(day, date)}


def _unify(rest: str) -> str:
    """Różne zapisy tej samej daty i godziny w jednej postaci."""

    def nominative(match: re.Match[str]) -> str:
        return (match[3] or "") + GENITIVE.get(
            day := match[1] or match[2] or match[4] or match[5], day
        )

    def spoken(match: re.Match[str]) -> str:
        if match[0] in DAY_WORDS or match[0] in GENITIVE:
            # „Dwudziestego drugiego” to 22, a nie 20 lutego.
            return match[0]
        month = MONTH_WORDS[GENITIVE.get(match[2], match[2])]
        return f"{GENITIVE.get(match[1], match[1])} {fold(MONTHS[month - 1])}"

    def numeric(match: re.Match[str]) -> str:
        month = fold(MONTHS[int(match[2] or match[3]) - 1])
        return f"{int(match[1])} {month}" + (f" 20{match[4]}" if match[4] else "")

    def day_number(match: re.Match[str]) -> str:
        return fold(ordinal(int(match[1]), "ego")) if int(match[1]) else match[0]

    rest = HOUR_ENDING.sub(r"\1", DAY_ENDING.sub(day_number, rest))
    rest = NUMERIC_DATE.sub(numeric, SPOKEN_DATE.sub(spoken, rest))
    return FULL_HOUR.sub(r"\1", NOMINATIVE_DAY.sub(nominative, rest))


def _drop_corrected(rest: str) -> str:
    """Zostawia tylko to, co klient wybrał. Gdy bez odrzuconej części nie ma dnia, nic nie usuwa."""

    def without(start: int, end: int) -> None:
        nonlocal rest
        shorter = f"{rest[:start]} ; {rest[end:]}"
        if _names_day(shorter):
            rest = shorter

    rest = re.sub(r"(?<!\w)od dzis\w* (?=za )", "dzis ", HARMLESS.sub(" ", rest))
    for pattern in (NOT_THIS_BUT, AND_NOT, INSTEAD_OF):
        for match in reversed(list(pattern.finditer(rest))):
            without(*match.span())
    clauses = list(CLAUSE.finditer(rest))
    for clause, after in reversed(list(zip(clauses, clauses[1:], strict=False))):
        said = clause[0]
        if not (REFUSES.search(said) or re.search(r"(?<!\w)nie(?!\w)", said)):
            continue
        about_term = _names_day(said) or _read_hour(said) is not None
        if said.strip() == "nie" and not _names_day(rest[: clause.start()]):
            without(*clause.span())
        elif about_term and REFUSES.search(said) and _names_day(rest[after.start() :]):
            without(*clause.span())
        elif not about_term and WANTS.search(after[0]):
            without(*clause.span())
    return rest


def _read_day(rest: str, today: date) -> tuple[date | Unclear, str]:
    """Jeden pewny dzień i zdanie bez niego, żeby nie pomylić dnia z godziną."""
    has_today = TODAY.search(rest) is not None
    if TODAY_OR.search(rest) or ONE_OF_DATES.search(rest):
        return Unclear.SEVERAL_DAYS, rest
    if re.search(rf"{AROUND}dzis", rest):
        return Unclear.DAY, rest
    rather_today = RATHER_TODAY.search(rest) is not None
    rest = TODAY.sub(GAP, rest)
    days: set[date | None] = set()

    def take(pattern: re.Pattern[str], read: Callable[[re.Match[str]], date | None]) -> None:
        nonlocal rest
        for match in pattern.finditer(rest):
            is_around = AROUND_DAY.search(rest[: match.start()])
            days.add(None if is_around else read(match))
        rest = pattern.sub(GAP, rest)

    # Liczba tygodni i czy liczyć je od dziś. Bez tego: najbliższy taki dzień.
    weeks = {(count_word(match[1]), True) for match in IN_WEEKS.finditer(rest)}
    weeks |= {(1, False) for _ in NEXT_WEEK.finditer(rest)}
    weeks |= {(0, False) for _ in THIS_WEEK.finditer(rest)}
    for pattern in (IN_WEEKS, NEXT_WEEK, THIS_WEEK):
        rest = pattern.sub(GAP, rest)
    take(IN_DAYS, lambda match: today + timedelta(days=count_word(match[1])))
    for name, holiday in HOLIDAY_NAMES.items():
        take(
            re.compile(rf"(?<!\w)(?:{name})(?!\w)"), lambda _, day=holiday: next_holiday(day, today)
        )
    for pattern in (DATE, ISO_DATE, RELATIVE):
        take(pattern, lambda match: find_dates(match[0], today)[0])
    weekdays = find_weekdays(rest)
    several = len(set(weekdays)) > 1 or len(days) > 1

    def alone(match: re.Match[str]) -> date | None:
        named = match["big"] or match["named"] or match["small"] or match["plain"]
        return next_day(DAY_WORDS[named], today)

    is_around = re.search(rf"{AROUND}{WEEKDAY}", rest)
    take(DAY_ALONE, alone)
    if several or len(days) > 1 or (rather_today and (days or weekdays)):
        return Unclear.SEVERAL_DAYS, rest
    if is_around or UNREAD_DAY.search(rest) or UNSURE.search(rest) or VAGUE_DAY.search(rest):
        return Unclear.DAY, rest
    if len(weeks) > 1:
        return Unclear.DAY, rest
    if number := WEEKDAY_NUMBER.search(rest):
        hour = int(number[2])
        if hour not in range(7, 21) or not _is_only_an_hour(hour, weekdays[0], today):
            # „W piątek 15” to godzina albo dzień miesiąca.
            return Unclear.DAY, rest
        rest = f"{rest[: number.start(2)]}o {rest[number.start(2) :]}"

    if weeks:
        day = _day_in_week(*weeks.pop(), days, weekdays, today, has_today, rest)
    elif days:
        day = days.pop()
    elif weekdays:
        ahead = (weekdays[0] - today.weekday()) % 7
        # „W sobotę” powiedziane w sobotę może znaczyć dziś albo za tydzień.
        day = today + timedelta(days=ahead) if ahead or has_today else None
    else:
        day = today if has_today else None
    if day is None or day < today:
        return Unclear.DAY, rest
    if any(number != day.weekday() for number in weekdays):
        return Unclear.SEVERAL_DAYS if OR.search(rest) else Unclear.DAY, rest
    return day, rest


def _day_in_week(
    count: int,
    from_today: bool,
    days: set[date | None],
    weekdays: list[int],
    today: date,
    has_today: bool,
    rest: str,
) -> date | None:
    """Dzień z „za tydzień w środę” albo „w przyszłym tygodniu w środę”."""
    monday = today + timedelta(weeks=count, days=-today.weekday())
    if days:
        day = next(iter(days))
        return day if day and monday <= day < monday + timedelta(weeks=1) else None
    if weekdays:
        day = monday + timedelta(days=weekdays[0])
        # W środę „za tydzień we wtorek” to dla jednych sześć dni, a dla innych trzynaście.
        return None if from_today and weekdays[0] < today.weekday() else day
    # „Za tydzień” bez godziny bywa zwykłym „mniej więcej za tydzień”.
    is_exact = from_today and (has_today or _read_hour(rest) is not None)
    return today + timedelta(weeks=count) if is_exact else None


def count_word(text: str | None) -> int:
    if text is None:
        return 1
    return DAY_COUNTS.get(text) or int(text)


def _is_only_an_hour(number: int, weekday: int, today: date) -> bool:
    """Czy w najbliższym miesiącu ten numer nie wypada w podany dzień tygodnia."""
    ahead = (today + timedelta(days=days) for days in range(32))
    return all(day.day != number for day in ahead if day.weekday() == weekday)


def find_same_term(text: str, today: date, last: Term) -> Term | None:
    """Termin `last`, gdy klient się do niego odwołuje, ze zmianą, którą podał."""
    folded = fold(text)
    if not SAME_TERM.search(folded) or SHIFT_DAY.search(folded) or SHIFT_HOUR.search(folded):
        # „Tydzień później, o tej samej godzinie” to już inny termin.
        return None
    rest = SAME_TERM.sub(" ; ", folded)
    if new := find_client_term(rest, today):
        return new[0], last[1] if new[1] is None else new[1]
    if _names_day(rest):
        return None
    hour = _read_hour(rest)
    if isinstance(hour, Unclear) or (hour is not None and UNSURE.search(rest)):
        return None
    return last[0], last[1] if hour is None else hour


def _names_day(folded: str) -> bool:
    """Czy pada jakikolwiek dzień, także taki, którego nie umiemy pewnie odczytać."""
    patterns = (
        *(DATE, ISO_DATE, RELATIVE, TODAY, DAY_ALONE, IN_DAYS, IN_WEEKS, NEXT_WEEK, THIS_WEEK),
        *(VAGUE_DAY, *map(re.compile, HOLIDAY_NAMES)),
    )
    return bool(find_weekdays(folded)) or any(one.search(folded) for one in patterns)


def _read_hour(rest: str) -> int | Unclear | None:
    """Jedyna pełna godzina jazdy. „O 3” to piętnasta, chyba że klient mówi „rano”."""
    if MINUTES.search(rest):
        return Unclear.MINUTES
    if AROUND_HOUR.search(rest):
        return Unclear.HOUR
    said = find_hours(rest) | ({(12, 0)} if NOON.search(rest) else set())
    for pattern in (HOUR_ALONE, HOUR_WITHOUT_PREPOSITION):
        said |= {read_hour(next(filter(None, one.groups()))) for one in pattern.finditer(rest)}
    said |= {
        (SMALL_HOURS[next(filter(None, one.groups()))], 0) for one in SMALL_HOUR.finditer(rest)
    }
    if any(minutes for _, minutes in said):
        return Unclear.MINUTES

    def in_day(hour: int) -> int:
        is_small = 0 < hour < 7 and not MORNING.search(rest)
        return hour + 12 if is_small or (0 < hour < 12 and EVENING.search(rest)) else hour

    hours = {in_day(hour) for hour, _ in said}
    if len(hours) > 1:
        return Unclear.HOUR
    return next(iter(hours), None)


def next_day(number: int, today: date) -> date:
    """Najbliższy przyszły dzień miesiąca o tym numerze."""
    day = today + timedelta(days=1)
    while day.day != number:
        day += timedelta(days=1)
    return day
