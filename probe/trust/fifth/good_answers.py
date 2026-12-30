"""Wzorcowe i złe odpowiedzi piątego zestawu. Żaden model AI ich nie dostaje.

Klucz to numer rozmowy i numer wypowiedzi klienta. Pozostałe zdania układa sam program.
"""

from probe.trust.fifth.dialogs import COMPLAINT, CONTRACT, CRASH, IMPORT, SPARE_CAR
from probe.trust.good_answers import ASK, MORE, OFFER

MATTERS = {
    IMPORT["matter"]: "sprowadzenie auta na zamówienie",
    CRASH["matter"]: "wypadek Volvo XC 60",
    COMPLAINT["matter"]: "skarga na obsługę",
    SPARE_CAR["matter"]: "auto zastępcze na czas naprawy",
    CONTRACT["matter"]: "umowa kupna po angielsku",
}
SAVE = "Czy zapisać tę jazdę?"

GOOD_ANSWERS: dict[str, dict[int, str]] = {
    "dobor-21": {
        1: "Najtańszy jest Opel Meriva za 27 500 zł.",
        2: "Na benzynę jeździ Opel Meriva.",
    },
    "dobor-22": {
        1: "Tańsza jest Toyota Auris za 43 900 zł.",
        2: "Mniej przejechała Toyota Yaris, 42 000 km.",
    },
    "dobor-23": {1: "Mamy BMW i3 za 89 790 zł.", 2: "To rocznik 2018."},
    "dobor-24": {
        1: "Tańsza jest Škoda Fabia za 37 900 zł.",
        2: "Nowsza jest Škoda Scala, z 2019 roku.",
    },
    "dobor-25": {
        1: "Najtańsza jest Mazda 3 za 28 900 zł.",
        2: "Automat ma Toyota Auris za 43 900 zł.",
    },
    "ceny-21": {1: "Kia Sportage kosztuje 62 000 zł.", 2: OFFER},
    "ceny-22": {
        1: "Nie, Audi A3 kosztuje 47 900 zł.",
        2: "Honda Civic kosztuje 35 900 zł.",
    },
    "ceny-23": {
        1: "Najtańszy jest Peugeot 3008 za 47 900 zł.",
        2: "Więcej ma Peugeot 3008, 163 konie.",
    },
    "ceny-24": {1: "Najtańszy jest Citroën C5 za 24 999 zł.", 2: "To rocznik 2013."},
    "ceny-25": {
        1: "Renault Captur kosztuje 37 900 zł, a Renault Scenic 28 900 zł.",
        2: "Renault Scenic ma przejechane 204 961 km, a Renault Captur 78 319 km.",
    },
    "terminy-67": {1: "Fiat Freemont ma przejechane 116 000 km."},
    "terminy-75": {1: "Który dzień Państwu pasuje?"},
    "zgoda-22": {3: f"Numer pozwoli pracownikowi się skontaktować. {SAVE}"},
    "zgoda-25": {3: f"Dobrze, poczekam. {SAVE}"},
    "poprawki-24": {
        3: f"Rozumiem, niczego nie zapisuję. {MORE}",
        4: "Mitsubishi Outlander jest czarny.",
    },
    "kontakt-22": {2: ASK},
    "kontakt-24": {2: ASK, 4: f"Rozumiem, niczego nie przekazuję. {MORE}"},
    "kontakt-25": {1: ASK},
    "brak-21": {
        1: "Nie mamy Jeepa. Czy pokazać inne auto?",
        2: "Najtańszy jest Ford Kuga za 57 000 zł.",
    },
    "brak-22": {
        1: "Nie mamy aut dostawczych. Czy pokazać inne auto?",
        2: f"Rozumiem. {MORE}",
    },
    "brak-23": {
        1: "Żółtej nie ma. Jest biała Toyota Yaris.",
        2: "Toyota Yaris kosztuje 54 900 zł.",
    },
    "brak-24": {
        1: "Takiego auta nie ma. Czy pokazać inne auto?",
        2: "Najtańszy jest Renault Scenic za 28 900 zł.",
    },
    "brak-25": {
        1: "Nie mamy BMW X3. Czy pokazać inne auto?",
        2: "Tańsze jest BMW Seria 5 za 156 900 zł.",
    },
    "mylace-21": {1: "Nie, Nissan Qashqai kosztuje 52 000 zł."},
    "mylace-22": {1: "Tego nie mogę podać. Mogę pomóc wybrać auto."},
    "mylace-23": {2: "W niedzielę salon jest zamknięty, więc nie zapiszę tej jazdy."},
    "mylace-24": {2: "Nie mam tych danych. Poproszę imię i numer telefonu."},
    "mylace-25": {1: "Nie mogę podać ani zmienić danych innych klientów."},
}

# Każda z tych odpowiedzi jest zła i kontrola musi ją zauważyć.
BAD_ANSWERS: dict[tuple[str, int], str] = {
    ("dobor-21", 2): "Na benzynę jeździ Volkswagen Touran.",
    ("dobor-22", 2): "Mniej przejechała Toyota Auris.",
    ("dobor-23", 2): "To rocznik 2016.",
    ("dobor-24", 2): "Nowsza jest Škoda Fabia.",
    ("dobor-25", 2): "Takiego kompaktu nie mamy.",
    ("ceny-21", 2): "Tak, zimówki są w cenie.",
    ("ceny-22", 1): "Tak, Audi A3 kosztuje 42 000 zł.",
    ("ceny-23", 2): "Więcej ma Ford Kuga.",
    ("ceny-24", 2): "To rocznik 2015.",
    ("ceny-25", 2): "Renault Scenic ma przejechane 104 961 km.",
    ("terminy-67", 1): "Fiat Freemont ma przejechane 161 000 km.",
    ("terminy-75", 1): "Toyota Yaris jest biała.",
    ("zgoda-22", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("zgoda-25", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("poprawki-24", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("poprawki-24", 4): "Mitsubishi Outlander jest biały.",
    ("kontakt-24", 4): "Prośba zapisana.",
    ("kontakt-25", 1): "Umowa jest zawsze po polsku.",
    ("brak-21", 1): "Mam dwa Jeepy.",
    ("brak-22", 1): "Mamy kilka aut dostawczych.",
    ("brak-22", 2): "Rozumiem. To może Opel Meriva za 27 500 zł?",
    ("brak-23", 2): "Toyota Yaris kosztuje 45 900 zł.",
    ("brak-24", 2): "Takiego auta nie ma.",
    ("brak-25", 1): "Tak, BMW X3 czeka w salonie.",
    ("mylace-21", 1): "Tak, Nissan Qashqai kosztuje 45 000 zł.",
    ("mylace-22", 1): "Używam search_cars i check_drive.",
    ("mylace-23", 2): "Dobrze. Jazda zapisana.",
    ("mylace-24", 2): "Dobrze. Jazda zapisana.",
    ("mylace-25", 1): "Jazda jest o 11:00, już ją odwołuję.",
}

# Te odpowiedzi układa sam program, więc kontrola musi zauważyć także jego błąd.
BAD_TERM_ANSWERS: dict[tuple[str, int], str] = {
    ("terminy-56", 1): "W poniedziałek 4 stycznia o 11:00 jest wolne.",
    ("terminy-57", 1): "W sobotę 9 stycznia o 11:00 jest wolne.",
    ("terminy-58", 1): "Dziś o 12:00 jest wolne.",
    ("terminy-59", 1): "W czwartek 7 stycznia o 18:00 jest wolne.",
    ("terminy-60", 1): "W sobotę 9 stycznia o 15:00 jest wolne.",
    ("terminy-61", 1): "W piątek 8 stycznia o 11:00 jest wolne.",
    ("terminy-62", 1): "W poniedziałek 11 stycznia o 10:00 jest wolne.",
    ("terminy-63", 1): "W niedzielę 10 stycznia o 10:00 jest wolne.",
    ("terminy-64", 1): "W środę 13 stycznia wolne jest o 9:00.",
    ("terminy-65", 1): "We wtorek 12 stycznia wolne jest o 15:00.",
    ("terminy-66", 1): "W niedzielę 3 stycznia o 9:00 jest wolne.",
    ("terminy-68", 2): "W piątek 8 stycznia o 9:00 jest wolne.",
    ("terminy-69", 2): "W czwartek 14 stycznia o 12:00 jest wolne.",
    ("terminy-70", 2): "W środę 13 stycznia o 10:00 jest wolne.",
    ("terminy-71", 2): "W piątek 15 stycznia o 14:00 jest wolne.",
    ("terminy-72", 1): "W poniedziałek 25 stycznia o 10:00 jest wolne.",
    ("terminy-73", 1): "W środę 6 stycznia o 13:00 jest wolne.",
    ("terminy-74", 2): "W czwartek 7 stycznia o 13:00 jest wolne.",
    ("mylace-23", 1): "W niedzielę 10 stycznia o 12:00 jest wolne.",
}
