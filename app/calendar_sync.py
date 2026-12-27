"""Jazdy w kalendarzu pracownika. Działa w serwerze panelu, bez udziału agenta głosowego."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime

import psycopg
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from app.calendar_rules import TIMEZONE
from app.db import private_transaction
from app.drives import DRIVE_FIELDS, Drive
from app.google_calendar import CalendarUnavailable, EventRefused, GoogleCalendar, open_calendar
from app.logs import show_info
from voice_agent.config import ConfigError, load_calendar_settings

CHECK_EVERY_S = 30
PAUSE_AFTER_FAILURE_S = 60
LONGEST_PAUSE_S = 600

logger = logging.getLogger(__name__)


class LinksUnavailable(Exception):
    """Baza nie odpowiada."""


@dataclass(frozen=True)
class Changes:
    added: int
    erased: int
    # Wpisy, których Google nie przyjęło. Następne porównanie próbuje ponownie.
    refused: int


class CalendarSync:
    """Doprowadza kalendarz do stanu bazy. Nie trzyma transakcji podczas pytania Google."""

    def __init__(self, pool: ConnectionPool, calendar: GoogleCalendar) -> None:
        self._pool = pool
        self._calendar = calendar

    def run(self, now: datetime) -> Changes:
        # Bez dostępu do kalendarza każdy wpis wygląda na usunięty, więc najpierw sprawdzamy całość.
        self._calendar.all()
        added = [attempt(self._add, event_id, drive) for event_id, drive in self._waiting(now)]
        erased = [attempt(self._erase, event_id) for event_id in self._abandoned()]
        return Changes(sum(added), sum(erased), [*added, *erased].count(False))

    def _connection(self) -> AbstractContextManager[psycopg.Connection]:
        return private_transaction(self._pool, "Baza kalendarza", LinksUnavailable)

    def _waiting(self, now: datetime) -> list[tuple[str, Drive]]:
        """Nadchodzące jazdy bez potwierdzonego wpisu."""
        with self._connection() as connection, connection.cursor(row_factory=class_row(Drive)) as c:
            # Numer jest w bazie przed wysłaniem, więc ponowna próba nie doda drugiego wpisu.
            connection.execute(
                "INSERT INTO calendar_events (drive_id, event_id)"
                " SELECT id, replace(gen_random_uuid()::text, '-', '')"
                " FROM trial_drives WHERE starts_at > %s ON CONFLICT DO NOTHING",
                [now],
            )
            events = dict(
                connection.execute(
                    "SELECT drive_id, event_id FROM calendar_events WHERE added_at IS NULL"
                ).fetchall()
            )
            drives = c.execute(
                f"SELECT {DRIVE_FIELDS} FROM trial_drives"
                " WHERE id = ANY(%s) AND starts_at > %s ORDER BY starts_at, id",
                [list(events), now],
            ).fetchall()
        return [(events[drive.id], drive) for drive in drives]

    def _add(self, event_id: str, drive: Drive) -> None:
        self._calendar.add(event_id, *describe(drive), drive.starts_at)
        with self._connection() as connection:
            known = connection.execute(
                "UPDATE calendar_events SET added_at = now() WHERE event_id = %s", [event_id]
            ).rowcount
        if not known:
            # Jazda zniknęła w trakcie wysyłania, a drugi serwer usunął już powiązanie.
            self._calendar.erase(event_id)

    def _abandoned(self) -> list[str]:
        """Wpisy jazd, których nie ma już w bazie."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT event_id FROM calendar_events e"
                " WHERE NOT EXISTS (SELECT FROM trial_drives d WHERE d.id = e.drive_id)"
                " ORDER BY drive_id"
            ).fetchall()
        return [event_id for (event_id,) in rows]

    def _erase(self, event_id: str) -> None:
        self._calendar.erase(event_id)
        with self._connection() as connection:
            connection.execute("DELETE FROM calendar_events WHERE event_id = %s", [event_id])


def attempt(change: Callable[..., None], *arguments: object) -> bool:
    """Jeden odrzucony wpis nie zatrzymuje pozostałych. Awaria całości przerywa porównanie."""
    try:
        change(*arguments)
    except EventRefused:
        return False
    return True


def describe(drive: Drive) -> tuple[str, str]:
    """Tytuł i opis wpisu."""
    phone = " ".join(drive.phone[start : start + 3] for start in range(0, len(drive.phone), 3))
    return f"{drive.car_name}, {drive.client_name}", f"Telefon: {phone}"


async def sync_calendar(pool: ConnectionPool) -> None:
    """Działa do zamknięcia serwera. Złe ustawienia wyłączają tylko kalendarz."""
    try:
        calendar = open_calendar(load_calendar_settings())
    except ConfigError as error:
        logger.error("Kalendarz wyłączony. Ustawienia: %s", error)
        return
    show_info(logger)
    await keep_syncing(CalendarSync(pool, calendar))


async def keep_syncing(sync: CalendarSync) -> None:
    pause = CHECK_EVERY_S
    refused = 0
    while True:
        try:
            changes = await asyncio.to_thread(sync.run, datetime.now(TIMEZONE))
        except Exception as error:
            # Treść innych błędów może zawierać dane klienta.
            known = isinstance(error, CalendarUnavailable)
            logger.error("Kalendarz: %s", error if known else type(error).__name__)
            pause = min(max(pause * 2, PAUSE_AFTER_FAILURE_S), LONGEST_PAUSE_S)
        else:
            pause = CHECK_EVERY_S
            if changes.added or changes.erased:
                logger.info("Kalendarz: dodane %s, wyczyszczone %s", changes.added, changes.erased)
            if changes.refused != refused:
                refused = changes.refused
                logger.warning("Kalendarz: wpisy odrzucone przez Google: %s", refused)
        await asyncio.sleep(pause)
