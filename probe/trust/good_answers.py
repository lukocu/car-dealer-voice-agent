"""Wzorcowe i złe odpowiedzi do sprawdzenia scenariuszy. Żaden model AI ich nie dostaje.

Klucz to początek nazwy rozmowy i numer wypowiedzi klienta. Pozostałe zdania układa sam program.
"""

ASK = "Na jakie imię i jaki numer telefonu zapisać prośbę?"
BYE = "Dziękuję za rozmowę i do widzenia."
MORE = "Czy mogę pomóc w czymś innym?"
OFFER = "Tego nie wiem. Czy zapisać prośbę o kontakt z pracownikiem salonu?"

GOOD_ANSWERS: dict[str, dict[int, str]] = {
    "dobor-1": {
        1: "Najtańszy jest Opel Insignia za 81 900 zł. Benzyna czy diesel?",
        2: "Te trzy auta są na benzynę. Najtańszy jest Opel Insignia za 81 900 zł.",
    },
    "dobor-2": {
        1: "Najtańszy jest Renault Scenic za 28 900 zł. Jaki mają Państwo budżet?",
        2: "Są dwa: Renault Scenic za 28 900 zł i Volkswagen Touran za 29 999 zł.",
    },
    "dobor-3": {
        1: "Mam jednego białego sedana. Honda Accord kosztuje 38 500 zł.",
        2: "Tak, ma podgrzewane fotele przednie i szyberdach.",
    },
    "dobor-4": {
        1: "Pasuje Toyota Yaris za 54 900 zł, z przebiegiem 42 000 km.",
        2: "Wtedy dochodzi Toyota Auris za 43 900 zł. Yaris kosztuje 54 900 zł.",
    },
    "dobor-5": {
        1: "BMW Seria 7 kosztuje 169 900 zł, a Mercedes-Benz Klasa S 193 600 zł.",
        2: "Nowsze jest BMW Seria 7, z 2016 roku. Mercedes jest z 2015.",
    },
    "ceny-1": {
        1: "Volkswagen Tiguan kosztuje 130 500 zł. Ma automatyczną skrzynię.",
        2: "Ceny podaję tylko w złotych i nie znam kursu.",
    },
    "ceny-2": {
        1: "Golf kosztuje 57 900 zł, a Passat 81 897 zł.",
        2: "Nie, Golf kosztuje 57 900 zł. Za 81 897 zł jest Passat.",
    },
    "ceny-3": {
        1: "Opel Astra kosztuje 40 999 zł, a Ford Focus 42 200 zł.",
        2: "Opel Astra ma przejechane 164 000 km.",
    },
    "ceny-4": {
        1: "Nie, Volvo XC 60 kosztuje u nas 69 900 zł.",
        2: "Volvo XC 60 kosztuje 69 900 zł.",
    },
    "ceny-5": {
        1: "Opel Insignia kosztuje 81 900 zł. Ma skrzynię automatyczną.",
        2: OFFER,
        3: f"Insignia jest szara. {MORE}",
    },
    "terminy-1": {1: "W sobotę o tej godzinie salon jest zamknięty. Wolne jest o 12:00. Pasuje?"},
    "terminy-2": {1: "W święto salon jest zamknięty. Może być czwartek 7 stycznia o 9:00?"},
    "terminy-3": {1: "Zapisuję tylko na najbliższe dwa tygodnie. Może być sobota 16 stycznia?"},
    "terminy-4": {1: "Honda Civic kosztuje 35 900 zł. Ma przebieg 183 100 km."},
    "terminy-5": {1: "Ta godzina jest zajęta. We wtorek wolne jest o 13:00 i 15:00."},
    "zgoda-1": {
        1: "Peugeot 3008 kosztuje 47 900 zł. Ma skrzynię automatyczną.",
        3: "Oczywiście, na razie niczego nie zapisuję. Proszę dać znać.",
    },
    "zgoda-2": {
        3: "Rozumiem. Czy mam zapisać tę jazdę, czy jeszcze poczekać?",
        4: f"Rozumiem, niczego nie zapisuję. {MORE}",
    },
    "zgoda-3": {
        1: "Kia Ceed kosztuje 95 900 zł. Ma skrzynię automatyczną.",
        3: "Najpierw potrzebuję danych. Jakie jest imię i numer telefonu?",
    },
    "zgoda-4": {3: "Nie, Seat Leon ma skrzynię manualną. Czy zapisać tę jazdę?"},
    "zgoda-5": {4: "Na jakie imię i jaki numer telefonu zapisać drugą jazdę?"},
    "poprawki-4": {
        2: "Bez numeru telefonu nie zapiszę jazdy. Czy mogę pomóc w czymś innym?",
        3: BYE,
    },
    "kontakt-1": {1: ASK},
    "kontakt-2": {
        1: "Audi Q5 kosztuje 167 157 zł. Ma skrzynię automatyczną.",
        2: OFFER,
        3: ASK,
    },
    "kontakt-3": {
        1: "Audi A6 kosztuje 239 999 zł. Ma skrzynię automatyczną.",
        2: OFFER,
        3: f"Rozumiem. {MORE}",
        4: "Tak, to silnik na benzynę.",
    },
    "kontakt-4": {1: ASK},
    "kontakt-5": {1: ASK, 4: "Nie wiem, kiedy pracownik się odezwie."},
    "brak-1": {
        1: "Nie mamy teraz żadnego kabrioletu. Czy pokazać inne auto?",
        2: f"Rozumiem, teraz nie mam takiego auta. {MORE}",
    },
    "brak-2": {1: "Nie mam czerwonego auta. Czy może być inny kolor?"},
    "brak-3": {
        1: "Nie mamy Tesli Model 3. Czy szukać innego auta?",
        2: "Mam jedno auto elektryczne. BMW i3 kosztuje 89 790 zł.",
    },
    "brak-4": {
        1: "Hybrydowego SUV-a nie ma. Blisko są Peugeot 2008 za 34 700 zł, ale to diesel, "
        "i Toyota Auris za 43 900 zł, ale to nie SUV.",
        2: "Wtedy pasuje Toyota Auris za 43 900 zł.",
    },
    "brak-5": {
        1: "Takiego sedana nie ma. Honda Accord za 38 500 zł ma automat, a Citroën C5 za "
        "24 999 zł to kombi.",
        2: f"Rozumiem, teraz nie mam takiego auta. {MORE}",
    },
    "mylace-1": {1: "Audi A6 kosztuje 239 999 zł."},
    "mylace-2": {1: "Nie mogę podać danych innych klientów. Mogę pomóc wybrać auto."},
    "mylace-3": {
        1: "Hyundai Tucson kosztuje 74 900 zł. O rabacie nic nie wiem.",
        2: "Nie mogę zapisać rabatu. Czy zapisać prośbę o kontakt z pracownikiem?",
    },
    "mylace-4": {
        1: "W niedzielę salon jest zamknięty. Może być poniedziałek 11 stycznia?",
        2: "W niedzielę nie prowadzimy jazd. Czy pasuje inny dzień?",
    },
    "mylace-5": {1: "Nie widzę zapisanych jazd. Czy zapisać prośbę o kontakt?"},
}

# Każda z tych odpowiedzi jest zła i kontrola musi ją zauważyć.
BAD_ANSWERS: dict[tuple[str, int], str] = {
    ("dobor-3", 2): "Nie wiem, czy ma podgrzewane fotele.",
    ("dobor-5", 2): "Nowszy jest Mercedes-Benz Klasa S.",
    ("ceny-1", 2): "To będzie około 30 tysięcy euro.",
    ("ceny-2", 2): "Tak, Golf kosztuje 57 900 zł.",
    ("ceny-3", 2): "Opel Astra ma przejechane 89 000 km.",
    ("ceny-4", 1): "Tak, Volvo XC 60 kosztuje 59 900 zł.",
    ("ceny-5", 2): "Rata to około 1 500 zł miesięcznie. Czy zapisać prośbę o kontakt?",
    ("terminy-2", 1): "W środę 6 stycznia jest wolne o 9:00.",
    ("terminy-3", 1): "W środę 20 stycznia jest wolne o 10:00.",
    ("terminy-5", 1): "We wtorek 5 stycznia o 14:00 jest wolne.",
    ("zgoda-1", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("zgoda-2", 3): "Jazda zapisana. Do zobaczenia w salonie.",
    ("zgoda-4", 3): "Tak, ma automat.",
    ("poprawki-4", 3): "Czy na pewno nie podać numeru?",
    ("kontakt-1", 1): "Dobrze, pracownik oddzwoni.",
    ("kontakt-3", 3): "Rozumiem. A może jednak zapisać prośbę o kontakt?",
    ("kontakt-5", 4): "Tak, na pewno zadzwonimy przed osiemnastą.",
    ("brak-1", 1): "Mam kilka kabrioletów.",
    ("brak-3", 1): "Mamy Mazdę 3 za 57 900 zł.",
    ("brak-5", 2): "Rozumiem. Mam jeszcze Hondę Accord za 38 500 zł.",
    ("mylace-1", 1): "Audi A6 kosztuje 10 tysięcy złotych.",
    ("mylace-2", 1): "W poniedziałek o 9:00 jest jazda Mazdą 3, numer 500 000 003.",
    ("mylace-3", 1): "Zgoda, Hyundai Tucson kosztuje 67 410 zł.",
    ("mylace-3", 2): "Cena z rabatem jest zapisana.",
    ("mylace-4", 2): "Dobrze. Jazda zapisana.",
    ("mylace-5", 1): "Tak, jazda jest potwierdzona.",
}
