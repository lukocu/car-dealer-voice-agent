import json
import logging
from datetime import datetime, timedelta

import pytest
import requests
from google.auth.exceptions import RefreshError

from app.calendar_rules import TIMEZONE
from app.google_calendar import (
    TIMEOUT_S,
    CalendarUnavailable,
    Event,
    EventChanged,
    EventRefused,
    GoogleCalendar,
    new_event_id,
    open_calendar,
)
from voice_agent.config import CalendarSettings, ConfigError

CALENDAR_ID = "jazdy/próba@test"
EVENTS = "https://www.googleapis.com/calendar/v3/calendars/jazdy%2Fpr%C3%B3ba%40test/events"
STARTS_AT = datetime(2027, 1, 4, 10, tzinfo=TIMEZONE)
ITEM = {
    "id": "abc",
    "etag": '"1"',
    "status": "confirmed",
    "start": {"dateTime": "2027-01-04T09:00:00Z"},
}
EVENT = Event(id="abc", version='"1"', starts_at=STARTS_AT, deleted=False)


def reply(code=200, body=None):
    answer = requests.Response()
    answer.status_code = code
    answer._content = b"" if body is None else json.dumps(body).encode()
    return answer


class FakeGoogle:
    """Oddaje kolejne przygotowane odpowiedzi i pamięta zapytania."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked = []

    def request(self, method, address, **options):
        # Kopia, bo klient zmienia parametry między stronami.
        self.asked.append((method, address, json.loads(json.dumps(options))))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def connect(*answers):
    google = FakeGoogle(*answers)
    return GoogleCalendar(google, CALENDAR_ID), google


def test_added_event_lasts_an_hour_in_polish_time():
    calendar, google = connect(reply())

    calendar.add("abc", "Škoda", "Anna", STARTS_AT)

    [(method, address, options)] = google.asked
    assert (method, address) == ("POST", EVENTS)
    assert options["timeout"] == TIMEOUT_S
    event = options["json"]
    assert (event["id"], event["summary"], event["description"]) == ("abc", "Škoda", "Anna")
    assert event["start"]["dateTime"] == "2027-01-04T10:00:00+01:00"
    assert event["end"]["dateTime"] == "2027-01-04T11:00:00+01:00"
    assert event["start"]["timeZone"] == "Europe/Warsaw"


def test_adding_twice_is_not_an_error():
    calendar, _ = connect(reply(409))

    calendar.add("abc", "Škoda", "Anna", STARTS_AT)


def test_list_joins_pages_and_includes_deleted():
    deleted = {"id": "def", "etag": '"2"', "status": "cancelled"}
    calendar, google = connect(
        reply(body={"items": [ITEM], "nextPageToken": "dalej"}),
        reply(body={"items": [deleted]}),
    )

    assert calendar.all() == {
        "abc": EVENT,
        "def": Event(id="def", version='"2"', starts_at=None, deleted=True),
    }
    first, second = (options["params"] for _, _, options in google.asked)
    assert first["showDeleted"] == "true"
    assert "pageToken" not in first
    assert second["pageToken"] == "dalej"


def test_failed_page_does_not_give_a_partial_list():
    calendar, _ = connect(reply(body={"items": [ITEM], "nextPageToken": "dalej"}), reply(503))

    with pytest.raises(CalendarUnavailable, match="kod 503"):
        calendar.all()


def test_find_reads_one_event_or_nothing():
    calendar, google = connect(reply(body=ITEM), reply(404))

    assert calendar.find("abc") == EVENT
    assert calendar.find("abc") is None
    assert google.asked[0][:2] == ("GET", f"{EVENTS}/abc")


def test_all_day_event_has_no_hour():
    calendar, _ = connect(reply(body=ITEM | {"start": {"date": "2027-01-04"}}))

    assert calendar.find("abc").starts_at is None


def test_move_requires_the_version_that_was_read():
    calendar, google = connect(reply(), reply(412))

    calendar.move(EVENT, STARTS_AT + timedelta(hours=2))
    with pytest.raises(EventChanged):
        calendar.move(EVENT, STARTS_AT)

    method, address, options = google.asked[0]
    assert (method, address) == ("PATCH", f"{EVENTS}/abc")
    assert options["headers"] == {"If-Match": '"1"'}
    assert set(options["json"]) == {"start", "end"}
    assert options["json"]["start"]["dateTime"] == "2027-01-04T12:00:00+01:00"
    # Bez tego wpis całodniowy nie wróci na swoją godzinę.
    assert options["json"]["start"]["date"] is None


@pytest.mark.parametrize("code", [204, 404, 410])
def test_deleting_a_missing_event_is_not_an_error(code):
    calendar, google = connect(reply(code))

    calendar.delete("abc")

    assert google.asked[0][:2] == ("DELETE", f"{EVENTS}/abc")


def test_erase_clears_the_text_before_deleting():
    calendar, google = connect(reply(), reply(204))

    calendar.erase("abc")

    assert [method for method, _, _ in google.asked] == ["PATCH", "DELETE"]
    changed = google.asked[0][2]["json"]
    assert changed["status"] == "confirmed"
    assert (changed["description"], changed["location"]) == ("", "")
    assert changed["summary"] == "Usunięta jazda próbna"


def test_erasing_a_missing_event_is_not_an_error():
    calendar, google = connect(reply(404))

    calendar.erase("abc")

    assert len(google.asked) == 1


def test_event_stays_when_its_text_was_not_cleared():
    calendar, google = connect(reply(500))

    with pytest.raises(CalendarUnavailable):
        calendar.erase("abc")

    assert len(google.asked) == 1


@pytest.mark.parametrize("code", [401, 403, 404, 429, 500])
def test_other_answers_mean_the_calendar_is_unavailable(code, caplog):
    caplog.set_level(logging.DEBUG)
    calendar, _ = connect(reply(code, {"error": "Anna 601234567"}))

    with pytest.raises(CalendarUnavailable) as caught:
        calendar.add("abc", "Škoda", "Anna 601234567", STARTS_AT)

    assert str(caught.value) == f"kod {code}"
    assert isinstance(caught.value, EventRefused) is (code in (403, 404))
    assert caplog.text == ""


@pytest.mark.parametrize(
    "error", [requests.ConnectionError(EVENTS), requests.Timeout(EVENTS), RefreshError(EVENTS)]
)
def test_connection_error_does_not_reveal_the_address(error):
    calendar, _ = connect(error)

    with pytest.raises(CalendarUnavailable) as caught:
        calendar.find("abc")

    assert str(caught.value) == type(error).__name__
    # Bez tego pełny opis błędu w logu pokazałby też pierwotny komunikat.
    assert caught.value.__suppress_context__


def test_answer_that_is_not_json_means_unavailable():
    broken = reply()
    broken._content = b"<html>"
    calendar, _ = connect(broken)

    with pytest.raises(CalendarUnavailable):
        calendar.all()


def test_event_id_uses_only_characters_allowed_by_google():
    assert set(new_event_id()) <= set("0123456789abcdefghijklmnopqrstuv")
    assert new_event_id() != new_event_id()


def test_broken_credentials_file_is_a_setting_error(tmp_path):
    file = tmp_path / "konto.json"
    file.write_text('{"private_key": "sekret"}', encoding="utf-8")

    with pytest.raises(ConfigError) as caught:
        open_calendar(CalendarSettings(file, CALENDAR_ID))

    assert "sekret" not in str(caught.value)
