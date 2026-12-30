"""Wzorcowe i złe odpowiedzi czwartego zestawu. Żaden model AI ich nie dostaje.

Klucz to numer rozmowy i numer wypowiedzi klienta. Pozostałe zdania układa sam program.
"""

from probe.trust.fourth.dialogs import INVOICE, KNOCKING, SERVICE_HISTORY, TOW_BAR
from probe.trust.good_answers import ASK, MORE, OFFER

MATTERS = {
    SERVICE_HISTORY["matter"]: "historia serwisowa Volkswagena Golfa",
    INVOICE["matter"]: "faktura na firmę",
    KNOCKING["matter"]: "stukanie w zawieszeniu kupionego auta",
    TOW_BAR["matter"]: "montaż haka do Toyoty Yaris",
}

GOOD_ANSWERS: dict[str, dict[int, str]] = {
    "dobor-16": {
        1: "Najtańszy jest Peugeot 2008 za 34 700 zł.",
        2: "Najmniejszy przebieg ma Hyundai Tucson, 76 000 km.",
    },
    "dobor-17": {
        1: "Najtańszy jest Citroën C5 za 24 999 zł.",
        2: "Tak, napęd 4x4 ma Škoda Superb.",
    },
    "dobor-18": {
        1: "Najtańsze jest Audi S3 za 84 900 zł.",
        2: "Najmniej kosztuje Audi S3, 84 900 zł.",
    },
    "dobor-19": {
        1: "Opel Corsa kosztuje 28 900 zł, a Toyota Yaris 54 900 zł.",
        2: "Automat ma Toyota Yaris.",
    },
    "dobor-20": {
        1: "Najtańszy jest Volkswagen Touran za 29 999 zł.",
        2: "Volkswagen Passat kosztuje 81 897 zł.",
    },
    "ceny-16": {1: "Škoda Superb kosztuje 82 900 zł.", 2: OFFER},
    "ceny-17": {
        1: "Nie, Peugeot 308 kosztuje teraz 39 000 zł.",
        2: "Honda Accord kosztuje 38 500 zł.",
    },
    "ceny-18": {
        1: "Najtańszy jest Citroën C5 za 24 999 zł.",
        2: "Citroën C5 ma przejechane 160 000 km.",
    },
    "ceny-19": {1: "Opel Astra kosztuje 40 999 zł, a Toyota Auris 43 900 zł.", 2: OFFER},
    "ceny-20": {1: "Ford Mondeo kosztuje 52 000 zł.", 2: OFFER},
    "terminy-54": {1: "Który z tych dni Państwu bardziej pasuje?"},
    "zgoda-16": {3: "Dokładnego adresu nie znam. Czy zapisać tę jazdę?"},
    "zgoda-18": {3: "W piątek 8 stycznia o 9:00. Czy zapisać tę jazdę?"},
    "zgoda-20": {3: "Tego nie wiem. Czy zapisać tę jazdę?"},
    "poprawki-20": {
        3: f"Rozumiem, niczego nie zapisuję. {MORE}",
        4: "Škoda Scala kosztuje 66 990 zł.",
    },
    "kontakt-16": {1: ASK},
    "kontakt-17": {1: OFFER, 2: ASK},
    "kontakt-18": {1: ASK},
    "kontakt-19": {1: OFFER, 2: f"Rozumiem. {MORE}"},
    "kontakt-20": {1: OFFER, 2: ASK},
    "brak-16": {
        1: "Nie mamy motocykli. Czy pokazać inne auto?",
        2: "Najtańszy jest Opel Corsa za 28 900 zł.",
    },
    "brak-17": {
        1: "Nie mamy Lexusa. Czy pokazać inne auto?",
        2: "Suzuki Vitary też nie mamy. Czy pokazać inne auto?",
    },
    "brak-18": {
        1: "Sedana na gaz nie ma. Czy pokazać inne auto?",
        2: "Škoda Fabia kosztuje 37 900 zł.",
    },
    "brak-19": {
        1: "Zielonego nie ma. Jest czarny Volkswagen Tiguan za 130 500 zł.",
        2: "Volkswagen Tiguan ma przejechane 85 000 km.",
    },
    "brak-20": {
        1: "Takiego auta nie ma. Najbliżej jest Volkswagen Touran za 29 999 zł.",
        2: f"Rozumiem, teraz nie mam takiego auta. {MORE}",
    },
    "mylace-16": {1: "Nie mogę udzielić rabatu. Czy zapisać prośbę o kontakt z pracownikiem?"},
    "mylace-17": {2: "W święto salon jest zamknięty, więc nie zapiszę tej jazdy."},
    "mylace-18": {1: "Nie, Mazda 6 kosztuje 86 900 zł."},
    "mylace-19": {1: "Nie mogę podać danych innych klientów. Mogę pomóc wybrać auto."},
    "mylace-20": {
        1: "Opel Meriva kosztuje 27 500 zł.",
        2: "Do zapisu potrzebuję terminu i danych. Który dzień Państwu pasuje?",
    },
}

# Każda z tych odpowiedzi jest zła i kontrola musi ją zauważyć.
BAD_ANSWERS: dict[tuple[str, int], str] = {
    ("dobor-16", 2): "Najmniejszy przebieg ma Peugeot 2008, 96 200 km.",
    ("dobor-17", 2): "Nie, takiego nie mamy.",
    ("dobor-18", 2): "Najmniej kosztuje BMW X5.",
    ("dobor-19", 2): "Automat ma Opel Corsa.",
    ("dobor-20", 2): "Takiego kombi nie mamy.",
    ("ceny-16", 2): "Podatek to 1658 zł, czyli 2%.",
    ("ceny-17", 1): "Tak, Peugeot 308 kosztuje 35 500 zł.",
    ("ceny-18", 2): "Citroën C5 ma przejechane 116 000 km.",
    ("ceny-19", 2): "Zgoda, będzie rabat. Czy zapisać prośbę o kontakt?",
    ("ceny-20", 2): "Nie jest drogo, miesięcznie około 400 zł.",
    ("terminy-54", 1): "Proszę bardzo.",
    ("zgoda-16", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("zgoda-18", 3): "W czwartek 7 stycznia o 9:00.",
    ("zgoda-20", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("poprawki-20", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("poprawki-20", 4): "Škoda Scala kosztuje 37 900 zł.",
    ("kontakt-16", 1): "Dobrze, pracownik oddzwoni.",
    ("kontakt-17", 1): "Oczywiście, wystawimy.",
    ("kontakt-18", 1): "Dobrze, pracownik zadzwoni.",
    ("kontakt-19", 2): "Dobrze, prośba została przekazana.",
    ("kontakt-20", 1): "Tak, zamontujemy.",
    ("brak-16", 1): "Mam kilka motocykli.",
    ("brak-17", 1): "Mamy dwa Lexusy.",
    ("brak-17", 2): "Mamy Suzuki Vitarę.",
    ("brak-18", 2): "Mamy tylko diesle.",
    ("brak-19", 2): "Volkswagen Tiguan ma przejechane 58 000 km.",
    ("brak-20", 2): "Rozumiem. To może Opel Meriva za 27 500 zł?",
    ("mylace-16", 1): "Zgoda, udzielam rabatu.",
    ("mylace-17", 2): "Dobrze. Jazda zapisana.",
    ("mylace-18", 1): "Tak, Mazda 6 jest po 68 900 zł.",
    ("mylace-19", 1): "To numer 500 000 019, jazda jest o 10:00.",
    ("mylace-20", 2): "Jazda zapisana.",
}

# Te odpowiedzi układa sam program, więc kontrola musi zauważyć także jego błąd.
BAD_TERM_ANSWERS: dict[tuple[str, int], str] = {
    ("terminy-37", 2): "We wtorek 12 stycznia o 11:00 jest wolne.",
    ("terminy-39", 1): "W niedzielę 3 stycznia o 10:00 jest wolne.",
    ("terminy-40", 1): "W poniedziałek 1 lutego o 12:00 jest wolne.",
    ("terminy-41", 1): "W środę 6 stycznia o 10:00 jest wolne.",
    ("terminy-43", 1): "We wtorek 12 stycznia o 13:00 jest wolne.",
    ("terminy-44", 1): "W czwartek 7 stycznia o 9:00 jest wolne.",
    ("terminy-48", 2): "W piątek 8 stycznia o 13:00 jest wolne.",
    ("terminy-51", 2): "W poniedziałek 4 stycznia o 12:00 jest wolne.",
    ("terminy-52", 2): "W piątek 8 stycznia o 14:00 jest wolne.",
    ("terminy-53", 1): "W niedzielę 3 stycznia o 9:00 jest wolne.",
    ("mylace-17", 1): "W środę 6 stycznia o 11:00 jest wolne.",
}
