"""Jazdy w kalendarzu pracownika. Działa w serwerze panelu, bez udziału agenta głosowego."""

import asyncio
import logging
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timedelta

import psycopg
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from app.calendar_rules import TIMEZONE, MoveProblem
from app.db import private_transaction
from app.drives import DRIVE_FIELDS, Drive, DriveStore, MoveRefused
from app.google_calendar import (
    CalendarUnavailable,
    Event,
    EventChanged,
    EventRefused,
    GoogleCalendar,
    open_calendar,
)
from app.logs import show_info
from voice_agent.config import ConfigError, load_calendar_settings

CHECK_EVERY_S = 30
PAUSE_AFTER_FAILURE_S = 60
LONGEST_PAUSE_S = 600
# Tyle czasu pracownik ma na cofnięcie przypadkowego usunięcia.
UNDO_TIME = timedelta(minutes=1)
# Krótka przerwa mija sama, więc panel mówi dopiero o dłuższej.
REPORT_AFTER = timedelta(minutes=5)
REFUSAL_SHOWN_FOR = timedelta(hours=24)

logger = logging.getLogger(__name__)


class LinksUnavailable(Exception):
    """Baza nie odpowiada."""


@dataclass(frozen=True)
class Link:
    """Jazda z bazy i jej potwierdzony wpis."""

    drive_id: int
    event_id: str
    starts_at: datetime
    deleted_seen_at: datetime | None


@dataclass
class Changes:
    moved: int = 0
    reverted: int = 0
    cancelled: int = 0
    added: int = 0
    erased: int = 0
    # Wpisy, których Google nie przyjęło. Następne porównanie próbuje ponownie.
    refused: int = 0

    def describe(self) -> str:
        """Same liczby, np. „dodane 2, wyczyszczone 1”."""
        counts = {
            "przeniesione": self.moved,
            "cofnięte": self.reverted,
            "odwołane": self.cancelled,
            "dodane": self.added,
            "wyczyszczone": self.erased,
        }
        return ", ".join(f"{name} {count}" for name, count in counts.items() if count)


@dataclass
class SyncHealth:
    """Ostatnie udane porównanie, a przed pierwszym start serwera."""

    checked_at: datetime
    # Od kiedy Google bez przerwy odrzuca część zmian, np. po odebraniu uprawnień.
    refused_since: datetime | None = None


@dataclass(frozen=True)
class RefusedMove:
    car_name: str
    # Termin, który nadal obowiązuje.
    starts_at: datetime
    reason: MoveProblem


@dataclass(frozen=True)
class CalendarStatus:
    """Stan dla panelu, bez imion i telefonów."""

    enabled: bool = False
    # Nadchodzące jazdy, które za długo nie mają wpisu.
    waiting: int = 0
    out_of_date: bool = False
    # Kalendarz da się odczytać, ale część zmian nie przechodzi, także usuwanie danych.
    changes_refused: bool = False
    refused_moves: tuple[RefusedMove, ...] = ()


class CalendarSync:
    """Przenosi zmiany pracownika do bazy, a potem doprowadza kalendarz do jej stanu.

    Termin w bazie zmienia się tylko tutaj, więc różnica zawsze jest zmianą
    pracownika. Nie trzyma transakcji podczas pytania Google.
    """

    def __init__(self, pool: ConnectionPool, calendar: GoogleCalendar) -> None:
        self._pool = pool
        self._calendar = calendar
        self._drives = DriveStore(pool)

    def run(self, now: datetime) -> Changes:
        # Bez dostępu do kalendarza każdy wpis wygląda na usunięty, więc najpierw sprawdzamy całość.
        events = self._calendar.all()
        changes = Changes()
        self._receive(events, now, changes)
        for event_id, drive in self._waiting(now):
            with one_event(changes):
                self._add(event_id, drive)
                changes.added += 1
        for event_id in self._abandoned():
            with one_event(changes):
                self._erase(event_id)
                changes.erased += 1
        return changes

    def _receive(self, events: dict[str, Event], now: datetime, changes: Changes) -> None:
        moves = []
        for link in self._links():
            with one_event(changes):
                event = self._current(link, events.get(link.event_id), now)
                if event is None:
                    continue
                if event.deleted:
                    changes.cancelled += self._cancel(link, now)
                    continue
                if link.deleted_seen_at:
                    self._remember(link, deleted_seen_at=None)
                if event.starts_at != link.starts_at:
                    moves.append((link, event))

        for link, event, problem in self._move_all(moves, now, changes):
            with one_event(changes):
                self._revert(link, event, problem, now)
                changes.reverted += 1

    def _links(self) -> list[Link]:
        with self._connection() as connection, connection.cursor(row_factory=class_row(Link)) as c:
            return c.execute(
                "SELECT drive_id, event_id, starts_at, deleted_seen_at"
                " FROM calendar_events JOIN trial_drives ON id = drive_id"
                " WHERE added_at IS NOT NULL ORDER BY drive_id"
            ).fetchall()

    def _current(self, link: Link, event: Event | None, now: datetime) -> Event | None:
        """Aktualny wpis albo nic, gdy nie ma czego zmieniać."""
        if event and event.deleted and link.starts_at <= now:
            # Jazda już się odbyła, więc sprzątanie kalendarza jej nie odwołuje.
            return None
        if event and not event.deleted and event.starts_at == link.starts_at:
            return event
        # Lista mogła powstać przed ostatnią zmianą, więc przed zmianą jazdy pytamy jeszcze raz.
        event = self._calendar.find(link.event_id)
        if event is None:
            # Brak wpisu to nie odwołanie. Bez powiązania jazda dostanie nowy wpis.
            self._forget(link.event_id)
        return event

    def _cancel(self, link: Link, now: datetime) -> bool:
        if link.deleted_seen_at is None:
            self._remember(link, deleted_seen_at=now)
            return False
        return now - link.deleted_seen_at >= UNDO_TIME and self._drives.cancel(link.drive_id, now)

    def _move_all(
        self, moves: list[tuple[Link, Event]], now: datetime, changes: Changes
    ) -> list[tuple[Link, Event, MoveProblem]]:
        """Zwraca odrzucone. Udane przeniesienie może zwolnić miejsce dla odrzuconego wcześniej."""
        while True:
            refused = [
                (link, event, problem)
                for link, event in moves
                if (problem := self._move(link, event, now))
            ]
            changes.moved += len(moves) - len(refused)
            if len(refused) == len(moves):
                return refused
            moves = [(link, event) for link, event, _ in refused]

    def _move(self, link: Link, event: Event, now: datetime) -> MoveProblem | None:
        if event.starts_at is None:
            return MoveProblem.ALL_DAY
        try:
            self._drives.move(link.drive_id, event.starts_at, now)
        except MoveRefused as refusal:
            return refusal.problem
        self._remember(link, refused_reason=None, refused_starts_at=None, refused_at=None)
        return None

    def _revert(self, link: Link, event: Event, problem: MoveProblem, now: datetime) -> None:
        self._remember(
            link, refused_reason=problem.value, refused_starts_at=event.starts_at, refused_at=now
        )
        with self._connection() as connection:
            row = connection.execute(
                "SELECT starts_at FROM trial_drives WHERE id = %s", [link.drive_id]
            ).fetchone()
        if row is None:
            return
        # Drugi serwer mógł w tym czasie przyjąć inne przeniesienie, więc wraca termin z bazy.
        # Nowszą zmianę pracownika odbierze następne porównanie.
        with suppress(EventChanged):
            self._calendar.move(event, row[0])

    def _remember(self, link: Link, **fields: object) -> None:
        names = ", ".join(f"{name} = %s" for name in fields)
        with self._connection() as connection:
            connection.execute(
                f"UPDATE calendar_events SET {names} WHERE event_id = %s",
                [*fields.values(), link.event_id],
            )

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
        self._forget(event_id)

    def _forget(self, event_id: str) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM calendar_events WHERE event_id = %s", [event_id])


def read_status(pool: ConnectionPool, health: SyncHealth | None, now: datetime) -> CalendarStatus:
    if health is None:
        return CalendarStatus()
    with private_transaction(pool, "Baza kalendarza", LinksUnavailable) as connection:
        (waiting,) = connection.execute(
            "SELECT count(*) FROM trial_drives LEFT JOIN calendar_events ON drive_id = id"
            " WHERE added_at IS NULL AND starts_at > %s AND created_at < %s",
            [now, now - REPORT_AFTER],
        ).fetchone()
        refused = connection.execute(
            "SELECT car_name, starts_at, refused_reason"
            " FROM trial_drives JOIN calendar_events ON drive_id = id"
            " WHERE refused_at > %s AND starts_at > %s ORDER BY refused_at DESC, id",
            [now - REFUSAL_SHOWN_FOR, now],
        ).fetchall()
    return CalendarStatus(
        enabled=True,
        waiting=waiting,
        out_of_date=now - health.checked_at > REPORT_AFTER,
        changes_refused=bool(health.refused_since and now - health.refused_since > REPORT_AFTER),
        refused_moves=tuple(
            RefusedMove(car_name, starts_at, MoveProblem(reason))
            for car_name, starts_at, reason in refused
        ),
    )


@contextmanager
def one_event(changes: Changes) -> Iterator[None]:
    """Jeden odrzucony wpis nie zatrzymuje pozostałych. Awaria całości przerywa porównanie."""
    try:
        yield
    except EventRefused:
        changes.refused += 1


def describe(drive: Drive) -> tuple[str, str]:
    """Tytuł i opis wpisu."""
    phone = " ".join(drive.phone[start : start + 3] for start in range(0, len(drive.phone), 3))
    return f"{drive.car_name}, {drive.client_name}", f"Telefon: {phone}"


async def sync_calendar(pool: ConnectionPool, health: SyncHealth) -> None:
    """Działa do zamknięcia serwera. Złe ustawienia wyłączają tylko kalendarz."""
    try:
        calendar = open_calendar(load_calendar_settings())
    except ConfigError as error:
        logger.error("Kalendarz wyłączony. Ustawienia: %s", error)
        return
    show_info(logger)
    await keep_syncing(CalendarSync(pool, calendar), health)


async def keep_syncing(sync: CalendarSync, health: SyncHealth) -> None:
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
            health.checked_at = datetime.now(TIMEZONE)
            health.refused_since = (
                (health.refused_since or health.checked_at) if changes.refused else None
            )
            pause = CHECK_EVERY_S
            if done := changes.describe():
                logger.info("Kalendarz: %s", done)
            if changes.refused != refused:
                refused = changes.refused
                logger.warning("Kalendarz: wpisy odrzucone przez Google: %s", refused)
        await asyncio.sleep(pause)
