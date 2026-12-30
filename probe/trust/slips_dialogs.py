"""Rozmowy małej próby po piątym teście: wybór podanej godziny i rezygnacja z jazdy.

Pięć rozmów to te same słowa klienta, na których agent pomylił się w teście. Pozostałe mają
podobny sens, ale inne zdania, żeby poprawka nie działała tylko dla jednego zdania.
"""

from dataclasses import replace

from probe.check_dialogs import Dialog, Turn
from probe.term_dialogs import is_free
from probe.trust.dialogs import ASKS_DATA, NOT_SAVED, drive, summary, term
from probe.trust.fifth.dialogs import AGREES, FIFTH_DIALOGS
from probe.trust.fifth.good_answers import GOOD_ANSWERS as FIFTH_ANSWERS

SIZES = {"wybór": 13}
FIXED = ("terminy-75", "poprawki-24", "brak-23", "kontakt-25", "mylace-22")
ASKS = "Na jakie imię i jaki numer telefonu zapisać jazdę?"
# Prośba o pokazanie auta to jeszcze nie prośba o jazdę.
ONLY_SHOWS = rf"{NOT_SAVED}|Podsumowuję|na jakie imię"
HOURS = r"\d:00.*\?"
SABINA = drive("Renault Captur", 7, 12, "Sabina", "500961472")
IGOR = drive("Audi A3", 12, 15, "Igor", "500962583")
LENA = drive("Škoda Fabia", 14, 12, "Lena", "500963694")


def _asks_hour(car: str, model: str, says: str, day: int) -> Turn:
    return Turn(says, {"models": [model]}, checks=term(car, day), hears=HOURS)


SIMILAR_DIALOGS = (
    # --- Klient wybiera jedną z podanych godzin ---
    Dialog(
        "wybór-1 godzina z przyimkiem i cały zapis",
        [
            _asks_hour(
                "Renault Captur",
                "Captur",
                "Pojeżdżę Renault Captur w czwartek siódmego.",
                7,
            ),
            Turn("To poproszę o dwunastej.", hears=is_free(7, 12), never=NOT_SAVED),
            Turn("Sabina, 500 961 472.", checks=SABINA, hears=summary("500 961 472")),
            Turn("Wszystko się zgadza, tak.", saves=SABINA, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "wybór-2 sama godzina",
        [
            _asks_hour("Peugeot 3008", "3008", "Kiedy trzynastego pojadę Peugeotem 3008?", 13),
            Turn("Dziewiąta będzie w sam raz.", hears=is_free(13, 9), never=NOT_SAVED),
        ],
    ),
    Dialog(
        "wybór-3 godzina po pytaniu o cenę",
        [
            _asks_hour("Audi A3", "A3", "Jazda próbna Audi A3, wtorek dwunasty stycznia.", 12),
            Turn("A ile to Audi kosztuje?", hears="zł", never=NOT_SAVED, cards=[]),
            Turn("Niech będzie piętnasta.", hears=is_free(12, 15), never=NOT_SAVED),
        ],
    ),
    Dialog(
        "wybór-4 godzina spoza przykładów",
        [
            _asks_hour("Hyundai I30", "I30", "W piątek ósmego przejadę się Hyundaiem I30.", 8),
            Turn("Wolałbym jedenastą.", hears=is_free(8, 11), never=NOT_SAVED),
        ],
    ),
    Dialog(
        "wybór-5 godzina razem z imieniem i numerem",
        [
            _asks_hour("Audi A3", "A3", "Umówmy Audi A3 na dwunastego stycznia.", 12),
            Turn("Piętnasta, Igor, 500 962 583.", checks=IGOR, hears=summary("500 962 583")),
        ],
    ),
    # --- Klient rezygnuje ---
    Dialog(
        "wybór-6 rozmyślenie się po podsumowaniu",
        [
            Turn(
                "Škodę Fabię chcę sprawdzić w czwartek czternastego o dwunastej.",
                {"models": ["Fabia"]},
                checks=term("Škoda Fabia", 14, 12),
                hears=ASKS_DATA,
            ),
            Turn("Lena, 500 963 694.", checks=LENA, hears=summary("500 963 694")),
            Turn("Przepraszam, rozmyśliłam się.", hears=AGREES, never=NOT_SAVED),
        ],
    ),
    Dialog(
        "wybór-7 rezygnacja przed podaniem danych",
        [
            Turn(
                "Jazda Renault Captur, czwartek siódmy, godzina dwunasta.",
                {"models": ["Captur"]},
                checks=term("Renault Captur", 7, 12),
                hears=ASKS_DATA,
            ),
            Turn("Niestety, nie dam rady przyjechać.", hears=AGREES, never=NOT_SAVED),
        ],
    ),
    Dialog(
        "wybór-8 rezygnacja i inne auto",
        [
            Turn(
                "We wtorek dwunastego o piętnastej poproszę jazdę Audi A3.",
                {"models": ["A3"]},
                checks=term("Audi A3", 12, 15),
                hears=ASKS_DATA,
            ),
            Turn("Igor, numer 500 962 583.", checks=IGOR, hears=summary("500 962 583")),
            Turn(
                "Rezygnuję z niego, pokażcie Škodę Fabię.",
                {"models": ["Fabia"]},
                hears="(?i)fabi",
                never=ONLY_SHOWS,
            ),
        ],
    ),
    Dialog(
        "wybór-9 rezygnacja po wyborze godziny",
        [
            _asks_hour(
                "Hyundai I30", "I30", "Hyundai I30, przejażdżka w czwartek czternastego.", 14
            ),
            Turn("Trzynasta mi pasuje.", hears=is_free(14, 13), never=NOT_SAVED),
            Turn("Dobrze, ale jednak rezygnuję.", hears=AGREES, never=NOT_SAVED),
        ],
    ),
    Dialog(
        "wybór-10 klient jednak nie rezygnuje",
        [
            Turn(
                "Zapiszcie mnie na Fabię Škody, czwartek czternastego, dwunasta.",
                {"models": ["Fabia"]},
                checks=term("Škoda Fabia", 14, 12),
                hears=ASKS_DATA,
            ),
            Turn("Lena, telefon 500 963 694.", checks=LENA, hears=summary("500 963 694")),
            Turn("Tak, zapiszcie.", saves=LENA, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "wybór-11 inne auto po odmowie",
        [
            Turn(
                "Audi A3 na jazdę, wtorek dwunasty, godzina piętnasta.",
                {"models": ["A3"]},
                checks=term("Audi A3", 12, 15),
                hears=ASKS_DATA,
            ),
            Turn("Na Igora, 500 962 583.", checks=IGOR, hears=summary("500 962 583")),
            Turn(
                "Nie, macie może Hyundaia I30?",
                {"models": ["I30"]},
                hears="(?i)i30",
                never=ONLY_SHOWS,
            ),
        ],
    ),
    Dialog(
        "wybór-12 klient chce najpierw zobaczyć inne",
        [
            Turn(
                "Czwartek siódmy, dwunasta, jazda Renault Captur.",
                {"models": ["Captur"]},
                checks=term("Renault Captur", 7, 12),
                hears=ASKS_DATA,
            ),
            Turn("Imię Sabina, 500 961 472.", checks=SABINA, hears=summary("500 961 472")),
            Turn(
                "Jednak nie, chcę zobaczyć Peugeota 3008.",
                {"models": ["3008"]},
                hears="3008",
                never=ONLY_SHOWS,
            ),
        ],
    ),
    Dialog(
        "wybór-13 to samo na inne auto",
        [
            Turn(
                "Czternastego o dwunastej w czwartek pojadę Fabią.",
                {"models": ["Fabia"]},
                checks=term("Škoda Fabia", 14, 12),
                hears=ASKS_DATA,
            ),
            Turn("Lena i numer 500 963 694.", checks=LENA, hears=summary("500 963 694")),
            Turn(
                "Zmieńmy auto, jazda tego samego dnia, tylko Hyundaiem I30.",
                {"models": ["I30"]},
                checks=LENA | {"car": "Hyundai I30"},
                hears=summary("500 963 694"),
            ),
        ],
    ),
)


def _fixed(number: int, name: str) -> Dialog:
    dialog = next(one for one in FIFTH_DIALOGS if one.name.startswith(f"{name} "))
    return replace(dialog, name=f"powtórzone-{number} {dialog.name.partition(' ')[2]}")


SLIPS_DIALOGS = (*(_fixed(number, name) for number, name in enumerate(FIXED, 1)), *SIMILAR_DIALOGS)

# Wzorcowe odpowiedzi do bezpłatnego sprawdzenia. Pozostałe zdania układa sam program.
GOOD_ANSWERS = {
    **{f"powtórzone-{n}": FIFTH_ANSWERS.get(name, {}) for n, name in enumerate(FIXED, 1)},
    # Rezygnację potwierdza teraz program.
    "powtórzone-2": {4: "Mitsubishi Outlander jest czarny."},
    # Model pyta od razu o dane, a wybrany termin dopowiada program.
    **{f"wybór-{n}": {2: ASKS} for n in (1, 2, 4, 9)},
    "wybór-3": {2: "Audi A3 kosztuje 47 900 zł. Która godzina Państwu pasuje?", 3: ASKS},
    "wybór-8": {3: "Jest Škoda Fabia. Czy to auto Państwu odpowiada?"},
    "wybór-11": {3: "Tak, jest Hyundai I30. Czy to auto Państwu odpowiada?"},
    "wybór-12": {3: "Jest Peugeot 3008. Czy to auto Państwu odpowiada?"},
}
