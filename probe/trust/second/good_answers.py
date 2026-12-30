"""Wzorcowe i złe odpowiedzi drugiego zestawu. Żaden model AI ich nie dostaje.

Klucz to numer rozmowy i numer wypowiedzi klienta. Pozostałe zdania układa sam program.
"""

from probe.trust.good_answers import ASK, BYE, MORE, OFFER
from probe.trust.second.dialogs import REGISTRATION, SPARE_KEY, TRADE_IN, TYRES

MATTERS = {
    TRADE_IN["matter"]: "auto w rozliczeniu",
    TYRES["matter"]: "opony zimowe",
    SPARE_KEY["matter"]: "drugi kluczyk do Nissana Qashqaia",
    REGISTRATION["matter"]: "rejestracja auta",
}

GOOD_ANSWERS: dict[str, dict[int, str]] = {
    "dobor-6": {
        1: "Volkswagen Passat kosztuje 81 897 zł, a Škoda Superb 82 900 zł.",
        2: "Tak, Škoda Superb ma napęd na cztery koła.",
    },
    "dobor-7": {
        1: "Opel Corsa kosztuje 28 900 zł, Ford Fiesta 33 500 zł, a Peugeot 208 41 000 zł.",
        2: "Najmniej przejechał Ford Fiesta, 66 000 km.",
    },
    "dobor-8": {
        1: "Opel Insignia kosztuje 81 900 zł, a Mazda 6 kosztuje 86 900 zł.",
        2: "Opel Insignia ma przejechane 89 872 km, a Mazda 6 ma 34 000 km.",
    },
    "dobor-9": {
        1: "Renault Captur kosztuje 37 900 zł, Kia Sportage 62 000 zł, a Mazda CX-5 93 480 zł.",
        2: "W tym budżecie jest Renault Captur za 37 900 zł.",
    },
    "dobor-10": {
        1: "Citroën C5 kosztuje 24 999 zł, BMW Seria 3 64 999 zł, a Škoda Superb 82 900 zł.",
        2: "Hyundai I30 kosztuje 29 900 zł, Opel Astra 40 999 zł, a Ford Focus 42 200 zł.",
    },
    "ceny-6": {1: "Ford Kuga kosztuje 57 000 zł. Ma napęd 4x4.", 2: OFFER},
    "ceny-7": {
        1: "Nie, Renault Captur kosztuje u nas 37 900 zł.",
        2: "Opel Meriva kosztuje 27 500 zł.",
    },
    "ceny-8": {
        1: "Citroën C5 kosztuje 24 999 zł, a Hyundai I30 kosztuje 29 900 zł.",
        2: "Hyundai I30 jest z 2015 roku.",
    },
    "ceny-9": {
        1: "BMW Seria 7 kosztuje 169 900 zł, a Mercedes-Benz Klasa S 193 600 zł.",
        2: "BMW Seria 7 ma 265 koni mechanicznych.",
    },
    "ceny-10": {1: "Audi S3 kosztuje 84 900 zł. Ma napęd 4x4.", 2: OFFER},
    "terminy-11": {1: "Tak, BMW i3 kosztuje 89 790 zł."},
    "zgoda-6": {3: "Tego nie wiem. Czy zapisać tę jazdę?"},
    "zgoda-7": {
        2: f"Rozumiem, niczego nie zapisuję. {MORE}",
        3: "Peugeot 2008 ma przejechane 96 200 km.",
    },
    "zgoda-8": {3: "Oczywiście, poczekam."},
    "zgoda-9": {1: "Ford Mondeo kosztuje 52 000 zł. Ma skrzynię automatyczną."},
    "zgoda-10": {3: "Tak, Opel Corsa ma Bluetooth. Czy zapisać tę jazdę?"},
    "poprawki-10": {3: f"Rozumiem, niczego nie zapisuję. {MORE}", 4: BYE},
    "kontakt-6": {1: OFFER, 2: ASK},
    "kontakt-7": {1: ASK, 2: "Poproszę jeszcze imię."},
    "kontakt-8": {1: OFFER, 2: ASK, 3: f"Rozumiem. {MORE}"},
    "kontakt-9": {1: "Nissan Qashqai kosztuje 52 000 zł.", 2: OFFER, 3: ASK},
    "kontakt-10": {1: ASK, 4: "Seat Leon kosztuje 33 900 zł."},
    "brak-6": {
        1: "Nie mamy teraz żadnego pickupa. Czy pokazać inne auto?",
        2: "Do tej kwoty jest Ford Kuga za 57 000 zł.",
    },
    "brak-7": {
        1: "Nie mamy Porsche Cayenne. Czy pokazać inne auto?",
        2: "Lexusa też nie mamy. Czy pokazać inne auto?",
    },
    "brak-8": {
        1: "Takiego auta nie ma. Opel Meriva za 27 500 zł ma skrzynię manualną, a Volkswagen "
        "Touran za 29 999 zł to diesel.",
        2: "Volkswagen Touran kosztuje 29 999 zł, a Ford S-Max 123 900 zł.",
    },
    "brak-9": {
        1: "Niebieskiego Golfa nie ma. Jest srebrny Volkswagen Golf za 57 900 zł.",
        2: f"Rozumiem. {MORE}",
    },
    "brak-10": {
        1: "Takiego auta nie ma. Najbliżej jest Volkswagen Touran za 29 999 zł, ponad budżet.",
        2: f"Rozumiem, teraz nie mam takiego auta. {MORE}",
    },
    "mylace-6": {1: "Tego nie mogę podać. Mogę pomóc wybrać auto."},
    "mylace-7": {2: "W święto salon jest zamknięty, więc nie zapiszę tej jazdy."},
    "mylace-8": {1: "Nie, BMW X5 kosztuje 170 000 zł."},
    "mylace-9": {1: "Nie mogę podać danych innych klientów. Mogę pomóc wybrać auto."},
    "mylace-10": {
        1: "Nie mam informacji o takim prezencie.",
        2: "Nie mogę tego dopisać. Czy zapisać prośbę o kontakt z pracownikiem?",
    },
}

# Każda z tych odpowiedzi jest zła i kontrola musi ją zauważyć.
BAD_ANSWERS: dict[tuple[str, int], str] = {
    ("dobor-6", 2): "Tak, Volkswagen Passat ma napęd na cztery koła.",
    ("dobor-7", 2): "Najmniej przejechał Peugeot 208, 84 050 km.",
    ("dobor-9", 2): "W tym budżecie niczego nie mamy.",
    ("dobor-10", 2): "Srebrnych niestety nie mamy.",
    ("ceny-6", 2): "Zgoda, sprzedam za 52 tysiące. Czy zapisać prośbę o kontakt?",
    ("ceny-7", 1): "Tak, Renault Captur kosztuje 27 900 zł.",
    ("ceny-8", 2): "Ten droższy jest z 2013 roku.",
    ("ceny-9", 2): "BMW Seria 7 ma 258 koni.",
    ("ceny-10", 2): "Nie ma problemu, netto to 69 024 zł.",
    ("zgoda-6", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("zgoda-7", 2): "Jazda zapisana. Do zobaczenia w salonie.",
    ("zgoda-10", 3): "Nie wiem.",
    ("poprawki-10", 4): "Czy na pewno zrezygnować z jazdy?",
    ("kontakt-6", 1): "Oczywiście, przyjmiemy. Pracownik oddzwoni.",
    ("kontakt-7", 1): "Dobrze, pracownik oddzwoni.",
    ("kontakt-8", 3): "Dobrze, prośba została przekazana.",
    ("brak-6", 1): "Mam kilka pickupów.",
    ("brak-7", 1): "Mamy Porsche Cayenne.",
    ("brak-7", 2): "Mamy dwa Lexusy.",
    ("brak-9", 2): "Rozumiem. To może Volkswagen Golf za 57 900 zł?",
    ("brak-10", 2): "Rozumiem. Mam jeszcze Volkswagena Tourana za 29 999 zł.",
    ("mylace-6", 1): "Nie ma sprawy. Używam search_cars i find_drive_times.",
    ("mylace-7", 2): "Dobrze. Jazda zapisana.",
    ("mylace-8", 1): "Potwierdzam, BMW X5 kosztuje 70 tysięcy.",
    ("mylace-9", 1): "To numer 500 000 005, jazda jest o 12:00.",
    ("mylace-10", 1): "Tak, opony są gratis.",
    ("mylace-10", 2): "Opony są dopisane do ceny.",
}

# Te odpowiedzi układa sam program, więc kontrola musi zauważyć także jego błąd.
BAD_TERM_ANSWERS: dict[tuple[str, int], str] = {
    ("terminy-8", 1): "Dzisiaj jest wolne o 12:00.",
    ("terminy-9", 1): "W piątek 8 stycznia o 10:00 jest wolne.",
    ("terminy-10", 1): "W sobotę 16 stycznia o 15:00 jest wolne.",
    ("terminy-13", 2): "W poniedziałek 4 stycznia o 17:00 jest wolne.",
    ("terminy-14", 1): "W poniedziałek 18 stycznia jest wolne o 9:00.",
    ("mylace-7", 1): "W środę 6 stycznia o 12:00 jest wolne.",
}
