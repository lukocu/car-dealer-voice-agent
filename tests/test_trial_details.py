from datetime import datetime

import pytest

from voice_agent.trial_details import TrialDetails, parse_details

NOW = datetime(2026, 12, 25, 20, 27)
VALID = {
    "car": "Mazda CX-5",
    "name": "Anna",
    "phone": "512345678",
    "day": "2026-12-29",
    "time": "14:30",
}


def test_valid_details_are_normalized():
    details = parse_details(**{**VALID, "phone": "+48 512 345 678", "time": "9:30"}, now=NOW)

    assert details == TrialDetails("Mazda CX-5", "Anna", "512345678", "2026-12-29", "09:30")


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("car", "Mazda CX-y 5", "Auto spoza listy"),
        ("name", " ", "imienia"),
        ("phone", "51234567", "dziewięć cyfr"),
        ("phone", "5123456789", "dziewięć cyfr"),
        ("day", "przyszły wtorek", "termin"),
        ("day", "2026-12-24", "już minął"),
        ("time", "25:00", "termin"),
    ],
)
def test_invalid_details_are_rejected(field, value, message):
    with pytest.raises(ValueError, match=message):
        parse_details(**{**VALID, field: value}, now=NOW)


@pytest.mark.parametrize("time", ["00:01", "20:27"])
def test_past_hour_today_is_rejected(time):
    with pytest.raises(ValueError, match="godzina już minęła"):
        parse_details(**{**VALID, "day": "2026-12-25", "time": time}, now=NOW)


def test_later_hour_today_is_accepted():
    details = parse_details(**{**VALID, "day": "2026-12-25", "time": "20:28"}, now=NOW)

    assert (details.day, details.time) == ("2026-12-25", "20:28")
