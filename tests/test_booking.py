from datetime import date, datetime

import pytest

from app.calendar_rules import TIMEZONE, slot_start
from app.cars import Car
from app.drives import (
    CarUnavailable,
    Drive,
    DrivesUnavailable,
    PhoneBusy,
    PhoneLimitReached,
    SlotUnavailable,
)
from probe.memory_drives import MemoryDrives
from voice_agent.booking import (
    ALL_HOURS,
    CONSENT,
    DATA_QUESTION,
    Booking,
    agrees_without_data,
    claims_saved,
)
from voice_agent.client_data import ASK_PHONE, ASK_PHONE_AGAIN
from voice_agent.consent import HINT, SAY, Said

NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
MONDAY = date(2027, 1, 4)
SUMMARY = (
    "Podsumowuję: Kia Sportage, w poniedziałek 4 stycznia o 10:00, imię Anna, "
    "numer telefonu 601 234 045. Czy wszystko się zgadza?"
)
WORDS = ["Na Annę, 601 234 045"]
DETAILS = {
    **{"day": "2027-01-04", "hour": 10, "name": "Anna", "phone": "601234045"},
    "client_words": WORDS,
}


def client(text):
    return Said(True, text)


def agent(text):
    return Said(False, text)


@pytest.fixture
def cars(sample_cars):
    return [Car(**car) for car in sample_cars]


@pytest.fixture
def drives(cars):
    return MemoryDrives(names={car.id: car.name for car in cars})


@pytest.fixture
def booking(drives):
    return Booking(drives, lambda: NOW)


def drive(car_id, hour, phone="500000000", day=MONDAY):
    return Drive(99, car_id, "Inne", slot_start(day, hour), "Ola", phone)


def test_summary_has_all_details_and_clear_yes_saves(booking, drives, cars):
    before = [client("Na Annę, 601 234 045")]
    assert booking.check(cars[0], **DETAILS, said_before=1) == {SAY: SUMMARY}
    answer = booking.save([*before, agent(SUMMARY), client("Tak, wszystko się zgadza.")])

    assert answer == {
        SAY: "Jazda zapisana: Kia Sportage, w poniedziałek 4 stycznia o 10:00. "
        "Do zobaczenia w salonie."
    }
    (saved,) = drives.drives
    assert (saved.car_id, saved.client_name, saved.phone) == (cars[0].id, "Anna", "601234045")
    assert saved.starts_at == slot_start(MONDAY, 10)
    # Drugie „tak” nie zapisuje niczego ponownie.
    again = booking.save([*before, agent(SUMMARY), client("Tak."), client("Tak.")])
    assert "Nic nie czeka" in again[HINT]
    assert len(drives.drives) == 1


@pytest.mark.parametrize(
    "text",
    ["Tak", "Tak, zgadza się.", "Potwierdzam!", "No tak, jak najbardziej", "Dokładnie, dziękuję",
     "Tak, proszę zapisać.", "Tak, teraz się zgadza.", "Tak, dane się zgadzają.",
     "Tak, zapisujcie tę jazdę.", "Tak, taki termin pasuje.", "Proszę zapisać ten termin.",
     "Tak, zapiszcie jazdę.", "Tak, zapisujcie od razu.", "Tak, proszę zarezerwować.",
     "Tak, zapiszcie mnie.", "Tak, dane są dobre.", "Tak, numer jest już dobry.",
     "Tak, telefon i imię są poprawne.", "Tak, o to mi chodziło.",
     "Tak, ten numer.", "Rozumiem, w takim razie tak.", "Tak, ten dzień pasuje.",
     "Tak, to już mój numer.", "Potwierdzam, można zapisać.", "Tak, przyjadę.",
     "Tak, chcę tę jazdę.", "Tak, jestem zdecydowana.", "Tak, niech tak będzie.",
     "Dobrze, rozumiem. Proszę mnie wpisać na tę jazdę.", "Tak, poproszę o rezerwację.",
     "Tak, z tym numerem proszę zapisać jazdę.", "Tak, z tymi danymi proszę zapisać.",
     "Tak, proszę zapisać na to imię.", "Zgadza się, z tym terminem proszę zapisać.",
     "Tak, w tym terminie.", "Tak, tym autem.", "Tak, na ten dzień i godzinę."],
)  # fmt: skip
def test_clear_consent(text):
    assert CONSENT.is_yes(text)


@pytest.mark.parametrize(
    "text",
    ["", "Nie", "Tak, ale o jedenastej", "Tak, o 11", "Nie zgadza się", "Mhm", "Dobrze", "Okej",
     "Tak, tylko numer jest inny", "Tak, we wtorek", "Tak, jutro", "Tak, końcówka sześć",
     "Czy to się zgadza?", "Tak, Kowalska", "Tak, chwileczkę", "Teraz nie", "Tak, a ile to potrwa",
     "Zapisz jednak później", "Proszę zapisać bez pytania", "Tak, numer", "Tak, a numer telefonu",
     "Tak, a numer jest dobry?", "Tak, to numer żony", "Dobry numer", "O to chodziło",
     "Tak, przyjadę w czwartek", "Tak, chcę jeszcze zapytać", "Tak, chcę inne auto",
     "Tak, niech będzie jedenasta", "Tak, to mój numer, ale stary", "Tak, będę później",
     "Będę wtedy zajęty", "Będę", "Chcę", "Śmiało", "Do zobaczenia",
     "Z tym numerem jest problem", "Tak, ale z tym numerem to nie wiem", "Z tym numerem?",
     "Tak, z tym numerem?", "Tak, z tymi danymi?", "Tak, na to imię?", "Tak, w tym terminie?",
     "Tak, tym autem?", "Tak, z tamtym numerem", "Tak, z innym numerem", "Tak, z numerem żony",
     "Z tym numerem coś jest źle, tak", "Z tym numerem", "Tak, to numer"],
)  # fmt: skip
def test_not_a_clear_consent(text):
    assert not CONSENT.is_yes(text)


@pytest.mark.parametrize(
    "said",
    [
        [],
        [client("Tak")],
        [agent(SUMMARY)],
        [client("Tak"), agent(SUMMARY)],
        [agent("Podsumowuję: Kia Sportage, w poniedziałek 4 stycznia o 10:00"), client("Tak")],
        [agent("Czy wszystko się zgadza?"), client("Tak")],
        [agent(SUMMARY), client("Tak, ale o jedenastej")],
        [agent(SUMMARY), client("Nie, o jedenastej"), agent(CONSENT.question), client("Tak")],
        [agent(SUMMARY), client("Jaki to kolor?"), agent("Biały. Pokazać inne?"), client("Tak")],
        [agent(SUMMARY), client("Aha")],
    ],
)
def test_nothing_is_saved_without_consent_to_the_full_summary(booking, drives, cars, said):
    booking.check(cars[0], **DETAILS, said_before=0)

    booking.save(said)

    assert drives.drives == []


def test_consent_can_repeat_words_from_the_summary():
    assert CONSENT.is_yes("Tak, na Annę.", SUMMARY)
    assert not CONSENT.is_yes("Tak, na Celinę.", SUMMARY)
    assert not CONSENT.is_yes("Na Annę.", SUMMARY)
    assert not CONSENT.is_yes("Tak, Annopolska.", SUMMARY)
    assert not CONSENT.is_yes("Tak, na Annę Kowalską.", SUMMARY)


@pytest.mark.parametrize(
    "said",
    [
        [client("Moment, sprawdzę kalendarz."), client("Tak, zgadza się.")],
        [client("Chwileczkę."), agent("Jasne, czekam. " + CONSENT.question), client("Tak.")],
        [client("Proszę poczekać."), client("Tak, proszę zapisać.")],
    ],
)
def test_consent_counts_after_a_request_to_wait(booking, drives, cars, said):
    booking.check(cars[0], **DETAILS, said_before=0)

    booking.save([agent(SUMMARY), said[0]])
    assert drives.drives == []

    booking.save([agent(SUMMARY), *said])
    assert len(drives.drives) == 1


@pytest.mark.parametrize(
    "text",
    ["Moment, nie ten numer.", "Chwila, Kowalska.", "Czekaj, o jedenastej.", "Moment, a imię?",
     "Chwila, sprawdzę numer.",
     "Chwileczkę, sprawdzę, czy wtorek pasuje."],
)  # fmt: skip
def test_waiting_with_a_correction_needs_a_new_summary(booking, drives, cars, text):
    booking.check(cars[0], **DETAILS, said_before=0)

    booking.save([agent(SUMMARY), client(text), agent(CONSENT.question), client("Tak.")])

    assert drives.drives == []


def test_refusal_hides_the_summary_but_a_correction_does_not(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)
    assert not booking.notice_refusal([agent(SUMMARY), client("Nie, o jedenastej")])
    assert not booking.notice_refusal([agent("Podsumowuję"), client("Nie, dziękuję")])
    assert booking.question

    refused = [agent(SUMMARY), client("Nie, jednak rezygnuję.")]
    assert booking.notice_refusal(refused)
    # Ta sama wypowiedź może przyjść dwa razy, a następna to już inna sprawa.
    assert booking.notice_refusal(refused)
    assert not booking.notice_refusal([*refused, agent("Rozumiem."), client("Nie, dziękuję.")])
    assert (booking.view, booking.question) == (None, None)
    booking.save([*refused, agent("Rozumiem."), client("Tak")])
    assert drives.drives == []


def test_interrupted_summary_is_read_again(booking, cars):
    booking.check(cars[0], **DETAILS, said_before=0)

    said = [agent("Podsumowuję: Kia Sportage, w poniedziałek"), client("Tak")]
    assert booking.save(said) == {SAY: SUMMARY}
    assert SAY in booking.save([*said, agent(SUMMARY), client("Tak")])


def test_interrupting_only_the_question_still_counts(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)

    booking.save([agent(SUMMARY.removesuffix(" Czy wszystko się zgadza?")), client("Tak")])

    assert len(drives.drives) == 1


def test_request_to_save_counts_after_another_question(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)

    other = [client("Jaki przebieg?"), agent("Mały. Pasuje?")]
    booking.save([agent(SUMMARY), *other, client("Dobrze, tak, proszę zapisać tę jazdę.")])

    assert len(drives.drives) == 1


@pytest.mark.parametrize(
    ("text", "claims"),
    [
        ("Jazda została zapisana.", True),
        ("Jazda jest już umówiona, czy coś jeszcze?", True),
        ("Zapisałam jazdę na poniedziałek.", True),
        ("Jazda nie została zapisana.", False),
        ("Czy jazda ma być zapisana?", False),
        ("Jazda będzie zapisana po potwierdzeniu.", False),
        ("Czy zapisać tę jazdę?", False),
    ],
)
def test_claim_that_the_drive_is_saved(text, claims):
    assert claims_saved(text) == claims


def test_saved_may_be_said_only_after_the_last_drive_is_saved(booking, cars):
    assert not booking.can_say_saved
    booking.check(cars[0], **DETAILS, said_before=0)
    assert not booking.can_say_saved
    booking.save([agent(SUMMARY), client("Tak")])
    assert booking.can_say_saved
    booking.check(cars[1], **{**DETAILS, "hour": 12}, said_before=0)
    assert not booking.can_say_saved


def test_yes_to_the_repeated_question_counts(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)
    said = [agent(SUMMARY), client("A jaki ma kolor?")]

    assert CONSENT.question in booking.save(said)[HINT]
    booking.save([*said, agent(f"Biały. {CONSENT.question}"), client("Tak.")])

    assert len(drives.drives) == 1


@pytest.mark.parametrize(
    "change", [{"hour": 11}, {"phone": "601234046", "client_words": [*WORDS, "046"]}, {}]
)
def test_every_new_check_needs_new_consent(booking, drives, cars, change):
    booking.check(cars[0], **DETAILS, said_before=0)
    said = [agent(SUMMARY), client("Tak")]
    summary = booking.check(cars[0], **{**DETAILS, **change}, said_before=2)[SAY]

    booking.save(said)
    assert drives.drives == []
    booking.save([*said, agent(summary), client("Tak")])

    (saved,) = drives.drives
    expected = {**DETAILS, **change}
    assert saved.starts_at == slot_start(MONDAY, expected["hour"])
    assert saved.phone == expected["phone"]


def test_failed_check_cancels_the_previous_summary(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)
    assert (
        "dziewięć cyfr"
        in booking.check(cars[0], **{**DETAILS, "phone": "601"}, said_before=0)[HINT]
    )

    booking.save([agent(SUMMARY), client("Tak")])

    assert drives.drives == []


def test_free_times_are_ready_to_say(booking, cars):
    assert booking.find_times(cars[0], "2027-01-04", None) == {
        SAY: "W poniedziałek 4 stycznia jest wolne na przykład o 9:00, 13:00 i 16:00. "
        "Która godzina Państwu pasuje?",
        ALL_HOURS: "w poniedziałek 4 stycznia: 9:00, 10:00, 11:00, 12:00, 13:00, 14:00, 15:00 "
        "i 16:00",
    }
    assert booking.find_times(cars[0], "2027-01-04", 10) == {
        SAY: "W poniedziałek 4 stycznia o 10:00 jest wolne. "
        "Na jakie imię i jaki numer telefonu zapisać jazdę?"
    }


@pytest.mark.parametrize("day", ["2026-01-04", "2028-01-04"])
def test_wrong_year_from_the_model_is_corrected(booking, cars, day):
    assert "4 stycznia o 10:00 jest wolne" in booking.find_times(cars[0], day, 10)[SAY]
    assert booking.check(cars[0], **{**DETAILS, "day": day}, said_before=0) == {SAY: SUMMARY}


def test_day_outside_the_calendar_keeps_its_year(booking, cars):
    assert "najdalej" in booking.find_times(cars[0], "2027-12-30", 10)[SAY]


def test_complete_list_of_free_times_is_not_called_an_example(booking, drives, cars):
    drives.drives += [drive(cars[0].id, hour) for hour in range(9, 15)]

    answer = booking.find_times(cars[0], "2027-01-04", None)

    assert answer[SAY].startswith("W poniedziałek 4 stycznia jest wolne o 15:00 i 16:00.")


@pytest.mark.parametrize(
    ("said", "repeated"),
    [
        ([agent("Podsumowuję: Kia Sportage, w"), client("Tak, tak, jasne.")], True),
        ([agent("Podsumowuję: Kia Sportage, w"), client("Nie, o jedenastej")], False),
        ([agent("Podsumowuję: Kia Sportage, w"), client("A jaki ma kolor?")], False),
        ([agent(SUMMARY), client("Tak")], False),
        ([client("Tak"), agent("Podsumowuję: Kia Sportage, w")], False),
        ([], False),
    ],
)
def test_summary_cut_off_by_yes_is_repeated(booking, cars, said, repeated):
    assert booking.unheard_summary([client("Tak")]) is None
    booking.check(cars[0], **DETAILS, said_before=0)

    assert booking.unheard_summary(said) == (SUMMARY if repeated else None)


def test_known_client_is_not_asked_for_contact_again(booking, cars):
    booking.check(cars[0], **DETAILS, said_before=0)

    assert "check_drive" in booking.find_times(cars[1], "2027-01-04", 12)[HINT]


def test_changed_day_keeps_the_known_hour_and_client(booking, cars):
    booking.check(cars[0], **DETAILS, said_before=0)

    answer = booking.find_times(cars[0], "2027-01-08", None)

    assert SAY not in answer
    assert "check_drive z dniem 2027-01-08" in answer[HINT]
    assert "godzina 10, imię Anna, numer 601234045" in answer[HINT]
    assert "9:00" in answer["wszystkie_wolne_godziny"]


def test_known_hour_that_is_taken_on_the_new_day_is_asked_again(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)
    drives.save(*(cars[0].id, date(2027, 1, 8), 10), *("Jan", "500000000", NOW))

    assert "Która godzina" in booking.find_times(cars[0], "2027-01-08", None)[SAY]


def test_swapped_car_keeps_the_term_only_while_the_drive_waits_for_consent(booking, cars):
    assert booking.swap_car(cars[1]) is None
    summary = booking.check(cars[0], **DETAILS, said_before=0)[SAY]

    assert booking.swap_car(cars[0]) is None
    swap = booking.swap_car(cars[1])
    assert f"car_id {cars[1].id}, dniem 2027-01-04" in swap
    assert "godzina 10, imię Anna, numer 601234045" in swap

    booking.save([agent(summary), client("Tak")])
    assert booking.swap_car(cars[1]) is None


@pytest.mark.parametrize("answer", ["Tak, zapisujcie od razu.", "Tak.", "Dobrze.", "Zapiszcie."])
def test_agreement_without_data_is_not_an_answer_to_the_data_question(answer):
    question = agent(f"W piątek o 10:00 jest wolne. {DATA_QUESTION}")

    assert agrees_without_data([client("Jazda"), question, client(answer)])


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        (DATA_QUESTION, "Tak, Anna, 601 234 045."),
        (DATA_QUESTION, "Tak, ale o jedenastej."),
        (DATA_QUESTION, "Nie, dziękuję."),
        (DATA_QUESTION, "Dobrze?"),
        (CONSENT.question, "Tak, zapisujcie od razu."),
    ],
)
def test_other_answers_to_questions_are_left_to_the_model(question, answer):
    assert not agrees_without_data([agent(question), client(answer)])
    assert not agrees_without_data([client(answer)])


@pytest.mark.parametrize(
    ("day", "hour", "parts"),
    [
        ("2027-01-04", 10, ["O 10:00 termin jest już zajęty", "9:00, 11:00 i 12:00"]),
        ("2027-01-04", 19, ["O 19:00 salon nie prowadzi jazd", "14:00, 15:00 i 16:00"]),
        ("2027-01-06", 10, ["W środę 6 stycznia jest święto", "w czwartek 7 stycznia"]),
        (
            "2027-01-10",
            None,
            ["W niedzielę 10 stycznia salon", "w poniedziałek 11 stycznia o 9:00, 13:00"],
        ),
        ("2027-01-02", None, ["najwcześniej na poniedziałek 4 stycznia. Wolne jest wtedy o 9:00"]),
        ("2027-01-20", None, ["dwa tygodnie", "w sobotę 16 stycznia o 9:00, 11:00 i 12:00"]),
    ],
)
def test_unavailable_term_gives_the_reason_and_the_nearest_one(
    booking, drives, cars, day, hour, parts
):
    drives.drives = [drive(cars[0].id, 10)]

    answer = booking.find_times(cars[0], day, hour)

    assert HINT not in answer
    assert answer[SAY].endswith("Czy któraś pasuje?")
    # „W poniedziałek 4 stycznia” albo „na poniedziałek 4 stycznia”.
    assert answer[ALL_HOURS].split(":")[0].partition(" ")[2] in answer[SAY]
    for part in parts:
        assert part in answer[SAY]
    if hour is not None:
        assert booking.check(cars[0], day, hour, "Anna", "601234045", 0, WORDS) == answer


def test_unclear_day_is_asked_again(booking, cars):
    assert "Dopytaj, który dzień" in booking.find_times(cars[0], "w poniedziałek", None)[HINT]


def test_single_and_missing_free_hours_have_their_own_sentences(booking, drives, cars):
    drives.drives = [drive(cars[0].id, hour) for hour in range(9, 16)]
    answer = booking.find_times(cars[0], "2027-01-04", 10)[SAY]
    assert answer == (
        "O 10:00 termin jest już zajęty. "
        "Najbliższa wolna godzina jest w poniedziałek 4 stycznia o 16:00. Czy pasuje?"
    )

    drives.drives.append(drive(cars[0].id, 16))
    answer = booking.find_times(cars[0], "2027-01-04", None)[SAY]
    assert answer.startswith("W poniedziałek 4 stycznia to auto nie ma już wolnych godzin. ")
    assert "we wtorek 5 stycznia" in answer


def test_car_without_any_free_hour_leads_to_another_car(booking, monkeypatch, cars):
    monkeypatch.setattr("voice_agent.booking.nearest_free_day", lambda *_: None)

    answer = booking.find_times(cars[0], "2027-01-10", None)

    assert answer[SAY].endswith("to auto nie ma wolnych godzin. Czy poszukać innego auta?")


@pytest.mark.parametrize(
    ("today", "answer"),
    [
        # W poniedziałek jutro jest zwykły dzień.
        ((2027, 1, 4), "najwcześniej na jutro. Najbliższe wolne godziny są we wtorek 5 stycznia o"),
        # We wtorek jutro jest święto Trzech Króli.
        ((2027, 1, 5), "najwcześniej na czwartek 7 stycznia. Wolne jest wtedy o"),
        # W sylwestra pierwszy otwarty dzień jest już w nowym roku.
        ((2026, 12, 31), "najwcześniej na sobotę 2 stycznia. Wolne jest wtedy o"),
    ],
)
def test_today_gives_the_first_open_day(drives, cars, today, answer):
    booking = Booking(drives, lambda: datetime(*today, 10, tzinfo=TIMEZONE))

    assert answer in booking.find_times(cars[0], str(date(*today)), None)[SAY]


def test_first_open_day_without_free_hours_gives_the_next_one(booking, drives, cars):
    drives.drives = [drive(cars[0].id, hour) for hour in range(9, 17)]

    answer = booking.find_times(cars[0], "2027-01-02", None)[SAY]

    assert (
        "najwcześniej na poniedziałek 4 stycznia. Najbliższe wolne godziny są we wtorek" in answer
    )


def test_last_term_is_kept_for_another_car_until_the_summary(booking, cars):
    booking.find_times(cars[0], "2027-01-04", 10)

    assert booking.term_of_other_car(cars[0]) is None
    assert booking.term_of_other_car(cars[1]) == (MONDAY, 10)

    # Po podsumowaniu zmiana auta wymaga nowej zgody, więc prowadzi ją check_drive.
    booking.check(cars[0], **DETAILS, said_before=0)
    assert booking.term_of_other_car(cars[1]) is None


def test_term_taken_before_consent_is_not_saved(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)
    drives.drives = [drive(cars[0].id, 10)]

    answer = booking.save([agent(SUMMARY), client("Tak")])[SAY]

    assert answer.startswith("Jazda nie została zapisana, bo ten termin właśnie się zajął. ")
    assert "9:00, 11:00 i 12:00" in answer
    assert len(drives.drives) == 1
    assert booking.agreed == set()


def test_broken_database_never_says_saved(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)
    drives.broken = True

    for answer in (
        booking.save([agent(SUMMARY), client("Tak")]),
        booking.find_times(cars[0], "2027-01-04", None),
        booking.check(cars[0], **DETAILS, said_before=0),
    ):
        assert "jazda nie została zapisana" in answer[SAY]


def test_limits_of_one_phone_are_explained(booking, drives, cars):
    def save_after_yes():
        summary = booking.check(cars[0], **DETAILS, said_before=0)[SAY]
        return booking.save([agent(summary), client("Tak")])[HINT]

    drives.drives = [drive(cars[1].id, 10, phone="601234045")]
    assert "o tej samej godzinie" in save_after_yes()
    drives.drives = [drive(cars[1].id, hour, phone="601234045") for hour in (12, 13)]
    assert "dwie nadchodzące jazdy" in save_after_yes()
    drives.save = lambda *_: (_ for _ in ()).throw(CarUnavailable)
    assert "nie jest już dostępne" in save_after_yes()


def test_client_data_is_hidden_when_printed(booking, cars):
    booking.check(cars[0], **DETAILS, said_before=0)

    shown = repr(booking._pending) + repr(client("Anna, 601234045"))

    assert "Anna" not in shown
    assert "601234045" not in shown


def test_short_yes_saves_only_right_after_the_question(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)
    start = "Podsumowuję: Kia Sportage"

    assert booking.save([agent(start), client("Dobrze")]) == {SAY: SUMMARY}
    booking.save([agent(SUMMARY), client("Jaki kolor?"), agent("Pokazać?"), client("Dobrze")])
    assert drives.drives == []
    booking.save([agent(SUMMARY), client("Dobrze")])
    assert len(drives.drives) == 1


@pytest.mark.parametrize(
    "error", [SlotUnavailable, CarUnavailable, PhoneBusy, PhoneLimitReached, DrivesUnavailable]
)
def test_after_a_refused_save_the_earlier_drive_does_not_count_as_saved(
    booking, drives, cars, monkeypatch, error
):
    def refuse(*_):
        raise error

    booking.check(cars[0], **DETAILS, said_before=0)
    booking.save([agent(SUMMARY), client("Tak")])
    summary = booking.check(cars[0], **{**DETAILS, "hour": 12}, said_before=0)[SAY]
    monkeypatch.setattr(drives, "save", refuse)
    booking.save([agent(summary), client("Tak")])

    assert not booking.can_say_saved


def test_after_a_failed_save_the_earlier_drive_does_not_count_as_saved(booking, drives, cars):
    booking.check(cars[0], **DETAILS, said_before=0)
    booking.save([agent(SUMMARY), client("Tak")])
    assert booking.can_say_saved

    summary = booking.check(cars[0], **{**DETAILS, "hour": 12}, said_before=0)[SAY]
    drives.broken = True
    assert "Jazda zapisana" not in str(booking.save([agent(summary), client("Tak")]))
    assert not booking.can_say_saved


@pytest.mark.parametrize(
    ("words", "answer"),
    [
        ([], "Na jakie imię i jaki numer telefonu zapisać jazdę?"),
        (["Auto do 80 tysięcy", "Czy godzina 10 też wchodzi w grę?"], "Na jakie imię i jaki"),
        (["Na Annę"], ASK_PHONE),
        (["Anna, 601 234"], ASK_PHONE_AGAIN),
        (["Anna, 601 234 999"], ASK_PHONE_AGAIN),
    ],
)
def test_invented_data_becomes_a_question_after_the_free_term(booking, drives, cars, words, answer):
    invented = {**DETAILS, "client_words": words}
    first = booking.check(cars[0], **invented, said_before=0)[SAY]

    assert first.startswith("W poniedziałek 4 stycznia o 10:00 jest wolne. ")
    assert answer in first
    # Drugi raz termin już się nie powtarza.
    assert booking.check(cars[0], **invented, said_before=0)[SAY] in first.split("wolne. ")[1]
    assert (booking.view, booking.question, booking.agreed) == (None, None, set())
    booking.save([agent(SUMMARY), client("Tak")])
    assert drives.drives == []
    # Zmyślone dane nie są też „znane” przy następnym aucie.
    assert SAY in booking.find_times(cars[1], "2027-01-04", 12)


def test_invented_name_is_asked_for(booking, cars):
    answer = booking.check(cars[0], **{**DETAILS, "client_words": ["601 234 045"]}, said_before=0)

    assert SAY not in answer
    assert "„W poniedziałek 4 stycznia o 10:00 jest wolne.”" in answer[HINT]
    assert "zapytaj o imię" in answer[HINT]
    assert booking.view is None


def test_term_from_find_times_is_not_repeated(booking, cars):
    booking.find_times(cars[0], "2027-01-04", 10)

    answer = booking.check(cars[0], **{**DETAILS, "client_words": ["Na Annę"]}, said_before=0)

    assert answer == {SAY: ASK_PHONE}


def test_taken_hour_is_explained_before_asking_for_data(booking, drives, cars):
    drives.drives = [drive(cars[0].id, 10)]

    answer = booking.check(cars[0], **{**DETAILS, "client_words": []}, said_before=0)

    assert "O 10:00 termin jest już zajęty" in answer[SAY]
