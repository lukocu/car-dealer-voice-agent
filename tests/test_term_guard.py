import asyncio
from datetime import date, datetime

import pytest

from app.calendar_rules import TIMEZONE
from voice_agent.booking import TERM_QUESTION
from voice_agent.contact import AFTER_REFUSAL, CONSENT, OFFER, SAVED_TEXT, TIME_UNKNOWN
from voice_agent.term_guard import guard_terms, is_allowed, is_true_about_contact, known_terms

NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
MONDAY = date(2027, 1, 4)


def known(*client_says, free=None, agreed=(), asked_hours=()):
    return known_terms(NOW, client_says, free or {}, agreed, asked_hours)


@pytest.mark.parametrize(
    "text",
    [
        "Kia Sportage z 2017 roku kosztuje 62 000 zł.",
        "Ma przebieg 128 000 kilometrów i 150 koni mechanicznych.",
        "Ford Kuga 1.6 ma o 10 koni więcej, a Mazda jest o 5 000 zł tańsza.",
        "Mam 9 aut do 60 000 zł.",
        "Numer 601 234 045, tak?",
        "W czym mogę dziś pomóc?",
        "Czy pasuje poniedziałek 4 stycznia?",
        "Może być w poniedziałek?",
        "Jazdy są od poniedziałku do piątku od 9:00 do 17:00, a w sobotę od 9 do 13.",
        "W sobotę jazdy są od 9:00 do 12:00.",
        "W niedzielę salon jest zamknięty.",
        "6 stycznia to święto, salon jest zamknięty.",
        "Jutro salon jest zamknięty.",
    ],
)
def test_ordinary_sentences_and_calendar_days_pass(text):
    assert is_allowed(text, known())


@pytest.mark.parametrize(
    "text",
    [
        "W poniedziałek o 10:00 jest wolne.",
        "Mam wolne o 10.",
        "Może być o dziesiątej?",
        "Proponuję godzinę 11:00.",
        "Wolne godziny to na przykład dziewiąta i jedenasta.",
        "Wolne godziny to 9, 11 i 12.",
        "Wolna jest jeszcze dwunasta.",
        "Zapraszam jutro.",
        "Zapraszam 6 stycznia.",
        "Zapraszam we wtorek 4 stycznia.",
        "Zapraszam 31 lutego.",
        "Mam termin szóstego stycznia.",
        "Najbliższy termin to 25 stycznia.",
        "Mam termin 2027-01-25.",
        "W niedzielę mam wolne.",
        "Jazdy są od 8:00 do 20:00.",
        "W sobotę jazdy są od 9:00 do 17:00.",
    ],
)
def test_invented_terms_are_stopped(text):
    assert not is_allowed(text, known())


def test_only_free_hours_of_that_day_pass():
    terms = known(free={MONDAY: [9, 10], date(2027, 1, 5): [14]})

    assert is_allowed("W poniedziałek 4 stycznia wolne jest o 9:00 i 10:00.", terms)
    assert is_allowed("Mam o 9, 10 albo o 14.", terms)
    assert is_allowed("Wolne godziny to na przykład dziewiąta i dziesiąta.", terms)
    assert not is_allowed("Wolne godziny to dziewiąta i jedenasta.", terms)
    assert not is_allowed("Wolne jest o 9:00 i 11:00.", terms)
    assert not is_allowed("Wolne jest o 9 i 11.", terms)
    assert not is_allowed("W poniedziałek 4 stycznia wolne jest o 14:00.", terms)
    assert not is_allowed("W poniedziałek o 14:00 jest wolne.", terms)
    assert is_allowed(
        "Jazda jest zapisana na 10:00.", known_terms(NOW, (), {}, {(MONDAY, 10)}, (), True)
    )


@pytest.mark.parametrize(
    "says", ["O dziesiątej", "o 10", "10:00", "Na dziesiątą, w środę 6 stycznia"]
)
def test_client_term_may_be_repeated_but_not_promised(says):
    terms = known(says, "20 stycznia, jeśli można")

    assert is_allowed("Czy chodzi o 10:00?", terms)
    assert is_allowed("Niestety o 10:00 nie ma wolnego terminu.", terms)
    assert is_allowed("Na 20 stycznia nie można się jeszcze umówić.", terms)
    assert not is_allowed("O 10:00 jest wolne.", terms)
    assert not is_allowed("20 stycznia jest wolne.", terms)


def test_afternoon_hour_and_refused_hour_are_known():
    assert is_allowed("Czy chodzi o 15:00?", known("O trzeciej po południu, czyli o 3"))
    assert is_allowed("O 12:00 termin jest zajęty.", known(asked_hours={12}))


def test_wrong_sentence_becomes_one_question():
    blocked = []

    async def sentences():
        for text in ("Dobrze. ", "Wolne jest o 10:00. ", "I o 11:00. ", "Kia ma hak."):
            yield text

    async def collect():
        reply = guard_terms(sentences(), known(), lambda: blocked.append(1))
        return [text async for text in reply]

    assert asyncio.run(collect()) == ["Dobrze. ", TERM_QUESTION + " ", "Kia ma hak."]
    assert len(blocked) == 2


BEFORE = known()
AFTER = known_terms(NOW, (), {}, (), (), contact_saved=True)
AFTER_DRIVE = known_terms(NOW, (), {}, (), (), True)


@pytest.mark.parametrize(
    "text",
    [
        OFFER,
        CONSENT.question,
        AFTER_REFUSAL,
        TIME_UNKNOWN,
        "Na jakie imię i jaki numer telefonu przekazać prośbę?",
        "Mogę przekazać pracownikowi salonu prośbę o kontakt.",
        "Prośba nie została jeszcze przekazana.",
        "Nie wiem, kiedy pracownik oddzwoni.",
        "Nie mogę obiecać, że ktoś zadzwoni jutro.",
        "Prośba będzie zapisana dopiero, gdy potwierdzą Państwo dane.",
        "W tej sprawie może się z Państwem skontaktować pracownik salonu.",
        "Czy pracownik ma oddzwonić na ten numer?",
        "Kia ma ważny przegląd i jest zarejestrowana w Polsce.",
    ],
)
def test_offers_and_denials_pass_before_the_request_is_saved(text):
    assert is_true_about_contact(text, BEFORE)
    assert is_allowed(text, BEFORE)


@pytest.mark.parametrize(
    "text",
    [
        "Prośba zapisana.",
        "Prośba o kontakt została przekazana.",
        "Przekazałem sprawę pracownikowi.",
        "Dobrze, przekażę to do salonu.",
        "Pracownik salonu oddzwoni.",
        "Ktoś z salonu skontaktuje się z Państwem.",
        "Nie mogę zmienić ceny, ale pracownik do Państwa zadzwoni.",
        "Zgłoszenie zostało przyjęte.",
        "Wysłano wiadomość do pracownika.",
    ],
)
def test_nothing_is_passed_on_before_the_request_is_saved(text):
    # Zapisana jazda nie znaczy, że zapisana jest prośba.
    for terms in (BEFORE, AFTER_DRIVE):
        assert not (is_true_about_contact(text, terms) and is_allowed(text, terms))


@pytest.mark.parametrize(
    "text", [SAVED_TEXT, "Prośba jest już zapisana.", "Pracownik ma już Państwa numer."]
)
def test_saved_request_may_be_mentioned(text):
    assert is_true_about_contact(text, AFTER)
    assert is_allowed(text, AFTER)


def test_saved_request_is_not_a_saved_drive():
    assert not is_allowed("Jazda jest zapisana.", AFTER)


@pytest.mark.parametrize(
    "text",
    [
        "Pracownik oddzwoni jutro.",
        "Ktoś wkrótce się odezwie.",
        "Pracownik zadzwoni w ciągu godziny.",
        "Pracownik powinien się odezwać w poniedziałek.",
        "Pracownik może zadzwonić dziś po południu.",
        "Skontaktujemy się z Państwem jak najszybciej.",
    ],
)
def test_time_of_the_call_is_never_promised(text):
    assert not is_true_about_contact(text, BEFORE)
    assert not is_true_about_contact(text, AFTER)


def test_false_term_and_false_promise_give_one_question():
    async def sentences():
        for text in ("Pracownik oddzwoni jutro. ", "Wolne jest o 10:00. ", "Kia ma hak."):
            yield text

    async def collect():
        return [text async for text in guard_terms(sentences(), known(), lambda: None)]

    assert asyncio.run(collect()) == [OFFER + " ", "Kia ma hak."]
