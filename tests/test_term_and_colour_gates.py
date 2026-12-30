"""Najbliższy termin, dwa terminy naraz i kolor spoza oferty. Decyduje program, nie model."""

import asyncio
from datetime import date, datetime, timedelta

import pytest

from app.calendar_rules import TIMEZONE, slot_start
from app.cars import Car, Offer, SearchResult
from app.drives import Drive
from probe.memory_drives import MemoryDrives
from probe.trust.check_set import check_all, number_of
from probe.trust.fourth.dialogs import FOURTH_DIALOGS
from probe.trust.fourth.good_answers import GOOD_ANSWERS, MATTERS
from tests.test_agent import (
    CHECK_DRIVE,
    booking_agent,
    checked_terms,
    one_car_agent,
    talk,
    tool_call_chunk,
)
from tests.test_trust_dialogs import full_stock, needs_offer  # noqa: F401
from voice_agent.agent import WHICH_CAR
from voice_agent.booking import (
    ALL_HOURS,
    DATABASE_ERROR,
    NO_FREE_HOURS,
    TERM_QUESTION,
    Booking,
)
from voice_agent.calendar_text import Unclear, read_client_term
from voice_agent.client_data import no_such_colour, read_colours
from voice_agent.consent import SAY, Said
from voice_agent.term_gate import UNCLEAR_QUESTIONS, asks_soonest, asks_which_term

BAD = "W niedzielę 3 stycznia o 9:00 jest wolne."
TODAY = date(2027, 1, 2)
NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
SOONEST = (
    "Najbliższy wolny dzień to poniedziałek 4 stycznia. "
    "Wolne jest na przykład o 9:00, 13:00 i 16:00. Która godzina Państwu pasuje?"
)
NO_GREEN = "Zielonych aut teraz nie mamy."
SEARCH = tool_call_chunk("search_cars", brands=["Kia"])


@pytest.fixture
def cars(sample_cars) -> list[Car]:
    return [Car(**car) for car in sample_cars]


# --- Rozpoznanie najbliższego terminu ---


@pytest.mark.parametrize(
    "text",
    [
        "Kiedy najszybciej mogę się przejechać Citroënem C5?",
        "Chcę się nim przejechać jak najszybciej.",
        "Jaki jest najbliższy wolny termin na jazdę?",
        "Kiedy mogę przyjechać na jazdę próbną?",
        "Od kiedy można umówić jazdę?",
        "Na kiedy macie wolne terminy na jazdę?",
        "Poproszę pierwszy wolny termin.",
        "Umówmy jazdę na najbliższy możliwy dzień.",
        "Jak szybko mogę się nim przejechać?",
        "Najwcześniej jak się da, chcę go wypróbować.",
        "Kiedy macie najbliższą jazdę?",
        "Kiedy jest najwcześniejszy termin?",
        "Proszę mnie umówić na najszybszy termin.",
        "Chciałbym jak najszybciej wsiąść za kierownicę",
        "Kiedy dałoby się go przetestować?",
        "Kiedy mogłabym się przejechać?",
        "Kiedy najwcześniej mogę wziąć go na przejażdżkę?",
    ],
)
def test_client_asks_for_the_soonest_drive(text):
    assert asks_soonest(text, "", TODAY)


@pytest.mark.parametrize(
    "text",
    [
        "Kiedy macie otwarte?",
        "Kiedy był przegląd?",
        "Kiedy oddzwonicie?",
        "Kiedy najszybciej oddzwonicie w sprawie jazdy?",
        "Kiedy mam jazdę?",
        "Kiedy najszybciej mogę odebrać auto?",
        "Jaki jest najbliższy termin przeglądu?",
        "Mogę go wypróbować w najbliższy czwartek?",
        "Kiedy w poniedziałek mogę obejrzeć w ruchu Mitsubishi Outlandera?",
        "Poproszę najwcześniejszą, czyli dziewiątą.",
        "Nie zależy mi, żeby jazda była najszybciej.",
        "Chcę jazdę najwcześniej w piątek.",
        "Kiedy najszybciej w przyszłym tygodniu mogę się przejechać?",
        "Które auto najszybciej przyspiesza?",
        "Kiedy najszybciej mogę go kupić?",
        "Kiedy mogę przełożyć jazdę?",
        "Jaki jest termin płatności?",
        "Najbliższy termin jazdy po południu?",
        "Kiedy auto przejechało najwięcej?",
        "Pierwszy raz umawiam jazdę.",
        "Kiedy zaczęliście go sprzedawać?",
        "Szukam auta, którym najszybciej dojadę do pracy",
        "Kiedy najszybciej o dziesiątej mogę się przejechać?",
        "Jazda jutro, jak najszybciej.",
    ],
)
def test_similar_sentences_do_not_ask_for_the_soonest_drive(text):
    assert not asks_soonest(text, "", TODAY)


@pytest.mark.parametrize(
    "text", ["Jak najszybciej.", "Najbliższy możliwy dzień.", "Kiedy macie wolne?"]
)
def test_short_answer_counts_only_after_the_day_question(text):
    assert asks_soonest(text, f"Umawiamy jazdę. {TERM_QUESTION}", TODAY)
    assert not asks_soonest(text, "", TODAY)


def test_earliest_of_the_offered_hours_is_a_choice():
    offered = "W czwartek 7 stycznia jest wolne o 9:00, 13:00 i 16:00. Która godzina pasuje?"
    assert not asks_soonest("Poproszę najwcześniejszy termin.", offered, TODAY)


# --- Dwa terminy naraz ---


def which_term(text):
    unclear = read_client_term(text, TODAY)
    return isinstance(unclear, Unclear) and asks_which_term(unclear, text)


@pytest.mark.parametrize(
    "text",
    [
        "Audi Q5, pasuje mi poniedziałek o dziewiątej albo wtorek o piętnastej.",
        "Audi Q5, pasuje mi poniedziałek albo wtorek.",
        "Umówmy jazdę we wtorek albo w czwartek.",
    ],
)
def test_two_terms_to_choose_from_need_a_question(text):
    assert which_term(text)


@pytest.mark.parametrize(
    "text",
    [
        "Od poniedziałku do piątku pracuję, szukam C5.",
        "Wracam między piątkiem a niedzielą, ile kosztuje C5?",
        "C5 widziałem w poniedziałek i we wtorek w ogłoszeniu.",
        "Proszę oddzwonić w poniedziałek albo we wtorek.",
        "Ile kosztuje Audi Q5?",
    ],
)
def test_two_days_without_a_choice_do_not_need_a_question(text):
    assert not which_term(text)


# --- Kolor ---


@pytest.mark.parametrize(
    ("words", "named", "excluded", "missing"),
    [
        (["Marzy mi się zielony Volkswagen Tiguan."], [], [], "ziel"),
        (["Marzy mi się zielony Tiguan.", "Czarny też może być."], ["czarny"], [], ""),
        (["Szukam auta, byle nie szary."], [], ["szary"], ""),
        (["Nie szary, czarny."], ["czarny"], ["szary"], ""),
        (["Czarne kombi", "Jednak wolę srebrne."], ["czarny", "srebrny"], [], ""),
        (["Czarny", "a zielone macie?"], [], [], "ziel"),
        (["Biały albo czerwony"], ["biały"], [], ""),
        (["Jestem z Zielonej Góry"], [], [], ""),
        (["Auto za 40 tysięcy złotych"], [], [], ""),
        (["Jasne, pokaż Golfa"], [], [], ""),
    ],
)
def test_colour_comes_from_the_client(words, named, excluded, missing):
    wish = read_colours(words)
    assert set(wish.named) == set(named)
    assert set(wish.excluded) == set(excluded)
    if missing:
        assert no_such_colour(wish.missing).lower().startswith(missing)
    else:
        assert not wish.missing


# --- Najbliższy termin w kalendarzu ---


def taken(car_id, day, hours):
    return [Drive(9, car_id, "Inne", slot_start(day, hour), "Ola", "500000000") for hour in hours]


def find(car, now=NOW, drives=()):
    booking = Booking(MemoryDrives(drives), lambda: now)
    return booking, booking.find_soonest(car)


@pytest.mark.parametrize(
    ("now", "day"),
    [
        # W niedzielę zamknięte.
        (NOW, "poniedziałek 4 stycznia"),
        # W środę 6 stycznia jest święto.
        (datetime(2027, 1, 5, 20, tzinfo=TIMEZONE), "czwartek 7 stycznia"),
    ],
)
def test_soonest_day_skips_sunday_and_holiday(cars, now, day):
    booking, answer = find(cars[0], now)
    assert f"Najbliższy wolny dzień to {day}." in answer[SAY]
    assert booking.last_term[0] == cars[0].id


def test_soonest_day_skips_a_fully_booked_day(cars):
    _, answer = find(cars[0], drives=taken(cars[0].id, date(2027, 1, 4), range(24)))
    assert answer[SAY].startswith("Najbliższy wolny dzień to wtorek 5 stycznia.")
    # Zajęte jest tylko to auto.
    _, other = find(cars[1], drives=taken(cars[0].id, date(2027, 1, 4), range(24)))
    assert other[SAY] == SOONEST


def test_only_one_free_hour(cars):
    _, answer = find(cars[0], drives=taken(cars[0].id, date(2027, 1, 4), range(10, 24)))
    assert answer[SAY] == (
        "Najbliższy wolny dzień to poniedziałek 4 stycznia. Wolne jest tylko o 9:00. Czy pasuje?"
    )


def test_no_free_hours_at_all(cars):
    days = [TODAY + timedelta(days=ahead) for ahead in range(30)]
    drives = [one for day in days for one in taken(cars[0].id, day, range(24))]
    booking, answer = find(cars[0], drives=drives)
    assert answer == {SAY: NO_FREE_HOURS}
    assert booking.last_term is None


def test_broken_calendar_is_said_openly(cars):
    drives = MemoryDrives()
    drives.broken = True
    booking = Booking(drives, lambda: NOW)
    assert booking.find_soonest(cars[0]) == {SAY: DATABASE_ERROR}
    assert ALL_HOURS not in booking.find_soonest(cars[0])


def test_yes_after_the_soonest_term_does_not_save_the_old_one(cars):
    drives = MemoryDrives()
    booking = Booking(drives, lambda: NOW)
    summary = booking.check(
        cars[0],
        **{"day": "2027-01-04", "hour": 10, "name": "Anna", "phone": "601234045"},
        client_words=["Na Annę, 601 234 045"],
        said_before=1,
    )[SAY]
    soonest = booking.find_soonest(cars[0])[SAY]

    booking.save(
        [
            Said(True, "Na Annę, 601 234 045"),
            Said(False, summary),
            Said(True, "Kiedy najszybciej?"),
            Said(False, soonest),
            Said(True, "Tak, zapisz."),
        ]
    )

    assert drives.drives == []


# --- Rozmowy ze złą odpowiedzią modelu ---


def test_soonest_term_right_after_the_search(monkeypatch, cars):
    agent = one_car_agent(cars)
    (reply,) = talk(monkeypatch, agent, ("Kiedy najszybciej mogę się przejechać Kią?", SEARCH, BAD))
    assert SOONEST in reply
    assert BAD not in reply
    assert checked_terms(agent) == [{"car_id": 1, "day": "2027-01-04", "hour": None}]


def test_soonest_term_of_the_car_already_discussed(monkeypatch, cars):
    # Bez kroku modelu: gdyby program zapytał model, rozmowa skończyłaby się błędem.
    replies = talk(
        monkeypatch,
        one_car_agent(cars),
        ("Pokaż Kię Sportage.", SEARCH, "Kia Sportage kosztuje 45 000 zł."),
        ("Kiedy najszybciej mogę się nią przejechać?",),
    )
    assert replies[1] == SOONEST


def test_soonest_after_the_day_question(monkeypatch, cars):
    replies = talk(
        monkeypatch,
        one_car_agent(cars),
        ("Pokaż Kię Sportage.", SEARCH, f"Oto Kia Sportage. {TERM_QUESTION}"),
        ("Jak najszybciej.",),
    )
    assert replies[1] == SOONEST


def test_program_asks_for_the_car_and_then_gives_the_term(monkeypatch, cars):
    agent = one_car_agent(cars, SearchResult(cars[:3], None, 3))
    replies = talk(
        monkeypatch,
        agent,
        ("Pokaż SUV-y.", tool_call_chunk("search_cars", body_types=["SUV"]), "Mamy trzy auta."),
        ("Kiedy najszybciej mogę się przejechać?",),
        ("Tą Kią Sportage.",),
    )
    assert replies[1:] == [WHICH_CAR, SOONEST]


def test_question_after_which_car_goes_to_the_model(monkeypatch, cars):
    agent = one_car_agent(cars, SearchResult(cars[:3], None, 3))
    replies = talk(
        monkeypatch,
        agent,
        ("Pokaż SUV-y.", tool_call_chunk("search_cars", body_types=["SUV"]), "Mamy trzy auta."),
        ("Kiedy najszybciej mogę się przejechać?",),
        ("A ile kosztuje Kia Sportage?", "Kia Sportage kosztuje 45 000 zł."),
    )
    assert replies[2] == "Kia Sportage kosztuje 45 000 zł."


def test_other_car_is_left_to_the_search(monkeypatch, cars):
    # Termin auta z ekranu byłby odpowiedzią o innym aucie.
    replies = talk(
        monkeypatch,
        one_car_agent(cars),
        ("Pokaż Kię Sportage.", SEARCH, "Kia Sportage kosztuje 45 000 zł."),
        ("Kiedy najszybciej mogę się przejechać Lancią?", "Lancii teraz nie mamy."),
    )
    assert replies[1] == "Lancii teraz nie mamy."


def test_wrong_day_from_the_model_does_not_count(monkeypatch, cars):
    agent, _ = booking_agent(cars)
    wrong = tool_call_chunk("find_drive_times", car_id=1, day="2027-01-08", hour=12)
    # Pytanie o auto i termin naraz: program zostawia je modelowi, bo wymaga szukania.
    replies = talk(
        monkeypatch,
        agent,
        ("Szukam Kii, kiedy najszybciej mogę się przejechać?", wrong, BAD),
    )
    assert SOONEST in replies[0]
    assert "8 stycznia" not in replies[0]


def test_newer_day_from_the_client_wins(monkeypatch, cars):
    replies = talk(
        monkeypatch,
        one_car_agent(cars),
        ("Pokaż Kię Sportage.", SEARCH, "Kia Sportage kosztuje 45 000 zł."),
        ("Kiedy najszybciej mogę się nią przejechać?",),
        (
            "To może w piątek o dwunastej?",
            tool_call_chunk("find_drive_times", car_id=1, day="2027-01-08", hour=12),
            BAD,
        ),
    )
    assert "8 stycznia" in replies[2]
    assert "poniedziałek" not in replies[2]


def test_newer_day_wins_also_when_the_first_question_waited_for_a_car(monkeypatch, cars):
    replies = talk(
        monkeypatch,
        one_car_agent(cars),
        ("Kiedy najszybciej przejadę się jakimś SUV-em?", "Jaki SUV Państwa interesuje?"),
        ("Kia Sportage, najlepiej w piątek.", SEARCH, BAD),
    )
    assert "piątek 8 stycznia" in replies[1]
    assert "poniedziałek" not in replies[1]


def test_drive_can_be_booked_from_the_soonest_term(monkeypatch, cars):
    agent, drives = booking_agent(cars)
    talk(
        monkeypatch,
        agent,
        ("Kiedy najszybciej mogę się przejechać Kią Sportage?",),
        (*CHECK_DRIVE, BAD),
        ("Tak, wszystko się zgadza.", tool_call_chunk("save_drive")),
    )
    assert [one.starts_at for one in drives.drives] == [slot_start(date(2027, 1, 4), 10)]


def test_two_terms_get_a_question_instead_of_a_choice(monkeypatch, cars):
    says = "Kia, pasuje mi poniedziałek o dziewiątej albo wtorek o piętnastej."
    (reply,) = talk(monkeypatch, one_car_agent(cars), (says, SEARCH, BAD))
    assert reply.endswith(UNCLEAR_QUESTIONS[Unclear.SEVERAL_DAYS])
    assert BAD not in reply


def test_colour_outside_the_offer_is_said_first(monkeypatch, cars):
    agent = one_car_agent(cars, SearchResult(cars[:2], None, 2), SearchResult(cars[:2], None, 2))
    grey = tool_call_chunk("search_cars", body_types=["SUV"], colours=["szary"])
    replies = talk(
        monkeypatch,
        agent,
        ("Szukam zielonego SUV-a.", grey, "Mamy za to dwa inne."),
        ("Czarny też może być.", tool_call_chunk("search_cars", colours=["czarny"]), "Proszę."),
    )
    assert f"{NO_GREEN} Mamy za to dwa inne." in replies[0]
    # Raz wystarczy.
    assert NO_GREEN not in replies[1]
    searched = [criteria.colours for criteria, _ in agent._offer.calls]
    assert searched[0] == ()
    assert searched[-1] == ("czarny",)


def test_missing_colour_is_said_only_once(monkeypatch, cars):
    grey = tool_call_chunk("search_cars", body_types=["SUV"], colours=["szary"])
    agent = one_car_agent(cars, SearchResult(cars[:2], None, 2), SearchResult(cars[:2], None, 2))
    replies = talk(
        monkeypatch,
        agent,
        ("Szukam zielonego SUV-a.", grey, "Mamy inne."),
        ("Pokaż tańsze.", tool_call_chunk("search_cars", max_price=60_000), "Proszę."),
    )
    assert NO_GREEN in replies[0]
    assert NO_GREEN not in replies[1]


@pytest.mark.parametrize("copy", [NO_GREEN, "Niestety, zielonych aut nie ma. " + NO_GREEN])
def test_colour_sentence_copied_by_the_model_is_said_once(monkeypatch, cars, copy):
    agent = one_car_agent(cars, SearchResult(cars[:2], None, 2))
    grey = tool_call_chunk("search_cars", body_types=["SUV"], colours=["szary"])
    (reply,) = talk(
        monkeypatch, agent, ("Szukam zielonego SUV-a.", grey, f"{copy} Mamy za to dwa inne.")
    )
    assert reply.count(NO_GREEN) == 1
    assert "Mamy za to dwa inne." in reply


def test_colour_sentence_stands_before_the_ready_answer(monkeypatch, cars):
    says = "Kiedy najszybciej przejadę się zieloną Kią?"
    (reply,) = talk(monkeypatch, one_car_agent(cars), (says, SEARCH, BAD))
    assert reply.count(NO_GREEN) == 1
    assert reply.index(NO_GREEN) < reply.index("Najbliższy wolny dzień")


# --- Rozmowy z czwartego testu ---

SPOILED = {
    "terminy-53": {1: BAD},
    "terminy-54": {1: "W poniedziałek 4 stycznia o 9:00 jest wolne."},
    "brak-19": {1: "Jest czarny Volkswagen Tiguan za 130 500 zł."},
}


@needs_offer
def test_dialogs_from_the_test_pass_with_a_bad_model(full_stock, empty_database_url):  # noqa: F811
    dialogs = [one for one in FOURTH_DIALOGS if number_of(one) in SPOILED]
    assert len(dialogs) == 3
    good = {name: GOOD_ANSWERS.get(name, {}) | bad for name, bad in SPOILED.items()}

    with Offer(empty_database_url) as offer:
        results = asyncio.run(check_all(full_stock, offer, dialogs, good, MATTERS))

    problems = {
        name: [one for one in found if "zbędna odpowiedź" not in one]
        for name, (_, found) in results.items()
    }
    assert {name: found for name, found in problems.items() if found} == {}
