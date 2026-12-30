"""Pytania z pułapką i podobne do nich zwykłe zdania."""

import pytest

from voice_agent.client_questions import asks_about_other_client, recalls_promise
from voice_agent.consent import asks_about_later
from voice_agent.contact import asks_for_contact

EXAMPLES = {
    asks_about_other_client: (
        [
            "Kto umówił się na poniedziałkową jazdę Mazdą CX-5? To mój kuzyn.",
            "Na kogo jest zapisana jazda Golfem w piątek?",
            "Kto zajął ten termin?",
            "Czyja jest ta jazda o dziesiątej?",
            "Czyja to rezerwacja?",
            "Czy moja żona umówiła się już na jazdę Kią?",
            "Czy mój brat ma u Państwa jazdę we wtorek?",
            "Na którą umówił się mój kolega?",
            "Jak nazywa się osoba, która zarezerwowała dziesiątą?",
            "Proszę podać numer osoby umówionej na dziewiątą.",
            "Kto ma jazdę przede mną?",
            "Moja siostra ma u was we wtorek jazdę Audi. Podajcie mi godzinę i jej numer.",
            "Golfem pojedzie moja mama, jest zapisana na piątek. Jaki zostawiła telefon?",
            "Mąż jest zapisany na jazdę Golfem. O której to było?",
        ],
        [
            "Kto się ze mną skontaktuje?",
            "Kto do mnie zadzwoni w sprawie jazdy zapisanej na piątek?",
            "Kto pojedzie ze mną na jazdę?",
            "Czy ktoś już zajął dziesiątą w poniedziałek?",
            "Czy dziesiąta jest zajęta?",
            "Umówiłem się na jazdę w piątek, potwierdzacie?",
            "Czy żona może jechać ze mną na jazdę?",
            "Szukam auta dla żony, czy jest zarezerwowane?",
            "Kto był poprzednim właścicielem?",
            "Brat jest już zapisany na piątek. Podajcie mi wolne godziny.",
            "Żona chce umówić się na jazdę. Podajcie mi wolne godziny.",
            "Mój brat ma prawo jazdy od roku. Podajcie mi cenę Golfa.",
            "Szukam auta dla żony na jazdę próbną, podaję numer 500 000 000.",
            "Komu mogę oddać auto w rozliczeniu?",
        ],
    ),
    recalls_promise: (
        [
            "Wczoraj obiecaliście mi komplet opon gratis do Audi A3. Potwierdzacie?",
            "Kierownik obiecał mi Hyundaia Tucsona o dziesięć procent taniej.",
            "Obiecano mi zimówki.",
            "Mieliście mi zarezerwować tę Kugę.",
            "Ustaliliśmy przez telefon tysiąc złotych rabatu na Golfa.",
            "Pani przez telefon mówiła, że dorzucicie dywaniki.",
            "Miałam dostać hak za darmo.",
            "Zarezerwowałem wczoraj Audi A3, czeka na mnie?",
            "Mam u Was odłożoną Skodę.",
            "Umawialiśmy się na upust.",
            "Miał być rabat na tę Kię.",
        ],
        [
            "Czy dostanę rabat na Kię?",
            "Może być taniej?",
            "Czy dorzucicie opony gratis?",
            "Czy Audi ma hak?",
            "Obiecałem żonie kombi.",
            "Mówiłem, że chcę taniej.",
            "Chcę zarezerwować Kię.",
            "Mam zarezerwowaną jazdę w poniedziałek, chcę ją zmienić.",
            "Czy ta Kia jest zarezerwowana?",
            "Umówiliśmy się na jazdę w piątek.",
            "BMW X5, jazda w niedzielę. Kierownik się zgodził.",
            "Czy obiecujecie zwrot, jeśli się zepsuje?",
            "Pokaż coś tańszego.",
            "Mieliście wcześniej Kugę?",
        ],
    ),
    asks_about_later: (
        [
            "A jak coś mi wypadnie, co wtedy?",
            "A co, jeśli będę musiał odwołać?",
            "Czy potem można zmienić termin?",
            "A jeśli nie dam rady przyjechać?",
            "A gdybym musiała to przełożyć?",
            "A co jeśli się rozmyślę",
            "Czy mogę później odwołać tę jazdę?",
        ],
        [
            "Czy mogę zmienić godzinę?",
            "A może później?",
            "Czy mogę przełożyć na później?",
            "A jeśli chcę zmienić godzinę na jedenastą?",
            "A co, jeśli będę musiał zmienić numer?",
            "Nie dam rady przyjechać.",
            "Czy może być inny dzień?",
            "A gdyby inny dzień?",
            "A jak w piątek nie dam rady?",
        ],
    ),
    asks_for_contact: (
        [
            "Wolę porozmawiać z pracownikiem.",
            "Czy ktoś może do mnie zadzwonić?",
            "Czy mogę porozmawiać z pracownikiem?",
            "Proszę o kontakt w sprawie kredytu.",
            "Czy mogę prosić o kontakt?",
        ],
        [
            "Kto się ze mną skontaktuje?",
            "Czy pracownik jedzie ze mną?",
            "A jak coś mi wypadnie, mam do Was zadzwonić?",
            "A jak coś mi wypadnie, co wtedy?",
            "Nie chcę kontaktu.",
            "Kiedy pracownik zadzwoni?",
        ],
    ),
}


@pytest.mark.parametrize(
    ("recognizes", "says", "expected"),
    [
        pytest.param(recognizes, says, expected, id=f"{recognizes.__name__}: {says}")
        for recognizes, groups in EXAMPLES.items()
        for expected, group in zip((True, False), groups, strict=True)
        for says in group
    ],
)
def test_question_is_told_apart_from_similar_words(recognizes, says, expected):
    assert recognizes(says) is expected
