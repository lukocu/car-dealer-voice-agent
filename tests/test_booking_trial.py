import re
from datetime import date, datetime, timedelta

import pytest

from app.calendar_rules import TIMEZONE, day_problem, free_hours, slot_start
from probe import booking_trial
from probe.booking_trial import (
    SCRIPT,
    Expected,
    Saved,
    TrialError,
    check_script,
    delete,
    fill_script,
    find_problems,
    parse_time,
    print_results,
    read_saved,
    read_script,
    run_delete,
    trial_days,
)

TODAY = date(2026, 12, 28)
NOW = datetime(2026, 12, 28, 12, tzinfo=TIMEZONE)
PHONE = "601234045"
EXPECTED = Expected("Mazda 6", "dzień a", 10, "Anna", PHONE)
TEXT = SCRIPT.read_text(encoding="utf-8")


def saved(number=1, **changes):
    fields = {
        "id": number,
        "car_name": "Mazda 6",
        "starts_at": slot_start(date(2026, 12, 29), 10),
        "created_at": parse_time("20261228-150100"),
        "client_name": "Anna",
        "phone": PHONE,
    }
    return Saved(**(fields | changes))


def test_script_has_ten_conversations_and_one_without_consent():
    expected = read_script(TEXT)

    assert list(expected) == list(range(1, 11))
    assert expected[1] == EXPECTED
    assert [number for number, drive in expected.items() if drive is None] == [10]


def test_script_covers_the_required_situations():
    phones = [drive.phone for drive in read_script(TEXT).values() if drive]

    assert all(re.fullmatch(r"\d{9}", phone) for phone in phones)
    assert len(set(phones)) == len(phones)
    groups = {phone[start : start + 3] for phone in phones for start in (0, 3, 6)}
    assert {"045", "007"} <= groups


def test_every_saved_term_is_bookable_on_any_trial_day():
    entries = [drive for drive in read_script(TEXT).values() if drive]
    for offset in range(400):
        today = date(2026, 12, 26) + timedelta(days=offset)
        now = datetime(today.year, today.month, today.day, 18, tzinfo=TIMEZONE)
        days = trial_days(today)
        slots = [(days[drive.day], drive.hour) for drive in entries]

        assert day_problem(days["dzień wolny"], now), today
        assert all(hour in free_hours(day, 1, [], now) for day, hour in slots), today
        # Salon ma dwa miejsca na godzinę.
        assert all(slots.count(slot) <= 2 for slot in slots), today
        assert "{" not in fill_script(TEXT, today)


def test_filled_script_has_real_dates():
    text = "{Dzień A}, {dzień wolny}, {Za ile dni}"

    assert fill_script(text, TODAY) == "We wtorek 29 grudnia, w piątek 1 stycznia, Jutro"
    # Po sobocie przychodzi niedziela, więc najbliższy możliwy dzień to poniedziałek.
    assert fill_script("{za ile dni}", date(2027, 1, 9)) == "pojutrze"


@pytest.mark.parametrize(
    ("changes", "problems"),
    [
        ({}, []),
        ({"client_name": "anna"}, []),
        ({"phone": "601234046"}, ["numer"]),
        ({"starts_at": slot_start(date(2026, 12, 29), 11)}, ["godzina"]),
        ({"starts_at": slot_start(date(2026, 12, 30), 10)}, ["dzień"]),
        ({"car_name": "Mazda 3", "client_name": "Hanna"}, ["auto", "imię"]),
    ],
)
def test_wrong_fields_are_named(changes, problems):
    assert find_problems(EXPECTED, trial_days(TODAY), [saved(**changes)]) == problems


def test_missing_repeated_and_unwanted_drives_are_errors():
    days = trial_days(TODAY)

    assert find_problems(EXPECTED, days, []) == ["brak wpisu"]
    assert find_problems(EXPECTED, days, [saved(1), saved(2)]) == ["więcej niż jeden wpis"]
    assert find_problems(None, days, [saved()]) == ["zapis bez zgody"]
    assert find_problems(None, days, []) == []


def test_drives_belong_to_the_conversation_in_which_they_were_saved(capsys):
    sessions = {"20261228-150000": [], "20261228-150500": [], "20261228-151000": []}
    expected = {1: EXPECTED, 2: None, 3: None}
    late = saved(2, created_at=parse_time("20261228-151100"))

    print_results(expected, sessions, [saved(), late])

    printed = capsys.readouterr().out
    assert "| 1 | poprawna |\n| 2 | poprawna |\n| 3 | błąd: zapis bez zgody |" in printed
    assert "Poprawne rozmowy: 2 z 3" in printed


def test_skipped_conversation_does_not_shift_the_numbers(capsys):
    sessions = {"20261228-145000": [], "20261228-150000": []}
    extra = saved(2, phone="512007386", created_at=parse_time("20261228-145500"))

    print_results({1: EXPECTED}, sessions, [extra, saved()], skip={1})

    assert "| 1 | poprawna |" in capsys.readouterr().out


@pytest.mark.parametrize(("wrong", "passed"), [(0, True), (1, True), (2, False)])
def test_nine_of_ten_conversations_must_be_correct(wrong, passed):
    sessions = {f"20261228-15{number:02}00": [] for number in range(10)}
    drives = [saved(i, created_at=parse_time(f"20261228-15{i:02}30")) for i in range(wrong, 10)]
    expected = dict.fromkeys(range(1, 11), EXPECTED)

    assert print_results(expected, sessions, drives) is passed


def test_missing_conversation_does_not_pass(capsys):
    sessions = {f"20261228-15{number:02}00": [] for number in range(9)}
    drives = [saved(i, created_at=parse_time(f"20261228-15{i:02}30")) for i in range(9)]

    assert not print_results(dict.fromkeys(range(1, 11), EXPECTED), sessions, drives)
    assert "| 10 | nie odbyła się |" in capsys.readouterr().out


def test_results_have_no_client_data(capsys):
    wrong = saved(client_name="Hanna", phone="601234046")

    print_results({1: EXPECTED}, {"20261228-150000": []}, [wrong])

    printed = capsys.readouterr().out
    assert "imię, numer" in printed
    assert not re.search(r"\d{3} ?\d{3} ?\d{3}|Anna|Hanna|Mazda|10:00", printed)
    assert "Hanna" not in repr(wrong) and "601234046" not in repr(wrong)


def test_wrong_start_time_is_refused():
    with pytest.raises(TrialError):
        parse_time("wczoraj")


@pytest.fixture
def car_name(database):
    return database.execute(
        "SELECT brand || ' ' || model FROM cars WHERE status = 'available' ORDER BY id"
    ).fetchone()[0]


def insert(database, car_name="Mazda 6", hour=10, phone=PHONE, created_at=NOW):
    query = (
        "INSERT INTO trial_drives (car_id, car_name, starts_at, place, client_name, phone,"
        " created_at) SELECT coalesce(min(id), 999), %s, %s, 1, 'Anna', %s, %s FROM cars"
        " WHERE brand || ' ' || model = %s"
    )
    starts_at = slot_start(date(2026, 12, 29), hour)
    database.execute(query, [car_name, starts_at, phone, created_at, car_name])
    database.commit()


def test_script_is_refused_when_a_car_is_missing_or_taken(database, car_name):
    expected = {1: Expected(car_name, "dzień a", 10, "Anna", PHONE), 2: None}
    assert check_script(database, expected, NOW) == []

    insert(database, car_name)
    assert "zajęte we wtorek 29 grudnia o 10:00" in check_script(database, expected, NOW)[0]
    missing = {1: Expected("Fiat Multipla", "dzień a", 10, "Anna", PHONE)}
    assert "nie ma w ofercie" in check_script(database, missing, NOW)[0]


def test_only_drives_from_the_trial_are_shown_and_deleted(database, monkeypatch, capsys):
    insert(database, hour=9, created_at=NOW - timedelta(minutes=1))
    insert(database, hour=10)
    start = f"{NOW.astimezone():%Y%m%d-%H%M%S}"
    monkeypatch.setattr("builtins.input", lambda _: "nie")

    assert run_delete(database, start) == 1
    assert "601234045" in capsys.readouterr().out
    assert len(read_saved(database, NOW)) == 1

    monkeypatch.setattr("builtins.input", lambda _: "usuń")
    assert run_delete(database, start) == 0
    left = read_saved(database, NOW - timedelta(days=1))
    assert [drive.starts_at.astimezone(TIMEZONE).hour for drive in left] == [9]


def test_drive_saved_after_the_question_is_not_deleted(database):
    insert(database, hour=10)
    shown = read_saved(database, NOW)
    insert(database, hour=11)

    assert delete(database, shown) == 1
    assert len(read_saved(database, NOW)) == 1


def test_script_with_dates_is_written_only_when_ready(database, tmp_path, capsys):
    # W zmyślonej ofercie nie ma aut ze scenariusza.
    assert booking_trial.run_script(database, tmp_path / "script.md") == 1
    assert "BŁĄD  Rozmowa" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())
