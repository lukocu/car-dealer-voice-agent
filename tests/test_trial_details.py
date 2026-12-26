from datetime import date

import pytest

from voice_agent.trial_details import TrialDetails, parse_details

VALID = {"car_id": 3, "name": "Anna", "phone": "512345678", "day": "2026-12-29", "hour": 14}


def test_valid_details_are_normalized():
    details = parse_details(**{**VALID, "name": " Anna  Maria ", "phone": "+48 512 345 678"})

    assert details == TrialDetails(3, "Anna Maria", "512345678", date(2026, 12, 29), 14)


@pytest.mark.parametrize("phone", ["512 345, 678", "512. 345. 678", "512-345-678"])
def test_phone_may_be_dictated_in_parts(phone):
    assert parse_details(**{**VALID, "phone": phone}).phone == "512345678"


@pytest.mark.parametrize("phone", ["045007000", "480123456"])
def test_zeros_and_number_starting_like_country_code_are_kept(phone):
    assert parse_details(**{**VALID, "phone": phone}).phone == phone


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", " ", "imienia"),
        ("name", "Anna 512", "imię"),
        ("name", "A" * 61, "imię"),
        ("phone", "51234567", "dziewięć cyfr"),
        ("phone", "5123456789", "dziewięć cyfr"),
        ("phone", "49512345678", "dziewięć cyfr"),
        ("day", "przyszły wtorek", "dzień"),
        ("day", "2026-02-30", "dzień"),
        ("hour", 25, "godzina"),
        ("hour", -1, "godzina"),
    ],
)
def test_invalid_details_are_rejected(field, value, message):
    with pytest.raises(ValueError, match=message):
        parse_details(**{**VALID, field: value})


def test_longest_name_is_accepted():
    assert parse_details(**{**VALID, "name": "A" * 60}).name == "A" * 60


def test_client_data_is_not_printed():
    text = repr(parse_details(**VALID))

    assert "Anna" not in text
    assert "512345678" not in text
