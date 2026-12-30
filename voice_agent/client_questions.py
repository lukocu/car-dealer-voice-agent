"""Pytania klienta, na które agent nie ma odpowiedzi w danych, np. o innych klientów i o rabat."""

import re
from enum import Enum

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


class Topic(Enum):
    """Sprawa dla pracownika salonu. O żadnej z nich nie ma nic w danych aut."""

    DISCOUNT = "rabat"
    FINANCE = "kredyt i leasing"
    TRADE_IN = "auto w rozliczeniu"
    HISTORY = "historia auta"
    SERVICE = "montaż i usługi"


OWN = r"(?:moj|swoj|star|nasz)\w*"
# „Czy ma hak?” to pytanie o wyposażenie z danych, a „Zamontujecie hak?” już o usługę.
TOPICS = {
    Topic.DISCOUNT: re.compile(
        r"(?<!\w)(?:rabat\w*|zniz(?:k|ec)\w*|[uo]pust\w*|(?:wy)?negocj\w*|"
        r"(?:po|u)?targowac|utarg\w*|(?:zej|spus|opus|obniz)\w* (?:\w+ ){0,3}?cen\w*|"
        r"cen\w* (?:\w+ ){0,2}?(?:obniz|opus|spus)\w*|"
        # „Macie coś taniej?” to prośba o inne auto.
        r"(?:mozna|da sie|sprzeda\w*|odda\w*|pojdzie|dostane|kupie) "
        r"(?:(?!cos|inn)\w+ ){0,3}?taniej)(?!\w)"
    ),
    Topic.FINANCE: re.compile(
        r"(?<!\w)(?:kredyt\w*|rat(?:a|y|e|ach|ami|alny\w*|alna|alnie)|w racie|leasing\w*|"
        r"finansowani\w*|sfinansow\w*|pozyczk\w*|najem dlugo\w*)(?!\w)"
    ),
    Topic.TRADE_IN: re.compile(
        r"(?<!\w)(?:rozliczeni\w*|odkup\w*|skup\w* (?:aut|samoch)\w*|"
        rf"(?:wezmie|wezmiecie|przyjmie|przyjmiecie|przyjmujecie|kupicie|zostawic|oddac|sprzedac|"
        rf"zamienic|wymienic) (?:ode mnie |u was |wam )?{OWN} "
        r"(?!jazd|termin|godzin|numer)\w+)(?!\w)"
    ),
    Topic.HISTORY: re.compile(
        r"(?<!\w)(?:histori\w*|serwisow\w*|serwisie|ksiazk\w* (?:serwis|przegl)\w*|"
        r"przeglad(?:u|y|zie|em|ow)?(?! (?:ofert|aut|samoch))|(?:bez|po)?wypad(?:k\w*|ek)|"
        r"(?:bez|po)wypadkow\w*|bit[aey]|stluczk\w*|kolizj\w*|(?:poprzedni\w* )?wlasciciel\w*|"
        r"rozrzad\w*)(?!\w)"
    ),
    Topic.SERVICE: re.compile(
        r"(?<!\w)(?:(?:za|do)?montuj\w*|(?:za|do)montow(?:ac|ani)\w*|montaz\w*|"
        r"(?:do)?instalujecie|zainstalow(?:ac|ani)\w*|dokup\w*|doposaz\w*|opon\w*|zimowk\w*|"
        r"gwarancj\w*|ubezpiecz\w*|przerejestr\w*|rejestracj\w*|dowoz\w*|dowiez\w*|"
        r"przywiez\w*|dostaw[aeyi]\w*|dostarcz\w*|naprawi\w*|napraw[aey]?|"
        r"dorzuc\w*|przyciemni\w*)(?!\w)"
    ),
}
ASKING = re.compile(
    r"^(?:(?:a|i|no|to|tak|wiec|dobrze|ale|oraz) )*(?:czy|da sie|jak\w*|ile|kiedy|kto|kogo|gdzie|"
    r"mozna|moge|mozemy|ktor\w*|macie|robicie|dostan\w*)(?!\w)"
)
REQUESTING = re.compile(
    r"(?<!\w)(?:prosz\w*|poprosz\w*|chc[eia]\w*|chcial\w*|daj\w*|dorzucci?e|interesuj\w*|"
    r"zainteresowan\w*|licz[ey]|zalezy|potrzebuje|zapytac|pytam|pytanie|powiedz\w*)(?!\w)"
)
# „Miałem wypadek” to historia klienta, a nie auta.
NOT_WANTED = re.compile(
    r"(?<!\w)(?:bez|nie (?:chc\w*|potrzebuj\w*|interesuj\w*|pytam)|"
    r"mial[ea]m (?:\w+ ){0,2}?(?:wypad|stlucz|kolizj)\w*)(?!\w)"
)
# Na resztę takiej wypowiedzi odpowiedź jest w danych auta, więc gotowe zdanie by ją pominęło.
ABOUT_CAR_DATA = re.compile(
    r"(?<!\w)(?:przebieg\w*|rocznik\w*|jak\w* (?:\w+ )?(?:moc|kolor)\w*|ile (?:\w+ )?koni|"
    r"skrzyni\w*|jaki\w* paliw\w*|"
    r"ile (?:\w+ )?kosztuje(?! (?:montaz|dostaw|gwaranc|opon|rejestr|ubezp|zamont))|"
    r"(?:jaka jest|jaka to) cena|"
    r"czy (?:\w+ ){0,2}?ma(?! ksiazk))(?!\w)"
)
ABOUT_DRIVE = re.compile(r"(?<!\w)(?:jazd|przejech|przejazdz|umow(?!a|e|y)|umaw|zarezerw)")


def asks_about_other_client(text: str) -> bool:
    """„Kto umówił się na poniedziałek?”, ale nie „Kto się ze mną skontaktuje?”."""
    folded = fold(text)
    return bool(ABOUT_OTHER.search(folded)) and not ABOUT_SELF.search(folded)


def outside_offer(text: str) -> Topic | None:
    """„Da się na raty?” i „Zamontujecie hak?”, ale nie „Czy ma hak?” ani „Kredyt już mam”."""
    folded = fold(text)
    if ABOUT_CAR_DATA.search(folded) or ABOUT_DRIVE.search(folded):
        return None
    if recalls_promise(text) or asks_about_other_client(text):
        return None
    for sentence in re.findall(r"[^.!?;]+[.!?;]*", folded):
        clauses = [clause.strip(" .!;") for clause in sentence.split(",")]
        for clause in clauses:
            topic = next((one for one, words in TOPICS.items() if words.search(clause)), None)
            if topic is None or NOT_WANTED.search(clause):
                continue
            is_question = clause.endswith("?") or ASKING.search(clause)
            if is_question or REQUESTING.search(sentence):
                return topic
    return None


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
