"""Zajęte terminy i zapis jazd próbnych w bazie."""

from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import psycopg
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from app.calendar_rules import (
    DRIVES_AT_ONCE,
    TIMEZONE,
    MoveProblem,
    TakenSlot,
    free_hours,
    move_problem,
    slot_start,
)
from app.db import private_transaction

# Dowolna stała liczba, inna niż przy zmianach tabel: zapisy jazd czekają na siebie.
BOOKING_LOCK = 20261226
MAX_UPCOMING_DRIVES = 2
KEEP_DAYS = 7

DRIVE_FIELDS = "id, car_id, car_name, starts_at, client_name, phone"


@dataclass(frozen=True)
class Drive:
    id: int
    car_id: int
    car_name: str
    starts_at: datetime
    # Danych klienta nie widać, gdy ktoś wypisze jazdę w logu.
    client_name: str = field(repr=False)
    phone: str = field(repr=False)


class BookingRefused(Exception):
    """Jazda nie została zapisana, bo nie pozwala na to zasada salonu."""


class SlotUnavailable(BookingRefused):
    """Termin jest zajęty albo poza kalendarzem."""


class CarUnavailable(BookingRefused):
    """Auta nie ma już w ofercie."""


class PhoneLimitReached(BookingRefused):
    """Ten numer ma już dwie nadchodzące jazdy."""


class PhoneBusy(BookingRefused):
    """Ten numer ma już o tej godzinie jazdę innym autem."""


class MoveRefused(Exception):
    """Jazda zostaje na poprzednim terminie."""

    def __init__(self, problem: MoveProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem


class DrivesUnavailable(Exception):
    """Baza nie odpowiada. Nie wolno mówić, że jazda jest zapisana."""


class DriveStore:
    """Jazdy w bazie. Korzysta z otwartej puli, np. `offer.pool`."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def _connection(self) -> AbstractContextManager[psycopg.Connection]:
        return private_transaction(self._pool, "Baza jazd", DrivesUnavailable)

    def taken(self, first: date, last: date) -> list[TakenSlot]:
        """Zajęte terminy od pierwszego do ostatniego dnia włącznie."""
        with self._connection() as connection:
            return read_taken(connection, first, last)

    def save(
        self, car_id: int, day: date, hour: int, client_name: str, phone: str, now: datetime
    ) -> Drive:
        """Zapisuje jazdę. Powtórzony zapis zwraca tę samą jazdę."""
        starts_at = slot_start(day, hour)
        with self._connection() as connection, connection.cursor(row_factory=class_row(Drive)) as c:
            lock_bookings(connection)
            upcoming = c.execute(
                f"SELECT {DRIVE_FIELDS} FROM trial_drives WHERE phone = %s AND starts_at > %s",
                [phone, now],
            ).fetchall()
            for drive in upcoming:
                if (drive.car_id, drive.starts_at) == (car_id, starts_at):
                    return drive

            taken = read_taken(connection, day, day)
            if hour not in free_hours(day, car_id, taken, now):
                raise SlotUnavailable
            car = connection.execute(
                "SELECT brand || ' ' || model FROM cars WHERE id = %s AND status = 'available'",
                [car_id],
            ).fetchone()
            if car is None:
                raise CarUnavailable
            if any(drive.starts_at == starts_at for drive in upcoming):
                raise PhoneBusy
            if len(upcoming) >= MAX_UPCOMING_DRIVES:
                raise PhoneLimitReached

            places = connection.execute(
                "SELECT place FROM trial_drives WHERE starts_at = %s", [starts_at]
            )
            place = first_free({place for (place,) in places})
            return c.execute(
                "INSERT INTO trial_drives (car_id, car_name, starts_at, place, client_name, phone)"
                f" VALUES (%s, %s, %s, %s, %s, %s) RETURNING {DRIVE_FIELDS}",
                [car_id, car[0], starts_at, place, client_name, phone],
            ).fetchone()

    def move(self, drive_id: int, starts_at: datetime, now: datetime) -> bool:
        """Zmienia termin na wybrany przez pracownika. False, gdy tej jazdy już nie ma."""
        with self._connection() as connection:
            lock_bookings(connection)
            row = connection.execute(
                "SELECT car_id, phone, starts_at FROM trial_drives WHERE id = %s", [drive_id]
            ).fetchone()
            if row is None:
                return False
            car_id, phone, current = row
            if current == starts_at:
                return True
            if problem := move_problem(starts_at, now):
                raise MoveRefused(problem)
            others = connection.execute(
                "SELECT car_id, phone, place FROM trial_drives WHERE starts_at = %s", [starts_at]
            ).fetchall()
            if any(car_id == other for other, _, _ in others):
                raise MoveRefused(MoveProblem.CAR_BUSY)
            if any(phone == other for _, other, _ in others):
                raise MoveRefused(MoveProblem.CLIENT_BUSY)
            if len(others) >= DRIVES_AT_ONCE:
                raise MoveRefused(MoveProblem.FULL)
            connection.execute(
                "UPDATE trial_drives SET starts_at = %s, place = %s WHERE id = %s",
                [starts_at, first_free({place for _, _, place in others}), drive_id],
            )
            return True

    def cancel(self, drive_id: int, now: datetime) -> bool:
        """Usuwa jazdę, która się jeszcze nie zaczęła."""
        with self._connection() as connection:
            lock_bookings(connection)
            deleted = connection.execute(
                "DELETE FROM trial_drives WHERE id = %s AND starts_at > %s", [drive_id, now]
            )
            return deleted.rowcount > 0

    def delete_old(self, now: datetime) -> int:
        """Usuwa jazdy, od których dnia minęło ponad 7 dni. Zwraca ich liczbę."""
        oldest_kept = now.astimezone(TIMEZONE).date() - timedelta(days=KEEP_DAYS)
        with self._connection() as connection:
            return connection.execute(
                "DELETE FROM trial_drives WHERE starts_at < %s", [slot_start(oldest_kept, 0)]
            ).rowcount


def lock_bookings(connection: psycopg.Connection) -> None:
    """Od tego miejsca do końca transakcji nikt inny nie zmienia jazd."""
    connection.execute("SELECT pg_advisory_xact_lock(%s)", [BOOKING_LOCK])


def first_free(places: set[int]) -> int:
    return min({*range(1, DRIVES_AT_ONCE + 1)} - places)


def read_taken(connection: psycopg.Connection, first: date, last: date) -> list[TakenSlot]:
    with connection.cursor(row_factory=class_row(TakenSlot)) as cursor:
        return cursor.execute(
            "SELECT car_id, starts_at FROM trial_drives WHERE starts_at >= %s AND starts_at < %s",
            [slot_start(first, 0), slot_start(last + timedelta(days=1), 0)],
        ).fetchall()
