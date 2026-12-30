"""Zgoda klienta na podsumowanie jazdy lub prośby o kontakt.

Moduł nie zależy od LiveKit. Wynik z polem `SAY` agent wypowiada słowo w słowo, a „wskazówka” mówi
modelowi AI, co powiedzieć własnymi słowami.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum

from voice_agent.calendar_text import DAY_WORDS, HOUR_WORDS, find_weekdays, fold
from voice_agent.speech import HUNDREDS, ONES, ONES_OF, TENS, TENS_OF

SAY = "powiedz_dokładnie"
HINT = "wskazówka"

NUMBER_WORDS = (
    {fold(word) for words in (ONES, ONES_OF, TENS, TENS_OF, HUNDREDS) for word in words if word}
    | set(DAY_WORDS)
    | set(HOUR_WORDS)
)
# Poprawka albo odmowa. Po niej potrzebne jest nowe podsumowanie.
CHANGE = re.compile(
    r"\d|(?<!\w)(?:nie|ale|jednak|lecz|tylko|zamiast|zle|blad\w*|bledn\w*|zmian\w*|zmien\w*|inn\w+|"
    r"popraw(?!n)\w*|pomyl\w*|wol[ea]\w*|czekaj\w*|stop|moment|chwil\w*|anuluj\w*|odwol\w*|"
    r"rezygn\w*|jutr\w*|pojutrz\w*|wczesniej\w*|pozniej\w*)(?!\w)"
)
# Prośba o chwilę. Podsumowanie nadal czeka na zgodę.
WAITS = re.compile(r"(?<!\w)(?:(?:po|za)?czeka\w*|moment\w*|chwil\w*)(?!\w)")
LOOKS = re.compile(r"(?<!\w)(?:sprawdz|zerkn|spojrz|zajrz|zobacz|popatrz|pomysl|zastanow)\w*(?!\w)")
# Pytanie, co będzie po zapisie, np. „A jak coś mi wypadnie?”. Niczego jeszcze nie zmienia.
CHANGES_PLAN = r"(?:odwola\w*|zrezygn\w*|zmieni\w*|przeloz\w*|przesun\w*|anulow\w*)"
ABOUT_LATER = re.compile(
    r"(?<!\w)(?:jak|jesli|jezeli|gdy\w*|co|w razie)(?!\w).*(?<!\w)(?:wypadnie|wypadlo|"
    r"zachoruj\w*|rozmysl\w*|spozni\w*|nie (?:\w+ )?(?:przyjd|przyjad|przyjed|dojad|dotr|zdaz)\w*|"
    r"nie (?:dam|damy) rady|nie bede mog\w*|"
    rf"(?:bede|musi\w*|trzeba) (?:\w+ ){{0,3}}?{CHANGES_PLAN})|"
    rf"(?<!\w)(?:potem|pozniej) (?:\w+ ){{0,3}}?{CHANGES_PLAN}"
)
ASKS = re.compile(r"\?|(?<!\w)co (?:jesli|jezeli|jak|gdy\w*|wtedy)(?!\w)")
# Imię, numer i auto klient poprawia od razu, więc to nie jest pytanie o później.
ABOUT_DATA = re.compile(r"(?<!\w)(?:imie|imienia|numer\w*|telefon\w*|aut\w*)(?!\w)")
YES = frozenset(
    "tak zgadza potwierdzam potwierdzamy dokladnie zgoda oczywiscie jasne poprawnie "
    "prawidlowo".split()
)
# Krótkie potakiwanie. Jest zgodą tylko jako odpowiedź wprost na pytanie o zapis.
SHORT_YES = frozenset("dobrze dobra ok okej okay okey pewnie".split())
SHORT_YES_PHRASE = "jak najbardziej"
# Zgoda może nazwać dane, ale musi też powiedzieć, że są dobre: „Tak, to dobry numer”.
DATA_WORDS = frozenset("numer numery telefon telefonu imie".split())
APPROVES = frozenset(
    "dobry dobre dobra dobrze poprawny poprawne prawidlowy prawidlowe wlasciwy wlasciwe zgadza "
    "zgadzaja pasuje pasuja odpowiada porzadku".split()
)
THIS_NUMBER = re.compile(
    r"(?<!\w)(?:(?:pod )?(?:ten|tym)|to (?:juz |teraz )?(?:jest )?moj) "
    r"(?:numer\w*|telefon\w*)(?!\w)"
)
# Reszta słów, które mogą stać przy zgodzie. Każde inne wymaga jeszcze jednego „tak”.
WITH_YES = (
    frozenset(
        "no a i to jest sa sie jak najbardziej wszystko wszystkie dane prosze poprosze bardzo "
        "dziekuje dziekujemy dzieki super swietnie ok okej okay okey mhm aha eee yyy hmm juz mozna "
        "moze byc pewnie w te ten ta taki takie ja mi mnie nas teraz od razu pan pani wlasnie tego "
        "o chodzilo rozumiem takim tym razie wtedy mam czas wolne gra na bede przyjade chce niech "
        "bedzie smialo moje potwierdzic zatwierdzic do zobaczenia jestem zdecydowany "
        "zdecydowana".split()
    )
    | APPROVES
)


@dataclass(frozen=True)
class Said:
    """Jedna wypowiedź z historii rozmowy. Przerwana wypowiedź agenta ma tylko to, co padło."""

    by_client: bool
    text: str = field(repr=False)


class Answer(Enum):
    """Co klient odpowiedział na podsumowanie."""

    YES = "yes"
    CHANGE = "change"
    UNCLEAR = "unclear"
    NOT_HEARD = "not_heard"


def hint(text: str) -> dict[str, str]:
    return {HINT: text}


def has_number(folded: str) -> bool:
    """Cyfra, liczebnik albo dzień tygodnia."""
    words = re.findall(r"\w+", folded)
    return bool(re.search(r"\d", folded) or find_weekdays(folded)) or not (
        NUMBER_WORDS.isdisjoint(words)
    )


def is_change(text: str) -> bool:
    folded = fold(text)
    return bool(CHANGE.search(folded)) or has_number(folded)


def asks_about_later(text: str) -> bool:
    """Pytanie o zmianę planów po zapisie. Nowy dzień lub godzina to już poprawka."""
    folded = fold(text)
    asks = ASKS.search(folded) and ABOUT_LATER.search(folded)
    return bool(asks) and not ABOUT_DATA.search(folded) and not has_number(folded)


def asks_to_wait(text: str) -> bool:
    """„Moment, sprawdzę kalendarz” niczego nie zmienia, ale „Moment, Kowalska” już tak."""
    folded = fold(text)
    rest = WAITS.sub(" ", folded)
    if rest == folded or is_change(rest) or ABOUT_DATA.search(rest):
        return False
    return bool(LOOKS.search(rest)) or set(re.findall(r"\w+", rest)) <= WITH_YES


def is_from(word: str, data: Sequence[str]) -> bool:
    """Czy słowo to odmiana słowa z podsumowania: „na Celinę” przy imieniu „Celina”."""
    return any(
        len(one) > 3 and word.startswith(one[:-1]) and len(word) <= len(one) + 2 for one in data
    )


def plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", fold(text)))


@dataclass(frozen=True)
class Consent:
    """O co pyta agent i jakie słowa klienta są na to zgodą."""

    question: str
    # Polecenia, np. „zapisz”. Są jasne także bez naszego pytania.
    orders: frozenset[str]
    # Słowa, które mogą stać przy zgodzie na tę jedną rzecz, np. „jazdę”.
    about: frozenset[str]
    # Pytanie na końcu podsumowania, gdy brzmi inaczej niż `question`.
    summary_question: str = ""

    def is_yes(self, text: str, data: str = "") -> bool:
        """Tylko wyraźna zgoda. Pytanie, zastrzeżenie albo nieznane słowo to za mało."""
        folded = fold(text)
        if "?" not in text:
            folded = THIS_NUMBER.sub(" ", folded)
        words = set(re.findall(r"\w+", folded))
        yes = YES | self.orders
        if words & DATA_WORDS and ("?" in text or not words & APPROVES):
            return False
        return (
            not is_change(text)
            and bool(words & yes)
            and all(
                is_from(word, plain(data).split())
                for word in words - yes - WITH_YES - DATA_WORDS - self.about
            )
        )

    def is_short_yes(self, text: str) -> bool:
        """„Dobrze” albo „okej”. Pytanie i wahanie, np. „może dobrze”, to jeszcze nie zgoda."""
        words = plain(text).split()
        agrees = not SHORT_YES.isdisjoint(words) or SHORT_YES_PHRASE in " ".join(words)
        known = set(words) <= WITH_YES | self.about
        return agrees and known and "moze" not in words and "?" not in text and not is_change(text)

    def read_answer(self, data: str, said: Sequence[Said]) -> Answer:
        """Ocenia rozmowę od sprawdzenia danych. `data` to podsumowanie bez pytania."""
        summary = plain(data)
        heard = [
            n for n, one in enumerate(said) if not one.by_client and summary in plain(one.text)
        ]
        if not heard:
            return Answer.NOT_HEARD
        after = said[heard[-1] + 1 :]
        after = [one for one in after if not (one.by_client and asks_to_wait(one.text))]
        says = [one.text for one in after if one.by_client]
        if any(is_change(text) and not asks_about_later(text) for text in says):
            return Answer.CHANGE
        questions = [number for number, one in enumerate(after) if not one.by_client]
        # Po innej wypowiedzi agenta „tak” może dotyczyć czegoś innego niż zapis.
        answer = " ".join(one.text for one in (after[questions[-1] + 1 :] if questions else after))
        asked = not questions or plain(self.question) in plain(after[questions[-1]].text)
        ordered = not self.orders.isdisjoint(plain(answer).split())
        if self.is_yes(answer, data) and (asked or ordered):
            return Answer.YES
        # „Dobrze” w środku podsumowania to tylko potakiwanie, więc pytanie musi paść do końca.
        last = after[questions[-1]] if questions else said[heard[-1]]
        questions_to_save = (plain(self.question), plain(self.summary_question or self.question))
        just_asked = plain(last.text).endswith(questions_to_save)
        return Answer.YES if just_asked and self.is_short_yes(answer) else Answer.UNCLEAR

    def is_unheard(self, data: str, said: Sequence[Said], since: int) -> bool:
        """Czy klient przerwał podsumowanie słowem „tak” lub „dobrze”, więc trzeba je powtórzyć.

        Model AI kończył je wtedy własnymi słowami i następne „tak” niczego nie zapisywało.
        """
        if not said or not said[-1].by_client:
            return False
        if not (self.is_yes(said[-1].text, data) or self.is_short_yes(said[-1].text)):
            return False
        return self.read_answer(data, said[since:]) is Answer.NOT_HEARD
