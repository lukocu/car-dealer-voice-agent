"""Sama liczba w odpowiedzi klienta, np. „15..”.

Rozpoznawanie mowy zapisuje „piętnasta” i „piętnastego” tak samo, jako „15.”. Dopiero ostatnie
pytanie asystenta mówi, czy to godzina, czy dzień.
"""

import re

from voice_agent.calendar_text import MONTH_NUMBERS, fold, ordinal

LAST_QUESTION = re.compile(r"[^.?!]*\?(?=[^?]*$)")
ASKS_HOUR = re.compile(r"(?<!\w)(?:godzin\w*|o ktorej|ktoras)(?!\w)")
ASKS_DAY = re.compile(r"(?<!\w)(?:dzien|dni\w*|date|kiedy)(?!\w)")

# Przed liczbą może stać tylko coś, co nie zmienia jej znaczenia. „Po 15” i „nie 15” to co innego.
OPENING = (
    r"(?:(?:a|to|moze|jednak|raczej|no|dobrze|dobra|tak|ok|okej|wole|poprosze|prosze|czy|wiec|"
    r"najlepiej|niech|bedzie|byc|jest|wolna|biore|wybieram|pasuje|odpowiada|mi|nam|ta|na)\s+)*"
)
NUMBER = r"(?P<number>\d{1,2})(?:-?(?:t|st|m)?(?:a|ej|ego|go))?"
# Dalej nie może stać numer telefonu, miesiąc ani rzecz, którą liczba opisuje.
CLOSING = (
    rf"(?!\W*(?:\d|(?:{'|'.join(MONTH_NUMBERS)})(?!\w)))"
    r"(?=\s*(?:$|[.,?!;]|(?:albo|lub|czy|jest|bedzie|byloby|bylaby|mi|nam|pasuj\w*|odpowiada|moze|"
    r"tez|poprosze|prosze|rano|po poludniu|wieczorem|o)(?!\w)))[.,]*"
)
ALONE = re.compile(rf"(?:^|(?<=[.,?!;]))(?P<before>\s*{OPENING}){NUMBER}{CLOSING}")
# Rozpoznawanie mowy dzieli też kwoty: „37. 000”, „15. Tysięcy”.
SPLIT_AMOUNT = re.compile(r"(?<=\d)[.,]+\s*(?=(?:000(?!\d)|tys|zl))")
AFTER_DIGIT = re.compile(r"\d[.,\s]*$")
WITH_MINUTES = re.compile(
    rf"\s*{OPENING}(?P<hour>[01]?\d|2[0-3])[.,\s]+(?P<minutes>00|15|30|45)[.,?!\s]*"
)
# „A 15. Jest wolna?” pyta o godzinę bez względu na to, co mówił asystent.
IS_IT_FREE = re.compile(r"\s*(?:jest |bedzie |tez )*(?:woln|zajet|dostepn)a(?!\w)")
AFTERNOON = re.compile(r"\s*po poludniu(?!\w)")


def read_bare_number(text: str, heard: str, about_hour: bool = False) -> str:
    """Wypowiedź po `fold`, w której sama liczba jest już godziną albo dniem. Bez niej: `text`.

    `about_hour` mówi, że brakuje tylko godziny albo że asystent właśnie jakąś podał.
    """
    folded = fold(text)
    if SPLIT_AMOUNT.search(folded):
        text = folded = SPLIT_AMOUNT.sub(" ", folded)
    question = LAST_QUESTION.search(fold(heard))
    asked = question[0] if question else fold(heard)
    asks_hour, asks_day = bool(ASKS_HOUR.search(asked)), bool(ASKS_DAY.search(asked))
    if asks_hour and not asks_day and (clock := WITH_MINUTES.fullmatch(folded)):
        return f"o {clock['hour']}:{clock['minutes']}"
    for match in ALONE.finditer(folded):
        if AFTER_DIGIT.search(folded[: match.start()]):
            # To dalsza część numeru telefonu.
            continue
        number, rest = int(match["number"]), folded[match.end() :]
        if asks_day and not asks_hour and 1 <= number <= 31:
            read = f"dnia {fold(ordinal(number, 'ego'))}"
        elif (
            (asks_hour and not asks_day)
            or IS_IT_FREE.match(rest)
            or (about_hour and not asks_day and not match.start() and not rest.strip(" .,!?"))
        ):
            # „3.” to trzecia z propozycji albo piętnasta, więc trzeba dopytać.
            if number not in range(7, 21) and not (number and AFTERNOON.match(rest)):
                continue
            read = f"o {number}"
        else:
            continue
        return f"{folded[: match.start()]}{match['before']}{read} {rest}"
    return text
