"""Kalendarz Google pracownika. Tylko ten plik rozmawia z Google o wpisach."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import requests
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials

from app.calendar_rules import TIMEZONE
from voice_agent.config import CalendarSettings, ConfigError

# Same wpisy: bez usuwania kalendarzy i zmiany udostępniania.
SCOPE = "https://www.googleapis.com/auth/calendar.events"
ADDRESS = "https://www.googleapis.com/calendar/v3/calendars"
TIMEOUT_S = 10
DRIVE_LENGTH = timedelta(hours=1)
PAGE_SIZE = 2500
# Złe konto, za wolno, za dużo zapytań: kolejne zapytanie też się nie uda.
FAILURE_CODES = (401, 408, 429)
# Imię i telefon zostają w Google, bo do porównań są niepotrzebne.
EVENT_FIELDS = "id,etag,status,start"
ERASED = {"summary": "Usunięta jazda próbna", "description": "", "location": ""}


@dataclass(frozen=True)
class Event:
    id: str
    version: str
    # Puste przy wpisie całodniowym i czasem przy usuniętym.
    starts_at: datetime | None
    deleted: bool


class CalendarUnavailable(Exception):
    """Kalendarz nie działa. Komunikat to rodzaj lub kod błędu, bez danych klienta."""


class EventRefused(CalendarUnavailable):
    """Google odrzuciło to jedno zapytanie. Inne wpisy mogą działać."""


class EventChanged(Exception):
    """Ktoś zmienił wpis po naszym odczycie."""


class GoogleCalendar:
    def __init__(self, session: requests.Session, calendar_id: str) -> None:
        self._session = session
        self._events = f"{ADDRESS}/{quote(calendar_id, safe='')}/events"

    def add(self, event_id: str, title: str, description: str, starts_at: datetime) -> None:
        """Dodaje wpis. Powtórzenie z tym samym numerem nie tworzy drugiego."""
        event = {"id": event_id, "summary": title, "description": description}
        self._ask("POST", self._events, json=event | term(starts_at), expected=(409,))

    def all(self) -> dict[str, Event]:
        """Wszystkie wpisy, także z kosza."""
        params = {
            "showDeleted": "true",
            "maxResults": PAGE_SIZE,
            "fields": f"nextPageToken,items({EVENT_FIELDS})",
        }
        found = {}
        while True:
            page = read_json(self._ask("GET", self._events, params=params))
            for item in page.get("items", []):
                event = read_event(item)
                found[event.id] = event
            if not page.get("nextPageToken"):
                return found
            params["pageToken"] = page["nextPageToken"]

    def find(self, event_id: str) -> Event | None:
        params = {"fields": EVENT_FIELDS}
        answer = self._ask("GET", self._address(event_id), params=params, expected=(404,))
        return None if answer.status_code == 404 else read_event(read_json(answer))

    def move(self, event: Event, starts_at: datetime) -> None:
        """Ustawia termin. Nie nadpisuje zmiany nowszej niż podany odczyt."""
        self._change(event.id, term(starts_at), event.version)

    def erase(self, event_id: str) -> None:
        """Zaciera dane klienta, a potem usuwa wpis. Sam kosz pokazywałby je jeszcze 30 dni."""
        # Treść wpisu z kosza można zmienić dopiero po jego przywróceniu.
        answer = self._change(event_id, ERASED | {"status": "confirmed"}, expected=(404, 410))
        if answer.ok:
            self.delete(event_id)

    def delete(self, event_id: str) -> None:
        """Przenosi do kosza razem z treścią."""
        self._ask("DELETE", self._address(event_id), expected=(404, 410))

    def _address(self, event_id: str) -> str:
        return f"{self._events}/{quote(event_id, safe='')}"

    def _change(
        self,
        event_id: str,
        fields: Mapping[str, Any],
        version: str | None = None,
        expected: tuple[int, ...] = (),
    ) -> requests.Response:
        headers = {"If-Match": version} if version else {}
        address = self._address(event_id)
        answer = self._ask(
            "PATCH", address, json=fields, headers=headers, expected=(*expected, 412)
        )
        if answer.status_code == 412:
            raise EventChanged
        return answer

    def _ask(
        self, method: str, address: str, expected: tuple[int, ...] = (), **options: Any
    ) -> requests.Response:
        try:
            answer = self._session.request(method, address, timeout=TIMEOUT_S, **options)
        except (requests.RequestException, GoogleAuthError) as error:
            # Treść błędu zawiera adres, a w nim identyfikator kalendarza.
            raise CalendarUnavailable(type(error).__name__) from None
        if not answer.ok and answer.status_code not in expected:
            code = answer.status_code
            refused = 400 <= code < 500 and code not in FAILURE_CODES
            raise (EventRefused if refused else CalendarUnavailable)(f"kod {code}")
        return answer


def open_calendar(settings: CalendarSettings) -> GoogleCalendar:
    try:
        credentials = Credentials.from_service_account_file(
            settings.google_credentials_file, scopes=[SCOPE]
        )
    except (ValueError, OSError, GoogleAuthError):
        raise ConfigError("Plik z GOOGLE_APPLICATION_CREDENTIALS jest niepoprawny") from None
    return GoogleCalendar(AuthorizedSession(credentials), settings.calendar_id)


def new_event_id() -> str:
    """Google przyjmuje cyfry i litery od a do v, więc zapis szesnastkowy pasuje."""
    return uuid4().hex


def term(starts_at: datetime) -> dict[str, Any]:
    # Baza oddaje czas w swojej strefie, a wpis ma mieć polską.
    starts_at = starts_at.astimezone(TIMEZONE)
    # Puste `date` zamienia wpis całodniowy z powrotem na godzinny.
    return {
        name: {"dateTime": at.isoformat(), "timeZone": TIMEZONE.key, "date": None}
        for name, at in (("start", starts_at), ("end", starts_at + DRIVE_LENGTH))
    }


def read_json(answer: requests.Response) -> dict[str, Any]:
    try:
        return answer.json()
    except ValueError:
        raise CalendarUnavailable("niezrozumiała odpowiedź") from None


def read_event(item: Mapping[str, Any]) -> Event:
    starts_at = item.get("start", {}).get("dateTime")
    return Event(
        id=item["id"],
        version=item.get("etag", ""),
        starts_at=datetime.fromisoformat(starts_at) if starts_at else None,
        deleted=item.get("status") == "cancelled",
    )
