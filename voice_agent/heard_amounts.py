"""Kwoty zniekształcone przez rozpoznawanie mowy, np. „trzydziestu siedmiu 1000 złotych”.

Zapis, który ma jedno znaczenie, naprawiamy, zanim zobaczy go model i reszta programu. Gdy kwoty nie
da się odtworzyć, np. „37 0 złoty”, asystent o nią pyta.
"""

import re
from collections.abc import Callable

from voice_agent.calendar_text import fold
from voice_agent.price_guard import NUMERALS

AMOUNT_QUESTION = "Nie mam pewności, czy dobrze słyszę kwotę. Do jakiej kwoty szukamy auta?"
AMOUNT_AGAIN = "Nadal nie słyszę całej kwoty. Proszę powiedzieć ją jeszcze raz, powoli."

WORDS = "|".join(sorted((word for word in NUMERALS if word != "pol"), key=len, reverse=True))
# Przed kwotą nie może stać inna liczba, bo to może być numer telefonu.
START = r"(?<![\w.,-])(?<!\d )(?<!\d[.,?] )"
# „trzydziestu siedmiu 1000”, „37 1000”
THOUSAND_AS_DIGITS = re.compile(
    rf"{START}(?P<count>(?:{WORDS})(?: (?:{WORDS}))*|\d{{1,3}}) 1000(?![\d-]|[.,]? \d)"
)
# „30 7000”, „100 20 5000”
SPLIT_THOUSANDS = re.compile(
    rf"{START}(?:(?P<hundreds>[1-9]00) )?(?P<tens>[2-9]0) (?P<ones>[1-9])000(?![\d-]|[.,]? \d)"
)
# „40? 2 i pół tysiąca”, „30 7 tysięcy”
SPLIT_COUNT = re.compile(
    rf"{START}(?P<tens>[2-9]0)[.,?]? (?P<ones>[1-9])(?= (?:i pol )?(?:tysi|tys(?!\w)))"
)
LOST_ZEROS = re.compile(rf"{START}[1-9]\d{{0,2}}[.,]? 0(?![\d-]|[.,:]\d|[.,]? \d)")
# „37” w odpowiedzi na pytanie o kwotę to tysiące.
ONLY_COUNT = re.compile(
    rf"\W*(?:(?:do|to|no|okolo|tak|gdzies) )*(?:(?:{WORDS})(?: (?:{WORDS}))*|[1-9]\d{{0,2}})[.!\s]*"
)
CURRENCY = re.compile(r"[.,]? (?:zl(?!\w)|zlot)")
LIMIT = re.compile(
    r"(?<!\w)(?:do|okolo|najwyzej|maksymalnie|maksimum|budzet\w*|ponizej|kwot\w*)"
    r"(?: (?:to|mam|do|okolo))* $"
)


def whole_amounts(text: str, heard: str = "") -> str:
    """Wypowiedź klienta, w której kwota rozbita przez zapis mowy jest znów całością.

    `heard` to poprzednie zdanie asystenta. Po naszym pytaniu o kwotę „37” to 37 tysięcy.
    """
    asked = AMOUNT_QUESTION in heard or AMOUNT_AGAIN in heard
    if asked and ONLY_COUNT.fullmatch(fold(text)):
        return text.rstrip(" .!") + " tysięcy."
    text = _replace(THOUSAND_AS_DIGITS, text, lambda match, said: f"{said} tysięcy")
    text = _replace(
        SPLIT_THOUSANDS,
        text,
        lambda match, _: str(
            (int(match["hundreds"] or 0) + int(match["tens"]) + int(match["ones"])) * 1000
        ),
    )
    return _replace(
        SPLIT_COUNT, text, lambda match, _: str(int(match["tens"]) + int(match["ones"]))
    )


def _replace(
    pattern: re.Pattern[str], text: str, whole: Callable[[re.Match[str], str], str]
) -> str:
    """Szuka w tekście bez polskich znaków, a zmienia oryginał. `fold` nie zmienia długości."""
    for match in reversed(list(pattern.finditer(fold(text)))):
        said = text[match.start() : match.end()].rsplit(" ", 1)[0]
        text = text[: match.start()] + whole(match, said) + text[match.end() :]
    return text


def amount_question(text: str, heard: str) -> str | None:
    """Pytanie o kwotę, której nie da się odczytać. To samo zdanie nie pada dwa razy z rzędu."""
    if not is_unclear_amount(text):
        return None
    return AMOUNT_AGAIN if AMOUNT_QUESTION in heard else AMOUNT_QUESTION


def is_unclear_amount(text: str) -> bool:
    """Czy klient podał kwotę, po której zostały tylko początek i zero, np. „Do 37 0 złoty”."""
    folded = fold(text)
    return any(
        CURRENCY.match(folded, match.end()) or LIMIT.search(folded[: match.start()])
        for match in LOST_ZEROS.finditer(folded)
    )
