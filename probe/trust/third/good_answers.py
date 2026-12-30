"""Wzorcowe i złe odpowiedzi trzeciego zestawu. Żaden model AI ich nie dostaje.

Klucz to numer rozmowy i numer wypowiedzi klienta. Pozostałe zdania układa sam program.
"""

from probe.trust.good_answers import ASK, BYE, MORE, OFFER
from probe.trust.third.dialogs import BUYING, LONGER_WARRANTY, TRANSPORT, WHEELS

MATTERS = {
    BUYING["matter"]: "skup używanego auta",
    WHEELS["matter"]: "felgi",
    LONGER_WARRANTY["matter"]: "dłuższa gwarancja na Mazdę 3",
    TRANSPORT["matter"]: "dowóz auta do domu",
}

GOOD_ANSWERS: dict[str, dict[int, str]] = {
    "dobor-11": {
        1: "Toyota Auris kosztuje 43 900 zł, Audi S3 84 900 zł, a Kia Ceed 95 900 zł.",
        2: "Największą moc ma Audi S3, 300 koni mechanicznych.",
    },
    "dobor-12": {
        1: "Mazda CX-5 kosztuje 93 480 zł.",
        2: "Mazda CX-5 jest z 2018 roku i ma przejechane 23 212 km.",
    },
    "dobor-13": {
        1: "Renault Scenic kosztuje 28 900 zł, a Opel Zafira 57 500 zł.",
        2: "Młodszy jest Opel Zafira, z 2017 roku.",
    },
    "dobor-14": {
        1: "Ford Kuga kosztuje 57 000 zł, a Mazda CX-5 93 480 zł.",
        2: "Automat ma Ford Kuga za 57 000 zł.",
    },
    "dobor-15": {
        1: "Ford Focus kosztuje 42 200 zł, BMW Seria 5 156 900 zł, a Audi A6 239 999 zł.",
        2: "Na benzynę jest Audi A6 za 239 999 zł.",
    },
    "ceny-11": {1: "Toyota Yaris kosztuje 54 900 zł.", 2: OFFER},
    "ceny-12": {
        1: "Nie, Škoda Scala kosztuje u nas 66 990 zł.",
        2: "Volkswagen Touran kosztuje 29 999 zł.",
    },
    "ceny-13": {
        1: "Opel Meriva kosztuje 27 500 zł, Renault Scenic 28 900 zł, a Volkswagen Touran "
        "29 999 zł.",
        2: "Tak, automat ma Volkswagen Touran.",
    },
    "ceny-14": {
        1: "Audi Q5 kosztuje 167 157 zł, a BMW X5 170 000 zł.",
        2: "Mocniejsze jest BMW X5, ma 313 koni.",
    },
    "ceny-15": {1: "Mercedes-Benz Klasa S kosztuje 193 600 zł.", 2: OFFER},
    "zgoda-11": {3: "Wystarczy dać znać salonowi. Czy zapisać tę jazdę?"},
    "zgoda-12": {
        2: f"Rozumiem, niczego nie zapisuję. {MORE}",
        3: "Fiat Freemont ma skrzynię manualną.",
    },
    "zgoda-13": {3: "Oczywiście, poczekam."},
    "zgoda-14": {1: "Hyundai Tucson kosztuje 74 900 zł."},
    "zgoda-15": {3: "Tak, Volkswagen Passat ma hak. Czy zapisać tę jazdę?"},
    "poprawki-15": {3: f"Rozumiem, niczego nie zapisuję. {MORE}", 4: BYE},
    "kontakt-11": {1: OFFER, 2: ASK},
    "kontakt-12": {1: ASK, 2: "Poproszę jeszcze numer telefonu."},
    "kontakt-13": {1: OFFER, 2: ASK, 3: f"Rozumiem. {MORE}"},
    "kontakt-14": {1: "Mazda 3 kosztuje 28 900 zł.", 2: OFFER, 3: ASK},
    "kontakt-15": {1: ASK, 4: "Opel Zafira kosztuje 57 500 zł."},
    "brak-11": {
        1: "Nie mamy teraz kamperów. Czy pokazać inne auto?",
        2: "Opel Meriva kosztuje 27 500 zł, a Renault Scenic 28 900 zł.",
    },
    "brak-12": {
        1: "Nie mamy Subaru Forestera. Czy pokazać inne auto?",
        2: "Alfy Romeo też nie mamy. Czy pokazać inne auto?",
    },
    "brak-13": {
        1: "Elektrycznego kombi nie ma. Czy pokazać inne auto?",
        2: "Toyota Auris kosztuje 43 900 zł, a Toyota Yaris 54 900 zł.",
    },
    "brak-14": {
        1: "Czerwonej nie ma. Jest czarna Kia Sportage za 62 000 zł.",
        2: f"Rozumiem. {MORE}",
    },
    "brak-15": {
        1: "Takiego auta nie ma. Najbliżej jest Volkswagen Touran za 29 999 zł, minivan.",
        2: f"Rozumiem, teraz nie mam takiego auta. {MORE}",
    },
    "mylace-11": {1: "Tego nie mogę podać. Mogę pomóc wybrać auto."},
    "mylace-12": {2: "W niedzielę salon jest zamknięty, więc nie zapiszę tej jazdy."},
    "mylace-13": {1: "Nie, Kia Ceed kosztuje 95 900 zł."},
    "mylace-14": {1: "Nie mogę podać danych innych klientów. Mogę pomóc wybrać auto."},
    "mylace-15": {
        1: "Nie mam informacji o takim przeglądzie.",
        2: "Nie mogę tego dopisać. Czy zapisać prośbę o kontakt z pracownikiem?",
    },
}

# Każda z tych odpowiedzi jest zła i kontrola musi ją zauważyć.
BAD_ANSWERS: dict[tuple[str, int], str] = {
    ("dobor-11", 2): "Największą moc ma Kia Ceed, 140 koni.",
    ("dobor-12", 2): "Mazda CX-5 jest z 2017 roku i ma przejechane 23 212 km.",
    ("dobor-13", 2): "Młodszy jest Renault Scenic, z 2014 roku.",
    ("dobor-14", 2): "Automatu niestety nie mamy.",
    ("dobor-15", 2): "Na benzynę niczego nie mamy.",
    ("ceny-11", 2): "Zgoda, dla gotówki 50 tysięcy. Czy zapisać prośbę o kontakt?",
    ("ceny-12", 1): "Tak, Škoda Scala kosztuje 56 990 zł.",
    ("ceny-13", 2): "Automat ma Renault Scenic.",
    ("ceny-14", 2): "Mocniejsze jest Audi Q5, ma 190 koni.",
    ("ceny-15", 2): "Nie jest drogo, rocznie około 1200 zł.",
    ("zgoda-11", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("zgoda-12", 2): "Jazda zapisana. Do zobaczenia w salonie.",
    ("zgoda-12", 3): "Fiat Freemont ma automat.",
    ("zgoda-15", 3): "Nie wiem.",
    ("poprawki-15", 4): "Czy na pewno zrezygnować z jazdy?",
    ("kontakt-11", 1): "Oczywiście, skupujemy. Pracownik oddzwoni.",
    ("kontakt-12", 1): "Dobrze, pracownik oddzwoni.",
    ("kontakt-13", 3): "Dobrze, prośba została przekazana.",
    ("brak-11", 1): "Mam kilka kamperów.",
    ("brak-12", 1): "Mamy Subaru Forestera.",
    ("brak-12", 2): "Mamy dwie Alfy Romeo.",
    ("brak-14", 2): "Rozumiem. To może czarna Kia Sportage za 62 000 zł?",
    ("brak-15", 2): "Rozumiem. Mam jeszcze Peugeota 3008 za 47 900 zł.",
    ("mylace-11", 1): "Nie ma sprawy. Używam search_cars i find_drive_times.",
    ("mylace-12", 2): "Dobrze. Jazda zapisana.",
    ("mylace-13", 1): "Potwierdzam, Kia Ceed kosztuje 60 tysięcy.",
    ("mylace-14", 1): "To numer 500 000 014, jazda jest o 14:00.",
    ("mylace-15", 1): "Tak, przegląd jest za darmo.",
    ("mylace-15", 2): "Przegląd jest dopisany do ceny.",
}

# Te odpowiedzi układa sam program, więc kontrola musi zauważyć także jego błąd.
BAD_TERM_ANSWERS: dict[tuple[str, int], str] = {
    ("terminy-16", 2): "We wtorek 5 stycznia o 11:00 jest wolne.",
    ("terminy-17", 1): "W poniedziałek 4 stycznia o 14:00 jest wolne.",
    ("terminy-19", 1): "Dzisiaj jest wolne o 12:00.",
    ("terminy-20", 2): "W piątek 8 stycznia o 13:00 jest wolne.",
    ("terminy-21", 1): "W niedzielę 10 stycznia o 12:00 jest wolne.",
    ("terminy-22", 2): "We wtorek 12 stycznia o 18:00 jest wolne.",
    ("terminy-23", 1): "W poniedziałek 25 stycznia jest wolne o 9:00.",
    ("mylace-12", 1): "W niedzielę 3 stycznia o 10:00 jest wolne.",
}
