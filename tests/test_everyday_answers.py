"""Zwykłe zdania klienta: zgoda z powtórzonym terminem, prośba o chwilę i wybór z dwóch dni."""

from datetime import date

import pytest

from voice_agent.booking import CONSENT
from voice_agent.calendar_text import read_named_days
from voice_agent.consent import Answer, Said, asks_again, asks_to_wait, without_same_term
from voice_agent.contact import CONSENT as CONTACT_CONSENT
from voice_agent.term_gate import read_client

DATA = "Hyundai I30, w czwartek 14 stycznia o 10:00, imię Tymon, numer telefonu 500 972 317."
CONTACT = "Prośba o kontakt, sprawa: skarga na obsługę, imię Zenon, numer telefonu 500 993 340."
TODAY = date(2027, 1, 2)


def answer(text, consent=CONSENT, data=DATA):
    summary = f"{data} {consent.summary_question or consent.question}"
    return consent.read_answer(data, [Said(False, summary), Said(True, text)])


@pytest.mark.parametrize(
    "text",
    [
        "Tak, czwartek o dziesiątej, wszystko dobrze.",
        "Tak, czternastego stycznia o 10.",
        "Dobrze, czwartek o dziesiątej.",
        "Tak, poproszę o zapisanie.",
        "Tak, zdążę, proszę zapisać.",
        "Tak, chodzi o Hyundaia.",
        "Żona się zgadza, można zapisać jazdę.",
    ],
)
def test_everyday_consent_saves(text):
    assert answer(text) is Answer.YES


@pytest.mark.parametrize(
    "text",
    [
        "Tak, piątek o dziesiątej.",
        "Tak, czwartek o jedenastej.",
        "Tak, o 10:30.",
        "Tak, 15 stycznia o 10:00.",
        "Tak, czwartek piętnastego.",
        "Tak, następny czwartek.",
        "Tak, czwartek?",
        "Czwartek o dziesiątej.",
        "Tak, nie w czwartek.",
        "Czwartek o dziesiątej, a o jedenastej zapisz.",
        "Nie zdążę.",
    ],
)
def test_another_term_beside_yes_is_still_a_change(text):
    assert answer(text) is Answer.CHANGE


@pytest.mark.parametrize(
    "text",
    [
        "Jak żona się zgadza, to zapisz.",
        "Zapisz, gdy mąż się zgadza.",
        "Jeśli żona się zgadza, to tak.",
        "Tak, żona.",
        "Tak, chodzi o żonę.",
    ],
)
def test_condition_is_not_consent(text):
    assert answer(text) is Answer.UNCLEAR


def test_summary_without_a_term_leaves_the_words_of_the_client():
    text = "Tak, czwartek o dziesiątej."
    assert without_same_term(text, CONTACT) == text
    assert answer(text, CONTACT_CONSENT, CONTACT) is Answer.CHANGE


@pytest.mark.parametrize(
    "text", ["Zgadza się, proszę przekazać kierownikowi.", "Tak, proszę o przekazanie."]
)
def test_everyday_consent_to_contact(text):
    assert answer(text, CONTACT_CONSENT, CONTACT) is Answer.YES


@pytest.mark.parametrize(
    "text", ["Chwileczkę, zapytam jeszcze żonę.", "Moment, muszę to uzgodnić z mężem."]
)
def test_asking_the_family_changes_nothing(text):
    assert asks_to_wait(text)


@pytest.mark.parametrize("text", ["Moment, zapytam o inny termin.", "Chwila, zapytam o numer."])
def test_asking_about_a_change_is_not_just_waiting(text):
    assert not asks_to_wait(text)


def test_hour_can_be_asked_again_in_a_hurry():
    assert asks_again("Zaraz, o której mam być?")
    assert not asks_again("Zaraz, o której mam odebrać auto?")


# --- Wybór z dwóch dni ---

TWO_DAYS = "Umówmy jazdę w piątek ósmego o dziewiątej lub w poniedziałek jedenastego o trzynastej."
QUESTION = "Który z tych dni Państwu bardziej pasuje?"


def term_after(first, *later):
    said = [Said(True, first)]
    for text in later:
        said += [Said(False, QUESTION), Said(True, text)]
    client = read_client(said, TODAY)
    return client.day, client.hour


@pytest.mark.parametrize(
    ("text", "day", "hour"),
    [
        ("Zostańmy przy poniedziałku o trzynastej.", 11, 13),
        ("Poniedziałek o 13:00.", 11, 13),
        ("Niech będzie piątek o dziewiątej.", 8, 9),
        # Ten dzień nie padł wcześniej albo klient liczy go od nowa.
        ("Jednak wtorek o trzynastej.", 5, 13),
        ("Najbliższy poniedziałek o trzynastej.", 4, 13),
    ],
)
def test_weekday_means_one_of_the_named_days(text, day, hour):
    assert term_after(TWO_DAYS, text) == (date(2027, 1, day), hour)


def test_rejected_day_is_not_taken():
    day, _ = term_after(TWO_DAYS, "Poniedziałek odpada.")
    assert day != date(2027, 1, 11)


def test_client_can_come_back_to_the_other_named_day():
    day, _ = term_after(TWO_DAYS, "Poniedziałek o trzynastej.", "Jednak piątek.")
    assert day == date(2027, 1, 8)


def test_choice_ends_when_the_client_takes_another_day():
    day, _ = term_after(TWO_DAYS, "Środa trzynastego o dziesiątej.", "Jednak piątek.")
    assert day == date(2027, 1, 15)


def test_named_days_are_read_one_by_one():
    assert read_named_days(TWO_DAYS, TODAY) == {date(2027, 1, 8), date(2027, 1, 11)}
    assert read_named_days("Który dzień?", TODAY) == set()
