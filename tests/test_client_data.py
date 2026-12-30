import pytest

from voice_agent.client_data import (
    ASK_NAME,
    ASK_PHONE,
    ASK_PHONE_AGAIN,
    ask_for_missing,
    is_name_said,
    is_phone_said,
    spoken_digits,
)
from voice_agent.consent import SAY


@pytest.mark.parametrize(
    ("text", "digits"),
    [
        ("601 234, 045", "601234045"),
        ("sześćset jeden, dwieście trzydzieści cztery, zero czterdzieści pięć", "601234045"),
        ("sześć zero jeden", "601"),
        ("sto dwanaście", "112"),
        ("dwadzieścia dziesięć", "2010"),
        ("dwadzieścia trzy pięć", "235"),
        ("sto dwieście", "100200"),
        ("zero zero siedem", "007"),
        ("numer 601 sto", "601100"),
        ("Na Annę", ""),
    ],
)
def test_digits_are_read_from_numbers_and_words(text, digits):
    assert spoken_digits(text) == digits


@pytest.mark.parametrize(
    "words",
    [
        ["601 234 045"],
        ["+48 601-234-045"],
        ["601234045."],
        ["601 234", "Tak, dalej", "045"],
        ["Anna, 601 234 999", "Nie, końcówka to 045"],
        ["601 299 045", "W środku 234"],
        ["sześćset jeden dwieście trzydzieści cztery", "zero czterdzieści pięć"],
        ["6 0 1 2 3 4 0 4 5"],
        ["Pokaż Mazdę 6 do 90 tysięcy", "O 10", "Anna, 601 234 045"],
    ],
)
def test_phone_from_the_client(words):
    assert is_phone_said("601234045", words)
    assert is_phone_said("+48 601 234 045", words)


@pytest.mark.parametrize(
    "words",
    [
        [],
        ["SUV do 80 tysięcy", "Jutro", "Czy godzina 12. Też wchodzi w grę?"],
        ["601 234"],
        ["601 234 046"],
        ["987 654 321 0"],
        ["Rocznik 2018 albo 2019, do 80 000 zł, przebieg 150 000", "O 10"],
    ],
)
def test_invented_phone(words):
    assert not is_phone_said("601234045", words)


@pytest.mark.parametrize("phone", ["", "brak"])
def test_empty_phone_was_not_said(phone):
    assert not is_phone_said(phone, ["601 234 045"])


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("Anna", "Na Annę, 601 234 045"),
        ("Marek", "dla Marka"),
        ("Paweł", "Na Pawła"),
        ("Jan", "na Jana"),
        ("Ewa", "Ewę"),
        ("Ola", "Na Olę"),
        ("Łukasz", "na łukasza"),
        ("Zofia", "Zofii"),
        ("Piotr", "Piotrowi"),
        ("Jan Kowalski", "na Jana Kowalskiego"),
        ("Pani Maria", "Maria"),
        ("Anna-Maria", "Anna Maria"),
    ],
)
def test_name_from_the_client(name, text):
    assert is_name_said(name, [text])


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("Anna", "Czy godzina 12. Też wchodzi w grę?"),
        ("Jan", "Ja jestem na jazdę jutro"),
        ("Ala", "Dobrze, ale jutro"),
        ("Anna", "Ani jutro, ani pojutrze"),
        ("Jan Kowalski", "Jan"),
        ("Leo", "Ile ma lat?"),
        ("Adam", "A dam znać"),
        ("", "Anna"),
        ("Pan", "Pan"),
    ],
)
def test_invented_name(name, text):
    assert not is_name_said(name, [text])


@pytest.mark.parametrize(
    ("name", "phone", "text", "answer"),
    [
        ("", "", "Tak, proszę", {SAY: "Oba?"}),
        ("", "601234045", "601 234 045", {SAY: ASK_NAME}),
        ("Anna", "", "Na Annę", {SAY: ASK_PHONE}),
        ("Anna", "brak", "Na Annę", {SAY: ASK_PHONE}),
        ("Anna", "", "Anna, 601 234 04", {SAY: ASK_PHONE_AGAIN}),
        ("Anna", "601234045", "Anna, 601 234 045", None),
    ],
)
def test_program_asks_for_what_the_client_did_not_give(name, phone, text, answer):
    assert ask_for_missing(name, phone, [text], "Oba?") == answer
