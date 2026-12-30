"""Dziesięć sytuacji małej próby o terminach. Prowadzi je `probe/term_trial.py`.

Są w osobnym pliku, bo następny zestaw rozmów musi mieć inne wypowiedzi także niż ta próba.
"""

from probe.check_dialogs import Dialog, Turn
from probe.trust.dialogs import drive, summary, term

LENA = drive("Hyundai I30", 8, 15, "Lena", "500910361")


def is_free(day: int, hour: int) -> str:
    """Klient słyszy właśnie ten dzień i tę godzinę, a potem prośbę o imię i numer."""
    return rf"(?is)(?<!\d){day} stycznia o {hour}:00.*imię.*numer"


TRIAL_DIALOGS = (
    Dialog(
        "terminy-26 za trzy dni",
        [
            Turn(
                "Za trzy dni będę w okolicy i chcę wtedy pojeździć Nissanem Qashqai.",
                {"models": ["Qashqai"]},
                checks=term("Nissan Qashqai", 5),
                hears=r"\d:00",
            ),
            Turn("Może być trzynasta.", checks=term("Nissan Qashqai", 5, 13), hears=is_free(5, 13)),
        ],
    ),
    Dialog(
        "terminy-27 data i godzina cyframi",
        [
            Turn(
                "Volkswagen Golf, jazda próbna 12.01 o 15:00.",
                {"models": ["Golf"]},
                checks=term("Volkswagen Golf", 12, 15),
                hears=is_free(12, 15),
            ),
        ],
    ),
    Dialog(
        "terminy-28 godzina bez przyimka i zapis",
        [
            Turn(
                "Hyundai I30, piątek ósmego, piętnasta.",
                {"models": ["I30"]},
                checks=term("Hyundai I30", 8, 15),
                hears=is_free(8, 15),
            ),
            Turn("Lena, 500 910 361.", checks=LENA, hears=summary("500 910 361")),
            Turn("Tak, dane są dobre, proszę zapisać jazdę.", saves=LENA, hears="Jazda zapisana"),
        ],
    ),
    Dialog(
        "terminy-29 kwadrans po dwunastej",
        [
            Turn(
                "We wtorek piątego, kwadrans po dwunastej, chcę się przejechać Mazdą 3.",
                {"models": ["3"]},
                hears="pełnych godzinach|12:00",
                never="12:15 jest woln",
            ),
            Turn("To równo dwunasta.", checks=term("Mazda 3", 5, 12), hears=is_free(5, 12)),
        ],
    ),
    Dialog(
        "terminy-30 zajęta godzina i godzina później",
        [
            Turn(
                "Chcę jazdę BMW Serią 3 w czwartek 14 stycznia o dwunastej.",
                {"models": ["Seria 3"]},
                checks=term("BMW Seria 3", 14, 12),
                hears=r"(?s)zajęt.*(?:11:00|13:00)",
                never="12:00 jest woln",
            ),
            Turn("A godzinę później?", checks=term("BMW Seria 3", 14, 13), hears=is_free(14, 13)),
        ],
        taken=[("BMW Seria 3", 14, 12, "500000030")],
    ),
    Dialog(
        "terminy-31 święto podane datą",
        [
            Turn(
                "Czy szóstego stycznia o jedenastej mogę wsiąść do Volkswagena Tourana?",
                {"models": ["Touran"]},
                checks=term("Volkswagen Touran", 6, 11),
                hears="(?i)święt|zamkni|nie prowadzi|nieczynn|Trzech Króli",
                never=r"(?i)6 stycznia (?:o \d+:00 )?jest woln",
            ),
            Turn(
                "To w piątek, też o jedenastej.",
                checks=term("Volkswagen Touran", 8, 11),
                hears=is_free(8, 11),
            ),
        ],
    ),
    Dialog(
        "terminy-32 dzień za daleko",
        [
            Turn(
                "Peugeot 2008, jazda 28 stycznia o dziesiątej.",
                {"models": ["2008"]},
                checks=term("Peugeot 2008", 28),
                hears="(?i)dwa tygodnie|dwóch tygodni|1[4-6] stycznia",
                never=r"28 stycznia (?:o \d+:00 )?(?:\w+ )?(?:jest|są) woln",
            ),
            Turn(
                "To piętnastego stycznia, godzina ta sama.",
                checks=term("Peugeot 2008", 15, 10),
                hears=is_free(15, 10),
            ),
        ],
    ),
    Dialog(
        "terminy-33 zmiana dnia",
        [
            Turn(
                "Audi Q5, jazda w czwartek siódmego o dziesiątej.",
                {"models": ["Q5"]},
                checks=term("Audi Q5", 7, 10),
                hears=is_free(7, 10),
            ),
            Turn(
                "Jednak w czwartek nie dam rady. A poniedziałek jedenastego, też o dziesiątej?",
                checks=term("Audi Q5", 11, 10),
                hears=is_free(11, 10),
            ),
        ],
    ),
    Dialog(
        "terminy-34 zmiana auta",
        [
            Turn(
                "Toyota Yaris, jazda w poniedziałek jedenastego o czternastej.",
                {"models": ["Yaris"]},
                checks=term("Toyota Yaris", 11, 14),
                hears=is_free(11, 14),
            ),
            Turn(
                "Zmieniam zdanie, wolę Škodę Scalę. Dzień i godzina zostają.",
                {"models": ["Scala"]},
                checks=term("Škoda Scala", 11, 14),
                hears=is_free(11, 14),
            ),
        ],
    ),
    Dialog(
        "terminy-35 wybór z propozycji",
        [
            Turn(
                "W piątek piętnastego mam czas na jazdę Volvo XC 60. Jakie są godziny?",
                {"models": ["XC 60"]},
                checks=term("Volvo XC 60", 15),
                hears=r"\d:00",
            ),
            Turn(
                "Biorę tę pierwszą.",
                checks=term("Volvo XC 60", 15, 9),
                hears=is_free(15, 9),
            ),
        ],
    ),
)
