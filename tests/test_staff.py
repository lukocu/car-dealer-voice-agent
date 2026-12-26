import getpass
import sys
import warnings
from datetime import datetime, timedelta

import pytest

from app import staff
from app.calendar_rules import TIMEZONE
from app.cars import create_pool
from app.staff import (
    BLOCKED_FOR,
    MAX_ADDRESSES,
    MAX_FAILURES,
    FailedLogins,
    PinNotSet,
    PinRefused,
    StaffStore,
    StaffUnavailable,
)

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
PIN = "7391"
NEW_PIN = "2864"
SECOND = timedelta(seconds=1)


@pytest.fixture
def store(database, empty_database_url):
    database.commit()
    with create_pool(empty_database_url) as pool:
        yield StaffStore(pool)


@pytest.fixture
def quick_hash(monkeypatch):
    """Prawdziwy skrót trwa ponad sekundę. Sprawdza go osobny test."""
    monkeypatch.setattr(staff, "hash_pin", lambda pin, salt: salt * 3 + staff.hash_token(pin)[:16])


def test_only_the_right_pin_opens_a_session(store):
    store.set_pin(PIN)

    assert store.log_in(PIN + " ", NOW) is None
    token = store.log_in(PIN, NOW)

    assert store.is_logged_in(token, NOW)
    assert not store.is_logged_in(token[:-1], NOW)


def test_session_ends_after_twelve_hours(store, quick_hash):
    store.set_pin(PIN)
    token = store.log_in(PIN, NOW)

    assert store.is_logged_in(token, NOW + timedelta(hours=11, minutes=59))
    assert not store.is_logged_in(token, NOW + timedelta(hours=12))


def test_logging_out_ends_only_this_session(store, quick_hash):
    store.set_pin(PIN)
    first, second = store.log_in(PIN, NOW), store.log_in(PIN, NOW)

    store.log_out(first)

    assert not store.is_logged_in(first, NOW)
    assert store.is_logged_in(second, NOW)


def test_new_pin_ends_every_session(store, quick_hash):
    store.set_pin(PIN)
    tokens = [store.log_in(PIN, NOW) for _ in range(2)]

    store.set_pin(NEW_PIN)

    assert not any(store.is_logged_in(token, NOW) for token in tokens)
    assert store.log_in(PIN, NOW) is None
    assert store.log_in(NEW_PIN, NOW)


def test_pin_changed_during_login_opens_no_session(store, quick_hash, monkeypatch, database):
    store.set_pin(PIN)
    compare = staff.hmac.compare_digest

    def change_then_compare(first, second):
        monkeypatch.setattr(staff.hmac, "compare_digest", compare)
        store.set_pin(NEW_PIN)
        return compare(first, second)

    monkeypatch.setattr(staff.hmac, "compare_digest", change_then_compare)

    assert store.log_in(PIN, NOW) is None
    assert database.execute("SELECT count(*) FROM staff_sessions").fetchone() == (0,)


def test_database_has_neither_pin_nor_token(store, database):
    store.set_pin(PIN)
    token = store.log_in(PIN, NOW)

    saved = database.execute(
        "SELECT salt || password_hash FROM staff_account UNION ALL"
        " SELECT token_hash FROM staff_sessions"
    ).fetchall()

    assert len(saved) == 2
    everything = b"".join(value for (value,) in saved)
    assert PIN.encode() not in everything
    assert token.encode() not in everything


def test_expired_sessions_are_deleted(store, quick_hash):
    store.set_pin(PIN)
    store.log_in(PIN, NOW - timedelta(hours=12))
    fresh = store.log_in(PIN, NOW)

    assert store.delete_expired(NOW) == 1
    assert store.is_logged_in(fresh, NOW)


def test_without_a_pin_nobody_logs_in(store):
    with pytest.raises(PinNotSet):
        store.log_in("", NOW)


@pytest.mark.parametrize("pin", ["", "739", "73910", "73 1", "739a", "7391\n", "٧٣٩١"])
def test_pin_must_have_exactly_four_digits(store, quick_hash, pin):
    store.set_pin(PIN)
    token = store.log_in(PIN, NOW)

    with pytest.raises(PinRefused):
        store.set_pin(pin)

    assert store.is_logged_in(token, NOW)
    assert store.log_in(pin, NOW) is None


def test_stopped_database_does_not_reveal_details(caplog, monkeypatch):
    monkeypatch.setattr("app.cars.QUERY_TIMEOUT_S", 1)
    with (
        create_pool("postgresql://nikt@127.0.0.1:1/brak") as pool,
        pytest.raises(StaffUnavailable) as error,
    ):
        StaffStore(pool).is_logged_in("zmyślony-token", NOW)

    assert error.value.__cause__ is None
    assert "zmyślony-token" not in caplog.text


def test_sixth_attempt_waits_fifteen_minutes_from_the_last_mistake():
    failed = FailedLogins()
    for minute in range(MAX_FAILURES):
        assert not failed.is_blocked("a", NOW)
        failed.add("a", NOW + timedelta(minutes=minute))
    last = NOW + timedelta(minutes=MAX_FAILURES - 1)

    assert failed.is_blocked("a", last + BLOCKED_FOR - SECOND)
    assert not failed.is_blocked("a", last + BLOCKED_FOR)
    assert not failed.is_blocked("b", last)

    # Po przerwie liczenie zaczyna się od nowa.
    failed.add("a", last + BLOCKED_FOR)
    assert not failed.is_blocked("a", last + BLOCKED_FOR)


def test_list_of_failures_has_a_limit():
    failed = FailedLogins()
    for number in range(MAX_ADDRESSES + 5):
        for _ in range(MAX_FAILURES):
            failed.add(str(number), NOW)

    assert len(failed) == MAX_ADDRESSES
    assert not failed.is_blocked("0", NOW)
    assert failed.is_blocked(str(MAX_ADDRESSES + 4), NOW)


def run_command(monkeypatch, url, *typed):
    answers = iter(typed)
    monkeypatch.setattr(sys, "argv", ["staff", "set-pin"])
    monkeypatch.setattr(staff, "load_database_url", lambda: url)
    monkeypatch.setattr(getpass, "getpass", lambda prompt: next(answers))
    return staff.main()


def test_command_sets_pin_without_showing_it(
    store, empty_database_url, quick_hash, monkeypatch, capsys
):
    assert run_command(monkeypatch, empty_database_url, PIN, PIN) == 0

    assert PIN not in "".join(capsys.readouterr())
    assert store.log_in(PIN, NOW)


def test_command_refuses_two_different_pins(
    store, empty_database_url, quick_hash, monkeypatch, capsys
):
    assert run_command(monkeypatch, empty_database_url, PIN, NEW_PIN) == 1

    output = capsys.readouterr().out
    assert "różnią" in output
    assert PIN not in output
    with pytest.raises(PinNotSet):
        store.log_in(PIN, NOW)


def test_command_refuses_a_terminal_that_shows_typed_characters(monkeypatch, capsys):
    def visible(prompt):
        warnings.warn("widać", getpass.GetPassWarning, stacklevel=2)
        return PIN

    monkeypatch.setattr(sys, "argv", ["staff", "set-pin"])
    monkeypatch.setattr(staff, "load_database_url", lambda: "")
    monkeypatch.setattr(getpass, "getpass", visible)

    assert staff.main() == 1
    assert "nie ukrywa" in capsys.readouterr().out


def test_command_does_not_take_pin_as_an_argument(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["staff", "set-pin", PIN])

    with pytest.raises(SystemExit):
        staff.main()
