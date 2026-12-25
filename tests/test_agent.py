import asyncio
from datetime import datetime

import pytest
from livekit.agents.llm import ToolError

from voice_agent.agent import OTHER_CAR, DealerAgent, TrialDetails, parse_details
from voice_agent.prompt import GREETING, build_instructions
from voice_agent.services import CAR_NAMES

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


def test_agent_checks_the_hour_at_the_moment_of_saving():
    times = iter([NOW, NOW.replace(hour=21)])
    agent = DealerAgent(clock=lambda: next(times))

    with pytest.raises(ToolError, match="godzina już minęła"):
        asyncio.run(agent.save_details(**{**VALID, "day": "2026-12-25", "time": "20:45"}))


def test_tool_accepts_only_cars_from_the_list():
    schema = DealerAgent.save_details.__annotations__["car"].__args__

    assert schema == (*CAR_NAMES, OTHER_CAR)


def test_tool_error_leaves_details_empty_and_success_does_not_touch_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    agent = DealerAgent(clock=lambda: NOW)

    with pytest.raises(ToolError, match="dziewięć cyfr"):
        asyncio.run(agent.save_details(**{**VALID, "phone": "123"}))
    assert agent.details is None

    asyncio.run(agent.save_details(**VALID))
    assert agent.details == TrialDetails(**VALID)
    assert list(tmp_path.iterdir()) == []


def test_agent_introduces_itself_as_ai():
    assert "asystent AI" in GREETING


def test_instructions_contain_cars_and_calendar():
    instructions = build_instructions(NOW)

    assert "Škoda Superb" in instructions
    assert "- piątek: 2026-12-25 (ten tydzień)\n- sobota: 2026-12-26 (ten" in instructions
    assert "- wtorek: 2026-12-29 (przyszły tydzień)" in instructions
    assert "dzisiaj o 20:27" in instructions
    assert "„Za dwie godziny” to 2026-12-25, godzina 22:27" in instructions
    assert "- wtorek: 2027-01-05 (za 2 tygodnie)" in instructions


def test_two_hours_from_late_evening_is_the_next_day():
    instructions = build_instructions(datetime(2026, 12, 25, 23, 10))

    assert "„Za dwie godziny” to 2026-12-26, godzina 01:10" in instructions
