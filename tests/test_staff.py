import getpass
import sys
import unicodedata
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
    PasswordNotSet,
    PasswordRefused,
    StaffStore,
    StaffUnavailable,
)

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
PASSWORD = "zmyślone hasło testowe"
NEW_PASSWORD = "drugie zmyślone hasło"
SECOND = timedelta(seconds=1)


@pytest.fixture
def store(database, empty_database_url):
    database.commit()
    with create_pool(empty_database_url) as pool:
        yield StaffStore(pool)


@pytest.fixture
def quick_hash(monkeypatch):
    """Prawdziwy skrót trwa ponad sekundę. Sprawdza go osobny test."""
    monkeypatch.setattr(
        staff, "hash_password", lambda password, salt: salt * 3 + staff.hash_token(password)[:16]
    )


def test_only_the_right_password_opens_a_session(store):
    store.set_password(PASSWORD)

    assert store.log_in(PASSWORD + " ", NOW) is None
    token = store.log_in(PASSWORD, NOW)

    assert store.is_logged_in(token, NOW)
    assert not store.is_logged_in(token[:-1], NOW)


def test_same_password_typed_on_another_device_has_the_same_hash():
    salt = bytes(16)
    composed, split = (unicodedata.normalize(form, "zażółć") for form in ("NFC", "NFD"))

    assert composed != split
    assert staff.hash_password(composed, salt) == staff.hash_password(split, salt)


def test_session_ends_after_twelve_hours(store, quick_hash):
    store.set_password(PASSWORD)
    token = store.log_in(PASSWORD, NOW)

    assert store.is_logged_in(token, NOW + timedelta(hours=11, minutes=59))
    assert not store.is_logged_in(token, NOW + timedelta(hours=12))


def test_logging_out_ends_only_this_session(store, quick_hash):
    store.set_password(PASSWORD)
    first, second = store.log_in(PASSWORD, NOW), store.log_in(PASSWORD, NOW)

    store.log_out(first)

    assert not store.is_logged_in(first, NOW)
    assert store.is_logged_in(second, NOW)


def test_new_password_ends_every_session(store, quick_hash):
    store.set_password(PASSWORD)
    tokens = [store.log_in(PASSWORD, NOW) for _ in range(2)]

    store.set_password(NEW_PASSWORD)

    assert not any(store.is_logged_in(token, NOW) for token in tokens)
    assert store.log_in(PASSWORD, NOW) is None
    assert store.log_in(NEW_PASSWORD, NOW)


def test_password_changed_during_login_opens_no_session(store, quick_hash, monkeypatch, database):
    store.set_password(PASSWORD)
    compare = staff.hmac.compare_digest

    def change_then_compare(first, second):
        monkeypatch.setattr(staff.hmac, "compare_digest", compare)
        store.set_password(NEW_PASSWORD)
        return compare(first, second)

    monkeypatch.setattr(staff.hmac, "compare_digest", change_then_compare)

    assert store.log_in(PASSWORD, NOW) is None
    assert database.execute("SELECT count(*) FROM staff_sessions").fetchone() == (0,)


def test_database_has_neither_password_nor_token(store, database):
    store.set_password(PASSWORD)
    token = store.log_in(PASSWORD, NOW)

    saved = database.execute(
        "SELECT salt || password_hash FROM staff_account UNION ALL"
        " SELECT token_hash FROM staff_sessions"
    ).fetchall()

    assert len(saved) == 2
    everything = b"".join(value for (value,) in saved)
    assert PASSWORD.encode() not in everything
    assert token.encode() not in everything


def test_expired_sessions_are_deleted(store, quick_hash):
    store.set_password(PASSWORD)
    store.log_in(PASSWORD, NOW - timedelta(hours=12))
    fresh = store.log_in(PASSWORD, NOW)

    assert store.delete_expired(NOW) == 1
    assert store.is_logged_in(fresh, NOW)


def test_without_a_password_nobody_logs_in(store):
    with pytest.raises(PasswordNotSet):
        store.log_in("", NOW)


@pytest.mark.parametrize("password", ["", "a" * 11, "a" * 201])
def test_password_of_wrong_length_changes_nothing(store, quick_hash, password):
    store.set_password(PASSWORD)
    token = store.log_in(PASSWORD, NOW)

    with pytest.raises(PasswordRefused):
        store.set_password(password)

    assert store.is_logged_in(token, NOW)
    assert store.log_in(password, NOW) is None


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
    monkeypatch.setattr(sys, "argv", ["staff", "set-password"])
    monkeypatch.setattr(staff, "load_database_url", lambda: url)
    monkeypatch.setattr(getpass, "getpass", lambda prompt: next(answers))
    return staff.main()


def test_command_sets_password_without_showing_it(
    store, empty_database_url, quick_hash, monkeypatch, capsys
):
    assert run_command(monkeypatch, empty_database_url, PASSWORD, PASSWORD) == 0

    assert PASSWORD not in "".join(capsys.readouterr())
    assert store.log_in(PASSWORD, NOW)


def test_command_refuses_two_different_passwords(
    store, empty_database_url, quick_hash, monkeypatch, capsys
):
    assert run_command(monkeypatch, empty_database_url, PASSWORD, NEW_PASSWORD) == 1

    output = capsys.readouterr().out
    assert "różnią" in output
    assert PASSWORD not in output
    with pytest.raises(PasswordNotSet):
        store.log_in(PASSWORD, NOW)


def test_command_refuses_a_terminal_that_shows_typed_characters(monkeypatch, capsys):
    def visible(prompt):
        warnings.warn("widać", getpass.GetPassWarning, stacklevel=2)
        return PASSWORD

    monkeypatch.setattr(sys, "argv", ["staff", "set-password"])
    monkeypatch.setattr(staff, "load_database_url", lambda: "")
    monkeypatch.setattr(getpass, "getpass", visible)

    assert staff.main() == 1
    assert "nie ukrywa" in capsys.readouterr().out


def test_command_does_not_take_password_as_an_argument(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["staff", "set-password", PASSWORD])

    with pytest.raises(SystemExit):
        staff.main()
