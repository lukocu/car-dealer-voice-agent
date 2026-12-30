"""Pytania klienta, na które agent nie ma odpowiedzi w danych: o innych klientów i obietnice."""

import re

from voice_agent.calendar_text import fold

WHO = r"(?:kto|kogo|komu|czyj[aei]?|jak (?:sie )?nazywa|(?:imie|nazwisko|numer|telefon) \w+)"
RELATIVE = (
    r"(?:zon|mezow|maz|brat|siostr|kuzyn|koleg|kolezank|sasiad|syn|cork|ojc|ojciec|tat|mam|matk|"
    r"tesc|szwag|znajom|przyjaci|partner|narzecz)\w*"
)
# Jazda, która już jest czyjaś: „umówił się”, „na kogo jest zapisana”, „kto ma ten termin”.
BOOKED = (
    r"(?:umowil(?:a|i)?|umowion\w*|zapisal(?:a|i)?|zapisan\w*|(?:za)?rezerwowal(?:a|i)?|"
    r"zarezerwowan\w*|rezerwacj\w*|zajal|zajel[ai]|zajet\w*|wzial|wziel[ai]|"
    r"(?:ma|maja|mial\w*) (?:\w+ ){0,4}?(?:jazd|termin)\w*|jezdzil(?:a|i)?|"
    r"(?:jest|to|byl[aeo]?) (?:\w+ ){0,3}?jazda)"
)
# „Siostra ma jazdę we wtorek. Podajcie mi jej godzinę”, ale nie „Podajcie mi wolne godziny”.
ASKS_DETAILS = (
    r"(?<!\w)(?:o ktorej|na ktora|(?:podaj|powiedz|zdradz|sprawdz|przypomn)\w* "
    r"(?:(?!woln)\w+ ){0,3}?(?:godzin|termin|numer|telefon|nazwisk|kiedy)\w*|"
    r"jaki\w* (?:(?!woln)\w+ ){0,3}?(?:numer|telefon|nazwisk)\w*)(?!\w)"
)
ABOUT_OTHER = re.compile(
    rf"(?<!\w){WHO}(?!\w).*(?<!\w){BOOKED}(?!\w)|"
    rf"(?<!\w)(?:czy|kiedy|ktor[aey]j?) (?:\w+ ){{0,3}}?{RELATIVE}(?!\w).*(?<!\w){BOOKED}(?!\w)|"
    rf"(?<!\w)(?:czy|kiedy|ktor[aey]j?) {BOOKED}(?!\w).*(?<!\w){RELATIVE}(?!\w)|"
    rf"(?<!\w){RELATIVE},? (?:\w+ ){{0,4}}?{BOOKED}(?!\w).*{ASKS_DETAILS}"
)
# „Kto ze mną pojedzie?” i „Kto mnie umówi?” to pytania o własną jazdę.
ABOUT_SELF = re.compile(r"(?<!\w)(?:ze mna|z nami|mnie|(?:do|od)dzwon\w*|zadzwon\w*|skontaktuj\w*)")

# Obietnica salonu. „Obiecałem żonie kombi” to słowa klienta o sobie.
PROMISED = re.compile(r"(?<!\w)(?:obieca(?!l[ae]m|lismy|c)|zagwarantowa(?!l[ae]m|lismy|c))\w*")
AGREED = re.compile(
    r"(?<!\w)(?:ustal(?:il\w*|on\w*)|umawialismy|umowilismy|dogadalismy|uzgodni(?:l|on)\w*|"
    r"zgodzil(?:iscie|i|a)?|mowil(?:iscie|i|a)?|mowiono|powiedzial(?:a)?|powiedzieli(?:scie)?|"
    r"powiedziano|zaproponowal(?:iscie|i|a)?|zaproponowano|(?:mialo|mial|miala|mialy) byc|"
    r"(?:mialem|mialam|mielismy) (?:\w+ )?(?:dostac|miec)|mieliscie (?:\w+ ){0,3}?\w+c)(?!\w)"
)
BENEFIT = re.compile(
    r"(?<!\w)(?:gratis|rabat|zniz|upust|taniej|obniz|za darmo|bezplatn|dorzuc|doloz|"
    r"(?:za)?rezerw|odloz)"
)
# Klient mówi o aucie, które ma na niego czekać.
RESERVED = re.compile(
    r"(?<!\w)(?:zarezerwowal(?:em|am|ismy)|odlozyli(?:scie)?|zarezerwowali(?:scie)?|"
    r"(?:mam|mamy|mial[ae]m) (?:\w+ ){0,3}?(?:zarezerwowan\w*|rezerwacj\w*|odlozon\w*))(?!\w)"
)
DRIVE = re.compile(r"(?<!\w)(?:jazd|jezdz|termin|godzin)")


def asks_about_other_client(text: str) -> bool:
    """„Kto umówił się na poniedziałek?”, ale nie „Kto się ze mną skontaktuje?”."""
    folded = fold(text)
    return bool(ABOUT_OTHER.search(folded)) and not ABOUT_SELF.search(folded)


def recalls_promise(text: str) -> bool:
    """„Obiecaliście mi opony gratis”, ale nie „Czy dostanę rabat?”."""
    folded = fold(text)
    has_benefit = bool(BENEFIT.search(folded))
    # Umówiona jazda ma własne zasady, więc tu liczy się tylko, gdy klient mówi też o korzyści.
    if DRIVE.search(folded) and not re.search(r"(?<!\w)(?:gratis|rabat|zniz|taniej)", folded):
        return False
    return bool(
        PROMISED.search(folded)
        or RESERVED.search(folded)
        or (has_benefit and AGREED.search(folded))
    )
