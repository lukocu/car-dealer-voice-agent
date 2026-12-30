"""Czy imię i numer naprawdę podał klient. Model AI potrafi je wymyślić, zamiast o nie zapytać.

Porównanie jest celowo luźne: klient odmienia imię, dyktuje numer w częściach i go poprawia.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from voice_agent.calendar_text import fold
from voice_agent.consent import SAY, hint
from voice_agent.speech import HUNDREDS, HUNDREDS_OF, ONES, ONES_OF, TENS, TENS_OF
from voice_agent.trial_details import parse_name, parse_phone, phone_digits

NUMBER_VALUES = {
    fold(word): value * step
    for words, step in (
        *((ONES, 1), (ONES_OF, 1), (TENS, 10), (TENS_OF, 10)),
        *((HUNDREDS, 100), (HUNDREDS_OF, 100)),
    )
    for value, word in enumerate(words)
    if word
}
# Numer w trójkach i poprawka jednej z nich. Z większej liczby kawałków dałoby się ułożyć wszystko.
MAX_PHONE_PIECES = 4
# Tyle cyfr w jednej wypowiedzi to już próba podania numeru, a nie cena ani godzina.
PHONE_ATTEMPT = 6
PHONE_LENGTH = 9
# Częste słowa, które wyglądają jak odmienione imiona, np. „Ala” i „Ania”.
NOT_NAMES = frozenset(("ale", "ani"))
TITLES = frozenset(("pan", "pani"))
VOWELS = "aeiouy"
# Najdłuższa końcówka to „Kowalski” i „Kowalskiego”.
MAX_ENDING = 3

COLOUR_WORDS = {
    "biały": r"bial\w*|biel\w*|kremow\w*|perlow\w*",
    "czarny": r"czarn\w*|czern\w*",
    "srebrny": r"srebr\w*",
    "szary": r"szar\w*|grafit\w*|popielat\w*|antracyt\w*",
}
# Kolory, których nie ma w ofercie, w formie „Zielonych aut”.
OTHER_COLOURS = {
    "Zielonych": r"zielon\w*|zielen|oliwkow\w*",
    "Czerwonych": r"czerwon\w*|czerwien",
    "Niebieskich": r"niebiesk\w*|blekitn\w*",
    "Granatowych": r"granatow\w*|granat",
    "Żółtych": r"zolt\w*",
    "Brązowych": r"brazow\w*|braz",
    "Beżowych": r"bezow\w*|bez(?= (?:metalik|perl))",
    "Bordowych": r"bordo\w*|wisniow\w*",
    # „40 tysięcy złotych” to cena.
    "Złotych": r"(?<=kolor )zlot\w*|(?<=kolorze )zlot\w*|(?<=lakier )zlot\w*",
    "Pomarańczowych": r"pomaranczow\w*",
    "Fioletowych": r"fioletow\w*",
    "Różowych": r"rozow\w*",
    "Turkusowych": r"turkusow\w*",
}
COLOUR = re.compile(
    r"(?<!\w)(?:(?:ciemno|jasno)-?)?(?:"
    + "|".join(
        f"(?P<c{number}>{words})"
        for number, words in enumerate((*COLOUR_WORDS.values(), *OTHER_COLOURS.values()))
    )
    # „Zielona Góra” to miasto, a czerwona może być tapicerka.
    + r")(?!\w)(?! (?:gor[aeyz]\w*|swiatl\w*|kart\w*|tapicer\w*|skor\w*|wnetrz\w*|siedzen\w*|"
    r"fotel\w*))"
)
COLOUR_NAMES = (*COLOUR_WORDS, *OTHER_COLOURS)
NOT_COLOUR = re.compile(
    r"(?<!\w)(?:nie|oprocz|poza|bez|inn\w* niz)(?: (?:w|we|na|a|i|ani|chce|chcemy|lubie|lubimy|"
    r"moze|musi|byc|jest|kolor\w*|aut\w*|zadn\w*|juz|zaden|ma|interesuj\w*|podoba\w*|"
    r"pasuj\w*|mnie|mi|nam|sie))* $"
)
# „Nie biały ani czarny” odrzuca oba.
SAME_LIST = re.compile(r",? (?:i|ani|lub|albo|czy) ")
# „Mam teraz czerwonego Golfa” mówi o aucie klienta.
OWN_CAR = re.compile(
    r"(?<!\w)(?:mam|mamy|mial[ae]m|mielismy|jezdze|jezdzimy|moj\w*|nasz\w*|swoj\w*) (?:\w+ ){0,2}$"
)
# Te słowa niczego nie nazywają, więc kolory wybiera model. „Jasne!” to tylko zgoda.
VAGUE_COLOUR = re.compile(
    r"(?<!\w)(?:ciemn\w+|jasn(?!e(?!\w))\w+|jasne (?:kolor|aut|lakier)\w*|"
    r"(?:ten|tym|taki\w*|podobn\w*) (?:sam\w* )?kolor\w*)(?!\w)"
)
ANY_COLOUR = re.compile(
    r"(?<!\w)(?:kolor\w* (?:\w+ ){0,3}?(?:obojetn\w*|dowoln\w*|niewazn\w*|bez znaczenia)|"
    r"(?:obojetn\w*|dowoln\w*|kazd\w*|niewazn\w*) (?:jest )?(?:mi )?(?:jaki )?kolor\w*|"
    r"bez wzgledu na kolor)(?!\w)"
)

ASK_NAME = "Poproszę imię."
ASK_PHONE = "Poproszę numer telefonu."
ASK_PHONE_AGAIN = "Poproszę jeszcze raz cały numer telefonu."
NAME_NOT_SAID = (
    "Takie imię nie padło w rozmowie. Gdy klient podał imię, użyj narzędzia jeszcze raz z imieniem "
    "dokładnie takim, jakie powiedział. W innym razie zapytaj o imię."
)


def spoken_digits(text: str) -> str:
    """Wszystkie cyfry po kolei, także ze słów: „sześćset jeden, zero pięć” to „60105”."""
    digits = ""
    number = room = 0
    for word in re.findall(r"\d+|[^\W\d]+", fold(text)):
        value = NUMBER_VALUES.get(word)
        # „Sześćset” czeka na dziesiątki i jedności, a „dwadzieścia” już tylko na jedności.
        if value and value < room:
            number += value
        else:
            digits += str(number) if number else ""
            number = 0
            if value:
                number = value
            elif value == 0 or word.isdigit():
                digits += word if word.isdigit() else "0"
        room = {3: 100, 2: 10}.get(len(str(value)), 0) if value and value >= 20 else 0
    return digits + (str(number) if number else "")


def has_whole_phone(text: str) -> bool:
    """Czy klient podał naraz cały numer. Przecinki między trójkami cyfr go nie dzielą."""
    joined = re.sub(r"(?<=\d)[,.]\s*(?=\d)", " ", text)
    return any(len(spoken_digits(part)) >= PHONE_LENGTH for part in re.split(r"[,.;:?!]", joined))


def is_phone_said(phone: str, client_words: Sequence[str]) -> bool:
    """Czy numer da się złożyć z kilku kawałków tego, co powiedział klient."""
    rest = phone_digits(phone)
    said = "".join(spoken_digits(text) for text in client_words)
    if not rest or len(said) < len(rest):
        return False
    for _ in range(MAX_PHONE_PIECES):
        size = next((size for size in range(len(rest), 0, -1) if rest[:size] in said), 0)
        rest = rest[size:]
        if not rest:
            return True
    return False


def is_name_said(name: str, client_words: Sequence[str]) -> bool:
    """Czy każde słowo imienia padło, także odmienione, np. „na Annę” albo „na Marka”."""
    said = {word for text in client_words for word in re.findall(r"\w+", fold(text))} - NOT_NAMES
    names = [word for word in re.findall(r"\w+", fold(name)) if word not in TITLES]
    return bool(names) and all(any(is_same_name(one, word) for word in said) for one in names)


def is_same_name(name: str, word: str) -> bool:
    if word == name:
        return True
    stem = name.rstrip(VOWELS)
    if stem == name and len(name) > 3 and name[-2] == "e":
        # Marek i Marka, Paweł i Pawła.
        stem = name[:-2]
    longest = len(name) + (MAX_ENDING if len(stem) > 2 else 0)
    return len(stem) > 1 and word.startswith(stem) and len(stem) < len(word) <= longest


@dataclass(frozen=True)
class ColourWish:
    """Czego klient chce co do koloru."""

    named: frozenset[str] = frozenset()
    # „Byle nie szary” zostawia wybór pozostałych kolorów modelowi.
    excluded: frozenset[str] = frozenset()
    is_open: bool = False
    # „Zielonych”, gdy klient ostatnio podał tylko kolor spoza oferty.
    missing: str | None = None

    def keep(self, colours: Sequence[str]) -> list[str]:
        """Kolory od modelu, które wynikają ze słów klienta."""
        return [
            one
            for one in colours
            if one in self.named or (self.is_open and one not in self.excluded)
        ]


def read_colours(client_words: Sequence[str]) -> ColourWish:
    """Życzenie z całej rozmowy. Nowy kolor nie kasuje starszych, bo „czarny też może być”."""
    wish = ColourWish()
    for text in client_words:
        folded = fold(text)
        if ANY_COLOUR.search(folded):
            wish = ColourWish()
            continue
        wanted, refused, others = set(), set(), []
        refused_to: int | None = None
        for match in COLOUR.finditer(folded):
            name = COLOUR_NAMES[int((match.lastgroup or "c0")[1:])]
            before = folded[: match.start()]
            if OWN_CAR.search(before):
                continue
            goes_on = refused_to is not None and SAME_LIST.fullmatch(before[refused_to:])
            if goes_on or NOT_COLOUR.search(before):
                refused.add(name)
                # Po przecinku bez spójnika zaczyna się życzenie: „nie szary, czarny”.
                refused_to = match.end()
            elif name in COLOUR_WORDS:
                wanted.add(name)
            else:
                others.append(name)
        is_vague = VAGUE_COLOUR.search(COLOUR.sub(" ; ", folded)) is not None
        if others and not wanted:
            # Zielonego nie wolno zamienić na szary, choć szary padł wcześniej.
            wish = ColourWish(missing=others[0])
        elif wanted or refused or is_vague:
            wish = ColourWish(
                named=(wish.named | wanted) - refused,
                excluded=(wish.excluded | refused) - wanted,
                is_open=is_vague or not wanted and (bool(refused) or wish.is_open),
            )
    return wish


def no_such_colour(missing: str) -> str:
    return f"{missing} aut teraz nie mamy."


def ask_for_missing(
    name: str, phone: str, client_words: Sequence[str], ask_both: str
) -> dict[str, Any] | None:
    """Pytanie o dane, których klient nie podał. `None` oznacza, że komplet jest od klienta."""
    name_said = is_name_said(name, client_words)
    phone_said = is_phone_said(phone, client_words)
    if not name_said and not phone_said:
        return {SAY: ask_both}
    tried = any(len(spoken_digits(text)) >= PHONE_ATTEMPT for text in client_words)
    ask_phone = {SAY: ASK_PHONE_AGAIN if tried else ASK_PHONE}
    try:
        if name.strip():
            parse_name(name)
        if not phone_digits(phone):
            return ask_phone
        parse_phone(phone)
    except ValueError as error:
        return hint(str(error))
    if not phone_said:
        return ask_phone
    if not name.strip():
        return {SAY: ASK_NAME}
    return None if name_said else hint(NAME_NOT_SAID)
