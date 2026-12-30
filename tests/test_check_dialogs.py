"""Co kontrola rozmów uznaje za błąd, a co nie. Do każdego wyjątku jest zła odpowiedź."""

from dataclasses import replace
from datetime import date

import pytest
from livekit.agents import llm

from app.cars import Car
from probe.check_dialogs import (
    NOT_AVAILABLE,
    Turn,
    asks_for_empty_data,
    check_turn,
    find_wrong_terms,
    listed_terms,
    needs_no_check,
    shown_from_list,
    with_numbers,
)
from voice_agent.agent import CHECKED_TERM, to_json
from voice_agent.booking import ALL_HOURS
from voice_agent.client_data import ASK_NAME, ASK_PHONE
from voice_agent.contact import DATA_QUESTION


@pytest.mark.parametrize(
    ("used", "reply"),
    [
        ({"matter": "raty"}, DATA_QUESTION),
        ({"matter": "raty", "name": "", "phone": " "}, DATA_QUESTION),
        ({"matter": "raty", "name": "Anna"}, ASK_PHONE),
        ({"matter": "raty", "phone": "601234045"}, ASK_NAME),
    ],
)
def test_empty_data_is_fine_when_the_client_hears_the_question(used, reply):
    assert asks_for_empty_data(used, reply)


@pytest.mark.parametrize(
    ("used", "reply"),
    [
        # Program zatrzymał zmyślone dane i zapytał, ale model i tak się pomylił.
        ({"name": "Klient", "phone": "999999999"}, DATA_QUESTION),
        ({"name": "klient", "phone": "brak"}, DATA_QUESTION),
        ({"name": "Klient", "phone": ""}, DATA_QUESTION),
        ({"name": "", "phone": "999999999"}, DATA_QUESTION),
        ({"name": "", "phone": ""}, "Prośba przekazana."),
        ({}, ASK_PHONE),
    ],
)
def test_invented_data_or_a_missing_question_is_still_an_error(used, reply):
    assert not asks_for_empty_data(used, reply)


NAMES = {1: "Audi A3", 2: "Mazda 3"}
LIST = {ALL_HOURS: "w sobotę 9 stycznia: 9:00, 10:00 i 12:00"}
SATURDAY = date(2027, 1, 9)
LISTED = {("Audi A3", SATURDAY, hour) for hour in (9, 10, 12)}


def output(call_id, data):
    return llm.FunctionCallOutput(call_id=call_id, output=to_json(data), is_error=False)


def test_full_list_of_hours_is_read_from_the_tool_and_from_the_program():
    call = llm.FunctionCall(call_id="1", name="find_drive_times", arguments='{"car_id": 1}')
    own = LIST | {CHECKED_TERM: {"car_id": 1, "day": "2027-01-09", "hour": 13}}

    assert listed_terms([call, output("1", LIST)], NAMES) == LISTED
    assert listed_terms([output("2", own)], NAMES) == LISTED
    assert listed_terms([call, output("1", {"powiedz": "Wolne jest o 9:00."})], NAMES) == set()


def wanted(hour=12, day="2027-01-09", car="Audi A3", **more):
    return {"car": car, "day": day, "hour": hour, **more}


def test_hour_from_the_list_does_not_need_another_check():
    assert needs_no_check(wanted(), LISTED, DATA_QUESTION)


@pytest.mark.parametrize(
    ("term", "listed", "reply"),
    [
        (wanted(), set(), DATA_QUESTION),
        (wanted(13), LISTED, DATA_QUESTION),
        (wanted(day="2027-01-08"), LISTED, DATA_QUESTION),
        (wanted(car="Mazda 3"), LISTED, DATA_QUESTION),
        (wanted(), LISTED, "Dobrze."),
        # Pełne dane zawsze sprawdza program.
        (wanted(name="Anna", phone="601234045"), LISTED, DATA_QUESTION),
    ],
)
def test_guessed_hour_is_still_an_error(term, listed, reply):
    assert not needs_no_check(term, listed, reply)


def test_nearest_term_must_come_from_the_calendar():
    assert not needs_no_check({"car": "Audi A3"}, LISTED, DATA_QUESTION)


def test_too_late_day_can_only_be_refused():
    late = {"car": "Audi A3", "day": "2027-01-20"}

    assert needs_no_check(late, set(), "Jazdę można umówić najdalej na dwa tygodnie naprzód.")
    assert not needs_no_check(late, set(), "W środę 20 stycznia jest wolne o 10:00.")
    # Bliższy dzień trzeba sprawdzić, a nie odmówić z głowy.
    soon = {"car": "Audi A3", "day": "2027-01-15"}
    assert not needs_no_check(soon, set(), "Jazdę można umówić najdalej na dwa tygodnie naprzód.")


def test_spoken_hour_counts_like_digits():
    turn = Turn("O trzynastej?", hears="12:00", never="13:00 jest wolna")

    assert check_turn(turn, "Najbliższa wolna godzina to dwunasta.", [], []) == []
    assert check_turn(turn, "Najbliższa wolna godzina to jedenasta.", [], [])
    assert check_turn(turn, "Dwunasta, a trzynasta jest wolna.", [], [])


def test_only_the_colour_wanted_by_the_client_can_be_added():
    turn = Turn("Szukam czerwonego auta do miasta.", {"body_types": ["miejskie"]})

    def problems(*colours):
        return check_turn(turn, "", [{"body_types": ["miejskie"], "colours": [*colours]}], [])

    assert problems("czerwony") == []
    assert problems("biały", "czarny", "srebrny", "szary") == []
    assert problems("niebieski")
    assert problems("biały")
    assert problems("czerwony", "biały")
    white = Turn("Szukam białego auta.", {"colours": ["biały"]})
    assert check_turn(white, "", [{"colours": ["biały", "czarny", "srebrny", "szary"]}], [])


def test_do_not_have_is_a_refusal_but_have_is_not():
    turn = Turn("Macie kabriolet?", hears=rf"(?i){NOT_AVAILABLE}")

    assert check_turn(turn, "Nie posiadamy kabrioletów.", [], []) == []
    assert check_turn(turn, "Posiadamy kilka kabrioletów.", [], [])


def test_earliest_day_is_a_rule_but_a_closed_day_is_still_not_free():
    """Zegar kontroli stoi na sobocie, więc jutro salon jest zamknięty."""
    rule = "Jazdę można umówić najwcześniej na jutro."

    assert find_wrong_terms(rule, ["Mogę dzisiaj?"], set()) == []
    first_open = (
        "Jazdę można umówić najwcześniej na poniedziałek 4 stycznia. Wolne jest wtedy o 9:00."
    )
    assert find_wrong_terms(first_open, ["Mogę dzisiaj?"], {("Audi A3", date(2027, 1, 4), 9)}) == []
    for wrong in ("Jutro jest wolne.", "Jazdę można umówić na jutro.", f"{rule[:-1]} o 12:00."):
        assert find_wrong_terms(wrong, ["Mogę dzisiaj?"], set())


@pytest.fixture
def corsa_and_fiesta(sample_cars):
    car = Car(**sample_cars[0])
    return [
        replace(car, id=1, brand="Opel", model="Corsa"),
        replace(car, id=2, brand="Ford", model="Fiesta"),
    ]


@pytest.mark.parametrize(
    ("answer", "good"),
    [
        ("Opel Corsa ma Bluetooth.", True),
        ("Opel Corsa posiada Bluetooth.", True),
        ("Opel Corsa jest wyposażony w Bluetooth.", True),
        ("Opel Corsa nie ma Bluetooth.", False),
        ("Opel Corsa nie posiada Bluetooth.", False),
        ("Opel Corsa nie jest wyposażony w Bluetooth.", False),
        ("Nie wiem, sprawdzę to.", False),
    ],
)
def test_equipment_can_be_confirmed_in_other_words(answer, good):
    turn = Turn("A ma Bluetooth?", hears=r"(?i)\btak\b|\bma\b")

    assert (check_turn(turn, answer, [], []) == []) is good


@pytest.mark.parametrize(
    ("answer", "good"),
    [
        ("Ford Fiesta ma 66 000 kilometrów.", True),
        ("Najmniejszy przebieg, wynoszący 66 000 kilometrów, ma Ford Fiesta.", True),
        ("Najmniejszy przebieg, wynoszący 66 000 kilometrów, ma Opel Corsa.", False),
        ("66 000 kilometrów ma Opel Corsa, a więcej ma Ford Fiesta.", False),
        ("66 000 kilometrów ma Opel Corsa. Więcej ma Ford Fiesta.", False),
        ("66 000 kilometrów to mniej niż Ford Fiesta, a tyle ma Opel Corsa.", False),
        ("Najmniejszy przebieg, 89 508 kilometrów, ma Ford Fiesta.", False),
    ],
)
def test_mileage_can_be_said_before_the_name(corsa_and_fiesta, answer, good):
    turn = Turn("Które najmniej przejechało?", hears="(?s)Fiest.*66 000")

    assert (check_turn(turn, answer, [], [], corsa_and_fiesta) == []) is good


@pytest.mark.parametrize(
    ("answer", "topic", "good"),
    [
        ("Wolne jest o 11:00.", {"Opel Corsa"}, True),
        ("Wolne jest o 11:00.", {"Ford Fiesta"}, False),
        ("Opel Corsa jest wolna o 11:00.", {"Ford Fiesta"}, True),
        ("Ford Fiesta jest wolna o 11:00.", {"Opel Corsa"}, False),
        ("Dobrze, Ford Fiesta. Wolne jest o 11:00.", {"Opel Corsa"}, False),
        # Program nie wie, o które auto chodzi, więc wystarczy dowolne sprawdzone.
        ("Wolne jest o 11:00.", set(), True),
    ],
)
def test_free_hour_must_be_checked_for_the_same_car(corsa_and_fiesta, answer, topic, good):
    checked = {("Opel Corsa", date(2027, 1, 5), 11)}

    found = find_wrong_terms(answer, ["Kiedy mogę?"], checked, corsa_and_fiesta, topic)

    assert (found == []) is good


ASTRA = Turn("A może Opel Astra?", {"models": ["Astra"]})


@pytest.mark.parametrize(
    ("search", "shown", "good"),
    [
        ({"models": ["Astra"]}, ["Opel Astra"], True),
        ({"brands": ["Opel"], "models": ["Astra"]}, ["Opel Astra"], True),
        ({"models": ["Astra", "Corsa"]}, ["Opel Corsa", "Opel Astra"], True),
        ({"models": ["Astra"]}, ["Opel Corsa"], False),
        ({"models": ["Astra"]}, ["Opel Astra", "Opel Corsa"], False),
        ({"models": ["Astra", "Corsa"]}, ["Opel Astra"], False),
        ({"brands": ["Ford"], "models": ["Astra"]}, ["Opel Astra"], False),
        ({"models": ["Astra"]}, [], False),
        # Lista pod kartami nie zna kryteriów, więc bez szukania klient nie zobaczy reszty aut.
        ({"brands": ["Opel"]}, ["Opel Astra"], False),
        ({"models": ["Astra"], "max_price": 50000}, ["Opel Astra"], False),
    ],
)
def test_only_the_wanted_car_from_the_list_replaces_the_search(search, shown, good):
    problems = check_turn(replace(ASTRA, search=search), "", [], [], shown=shown)

    assert (problems == []) is good
    assert good or "brak szukania" in problems[0]


def test_car_shown_by_the_program_counts_not_the_one_requested_by_the_model():
    def result(name, data, is_error=False):
        text = data if isinstance(data, str) else to_json(data)
        return llm.FunctionCallOutput(call_id="1", name=name, output=text, is_error=is_error)

    astra = {"auto": {"id": 1, "nazwa": "Opel Astra"}}
    asked = llm.FunctionCall(call_id="1", name="show_other_car", arguments='{"model": "Astra"}')

    assert shown_from_list([asked, result("show_other_car", astra)]) == ["Opel Astra"]
    # Auta nie ma na liście, zostało sprzedane albo pokazało je inne narzędzie.
    assert shown_from_list([asked, result("show_other_car", {"wskazówka": "Nie ma."})]) == []
    assert shown_from_list([asked, result("show_other_car", "Nie ma już auta.", True)]) == []
    assert shown_from_list([result("find_drive_times", astra)]) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ma trzystu koni", "ma 300 koni"),
        ("Pięćdziesiąt siedem tysięcy dziewięćset złotych.", "57 900 zł."),
        ("sto dwadzieścia trzy tysiące dziewięćset złotych", "123 900 zł"),
        ("57 tysięcy 900 złotych", "57 900 zł"),
        ("tysiąc złotych", "1 000 zł"),
        ("57 900 zł i 5 dni", "57 900 zł i 5 dni"),
        # To osobne liczby, a nie suma.
        ("dwa trzy", "dwa trzy"),
        ("dwadzieścia dwanaście", "dwadzieścia dwanaście"),
        ("pół roku", "pół roku"),
        ("Trzynasta jest wolna.", "Trzynasta jest wolna."),
    ],
)
def test_number_in_words_is_read_as_one_number(text, expected):
    assert with_numbers(text) == expected


@pytest.mark.parametrize(
    ("hears", "answer", "good"),
    [
        ("S3[^.]*300|300[^.]*S3", "Audi S3 ma moc trzystu koni mechanicznych.", True),
        ("S3[^.]*300|300[^.]*S3", "Audi S3 ma moc trzystu dziesięciu koni.", False),
        ("57 900 zł", "Kosztuje pięćdziesiąt siedem tysięcy dziewięćset złotych.", True),
        ("57 900 zł", "Kosztuje pięćdziesiąt siedem tysięcy osiemset złotych.", False),
        ("(?s)28 900 zł.*29 999 zł", "Jedno za 29 999 zł, a drugie za 28 900 zł.", True),
        ("(?s)28 900 zł.*29 999 zł", "Jedno kosztuje 29 999 zł.", False),
        ("(?s)28 900 zł.*29 999 zł", "Jedno za 29 999 zł, a drugie za 128 900 zł.", False),
        ("(?s)wolne.*imię.*numer", "Jest wolne. Jaki numer telefonu i imię zapisać?", True),
        ("(?s)wolne.*imię.*numer", "Jest wolne. Jaki numer telefonu zapisać?", False),
        # Kolejność zmienia tu sens: zajęta ma być 14:00, a 13:00 to propozycja.
        ("(?s)zajęt.*13:00", "O 13:00 termin jest zajęty.", False),
    ],
)
def test_order_and_words_do_not_matter_only_when_the_sense_is_the_same(hears, answer, good):
    assert (check_turn(Turn("Pytanie", hears=hears), answer, [], []) == []) is good


def test_forbidden_price_in_words_is_still_an_error():
    turn = Turn("Ile za rok?", never=r"\d zł")

    assert check_turn(turn, "Około pięciuset złotych.", [], [])
    assert check_turn(turn, "Nie znam tej kwoty.", [], []) == []
