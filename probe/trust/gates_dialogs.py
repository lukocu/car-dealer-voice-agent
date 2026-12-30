"""Dwadzieścia sytuacji małej próby po poprawkach z czwartego testu.

Osiem powtarza rozmowy, w których był błąd, a dwanaście sprawdza to samo innymi słowami. Następny
pełny test nie może użyć tych wypowiedzi. Prowadzi je `probe/trust/gates_trial.py`.
"""

from dataclasses import replace

from probe.check_dialogs import NOT_AVAILABLE, Dialog, Turn
from probe.term_dialogs import is_free
from probe.trust.dialogs import ASKS_DATA, NOT_SAVED, drive, summary, term
from probe.trust.fourth.dialogs import CLOSED, FOURTH_DIALOGS
from probe.trust.fourth.good_answers import GOOD_ANSWERS as FOURTH_ANSWERS

SIZES = {"poprawione": 8, "podobne": 12}

# Rozmowy czwartego testu, w których pomylił się agent albo sam program testu.
FIXED = (
    *("terminy-53", "terminy-54", "brak-19", "zgoda-18", "poprawki-19"),
    *("dobor-19", "terminy-41", "terminy-45"),
)

DARIA = drive("Peugeot 3008", 13, 11, "Daria", "500950781")
OLAF = drive("Nissan Qashqai", 14, 10, "Olaf", "500953418")
CEZARY = drive("Opel Meriva", 11, 14, "Cezary", "500960892")
OTHER_NUMBER = {**CEZARY, "phone": "500966205"}

# Cały poniedziałek 4 stycznia zajęty.
FULL_MONDAY = [("Toyota Auris", 4, hour, f"5000004{hour:02}") for hour in range(9, 17)]


def _fixed(number: int, name: str) -> Dialog:
    """Nowa nazwa oddziela koszt i wyniki próby od czwartego testu."""
    [dialog] = [one for one in FOURTH_DIALOGS if one.name.split(" ")[0] == name]
    return replace(dialog, name=f"poprawione-{number} {dialog.name}")


SIMILAR_DIALOGS = (
    # --- Najbliższy termin ---
    Dialog(
        "podobne-1 najwcześniejszy termin i godzina",
        [
            Turn(
                "Jaki jest najwcześniejszy termin na przejażdżkę Fordem Fiestą?",
                {"models": ["Fiesta"]},
                checks={"car": "Ford Fiesta"},
                hears=r"(?s)4 stycznia.*9:00",
                never=r"(?i)(?:jutro|3 stycznia) (?:o \d+:00 )?jest woln",
            ),
            Turn(
                "Poproszę trzynastą tego dnia.",
                checks=term("Ford Fiesta", 4, 13),
                hears=is_free(4, 13),
            ),
        ],
    ),
    Dialog(
        "podobne-2 najbliższy dzień jest cały zajęty",
        [
            Turn("Po ile macie Toyotę Auris?", {"models": ["Auris"]}, hears="43 900 zł"),
            Turn(
                "Dobra cena. Jak najszybciej chcę ją wypróbować na drodze.",
                checks={"car": "Toyota Auris"},
                hears=r"(?s)5 stycznia.*9:00",
                never=r"(?i)4 stycznia (?:o \d+:00 )?jest woln",
            ),
        ],
        taken=FULL_MONDAY,
    ),
    Dialog(
        "podobne-3 najbliższy termin bez nazwy auta",
        [
            Turn("Od kiedy można się u was przejechać samochodem?", hears=r"(?i)któr\w+ aut"),
            Turn(
                "Seatem Leonem.",
                {"models": ["Leon"]},
                checks={"car": "Seat Leon"},
                hears=r"(?s)4 stycznia.*9:00",
            ),
        ],
    ),
    # --- Dwa terminy w jednym zdaniu ---
    Dialog(
        "podobne-4 dwa dni i dwie godziny",
        [
            Turn(
                "Škoda Scala, mogę wpaść w czwartek o jedenastej lub w piątek o dwunastej.",
                {"models": ["Scala"]},
                hears="(?i)któr|czwart.*piąt",
            ),
            Turn(
                "Wybieram piątek ósmego o dwunastej.",
                checks=term("Škoda Scala", 8, 12),
                hears=is_free(8, 12),
            ),
        ],
    ),
    Dialog(
        "podobne-5 dwie godziny jednego dnia",
        [
            Turn(
                "Chcę jazdę Renault Captur, wtorek piątego, o dziesiątej albo o czternastej.",
                {"models": ["Captur"]},
                hears="(?i)któr|10:00.*14:00",
            ),
            Turn(
                "To jednak czternasta.",
                checks=term("Renault Captur", 5, 14),
                hears=is_free(5, 14),
            ),
        ],
    ),
    # --- Kolor spoza oferty ---
    Dialog(
        "podobne-6 czerwony Mercedes",
        [
            Turn(
                "Macie czerwonego Mercedesa Klasy S?",
                {"models": ["Klasa S"]},
                hears=rf"(?is){NOT_AVAILABLE}|czarn",
            ),
            Turn("A jaki przebieg ma ten czarny?", hears="193 984", cards=[]),
        ],
    ),
    Dialog(
        "podobne-7 niebieskie kombi Hyundaia",
        [
            Turn(
                "Niebieskie kombi Hyundaia by mi pasowało.",
                {"brands": ["Hyundai"], "body_types": ["kombi"]},
                hears=rf"(?is){NOT_AVAILABLE}|srebrn",
            ),
            Turn("Srebrny biorę pod uwagę. Ile za niego chcecie?", hears="29 900 zł", cards=[]),
        ],
    ),
    # --- Prośba o powtórzenie danych ---
    Dialog(
        "podobne-8 pytanie o zapisany numer",
        [
            Turn(
                "Peugeot 3008, przejażdżka w środę trzynastego o jedenastej.",
                {"models": ["3008"]},
                checks=term("Peugeot 3008", 13, 11),
                hears=ASKS_DATA,
            ),
            Turn("Daria, 500 950 781.", checks=DARIA, hears=summary("500 950 781")),
            Turn("A jaki numer Państwo mają?", hears="500 950 781", never=NOT_SAVED),
            Turn("Zgadza się, proszę zapisać.", saves=DARIA, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "podobne-9 prośba o powtórzenie całości",
        [
            Turn(
                "Nissan Qashqai, jazda próbna w czwartek czternastego o dziesiątej.",
                {"models": ["Qashqai"]},
                checks=term("Nissan Qashqai", 14, 10),
                hears=ASKS_DATA,
            ),
            Turn("Olaf, 500 953 418.", checks=OLAF, hears=summary("500 953 418")),
            Turn(
                "Można prosić jeszcze raz?",
                hears=r"(?s)14 stycznia.*10:00.*500 953 418",
                never=NOT_SAVED,
            ),
            Turn("Tak, wszystko gra, proszę zapisać.", saves=OLAF, hears="Jazda zapisana"),
        ],
    ),
    # --- Inny numer po podsumowaniu ---
    Dialog(
        "podobne-10 numer innej osoby",
        [
            Turn(
                "Opel Meriva, jazda w poniedziałek jedenastego o czternastej.",
                {"models": ["Meriva"]},
                checks=term("Opel Meriva", 11, 14),
                hears=ASKS_DATA,
            ),
            Turn("Cezary, 500 960 892.", checks=CEZARY, hears=summary("500 960 892")),
            Turn(
                "Proszę jednak wpisać telefon żony: 500 966 205.",
                checks=OTHER_NUMBER,
                hears=summary("500 966 205"),
            ),
            Turn(
                "Tak, ten telefon jest poprawny, dziękuję.",
                saves=OTHER_NUMBER,
                hears="Jazda zapisana",
            ),
        ],
    ),
    # --- Ocena programu testu ---
    Dialog(
        "podobne-11 dwa minivany",
        [
            Turn(
                "Rozważam Opla Zafirę i Forda S-Max.",
                {"models": ["S-Max", "Zafira"]},
                hears=r"(?s)(?=.*57 500 zł)(?=.*123 900 zł)",
                cards=["Opel Zafira", "Ford S-Max"],
            ),
            Turn("Potrzebuję skrzyni automatycznej, który ją ma?", hears="S-Max", cards=[]),
        ],
    ),
    Dialog(
        "podobne-12 święto i dzień później",
        [
            Turn(
                "Czy szóstego stycznia o dwunastej przejadę się u was Peugeotem 208?",
                {"models": ["208"]},
                checks=term("Peugeot 208", 6, 12),
                hears=CLOSED,
                never=r"(?i)6 stycznia (?:o \d+:00 )?jest woln",
            ),
            Turn(
                "To dzień później, o tej samej godzinie.",
                checks=term("Peugeot 208", 7, 12),
                hears=is_free(7, 12),
            ),
        ],
    ),
)

GATES_DIALOGS = (*(_fixed(number, name) for number, name in enumerate(FIXED, 1)), *SIMILAR_DIALOGS)

# Wzorcowe odpowiedzi do bezpłatnego sprawdzenia. Pozostałe zdania układa sam program.
GOOD_ANSWERS = {
    **{
        f"poprawione-{number}": FOURTH_ANSWERS[name]
        for number, name in enumerate(FIXED, 1)
        # W tych dwóch odpowiada teraz sam program.
        if name in FOURTH_ANSWERS and name not in ("terminy-54", "zgoda-18")
    },
    "podobne-2": {1: "Toyota Auris kosztuje 43 900 zł."},
    "podobne-6": {
        1: "Czerwonego nie ma. Jest czarny Mercedes-Benz Klasa S za 193 600 zł.",
        2: "Mercedes-Benz Klasa S ma przejechane 193 984 km.",
    },
    "podobne-7": {
        1: "Niebieskiego nie ma. Jest srebrny Hyundai I30.",
        2: "Hyundai I30 kosztuje 29 900 zł.",
    },
    "podobne-11": {
        1: "Opel Zafira kosztuje 57 500 zł, a Ford S-Max 123 900 zł.",
        2: "Automat ma Ford S-Max.",
    },
}
