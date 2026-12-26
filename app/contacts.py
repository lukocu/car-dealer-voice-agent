"""Prośby o kontakt z pracownikiem. Znikają po 7 dniach, także niezałatwione."""

from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

import psycopg
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from app.db import private_transaction

KEEP_FOR = timedelta(days=7)
VISIBLE = "(is_example OR created_at >= %(oldest)s)"

ROW_FIELDS = "id, client_name, matter, created_at, conversation_id, is_example"
CONTACT_FIELDS = f"{ROW_FIELDS}, phone, handled_at"


@dataclass(frozen=True)
class ContactRow:
    """Prośba na liście: bez telefonu."""

    id: int
    # Danych klienta nie widać, gdy ktoś wypisze prośbę w logu.
    client_name: str = field(repr=False)
    matter: str = field(repr=False)
    created_at: datetime
    conversation_id: int | None
    is_example: bool


@dataclass(frozen=True)
class ContactRequest(ContactRow):
    phone: str = field(repr=False)
    handled_at: datetime | None


class ContactsUnavailable(Exception):
    """Baza nie odpowiada. Nie wolno mówić, że prośba jest zapisana."""


class ContactStore:
    """Prośby w bazie. Korzysta z otwartej puli, np. `offer.pool`."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def _transaction(self) -> AbstractContextManager[psycopg.Connection]:
        return private_transaction(self._pool, "Baza próśb o kontakt", ContactsUnavailable)

    def save(
        self, key: UUID, client_name: str, phone: str, matter: str, now: datetime
    ) -> ContactRequest:
        """Zapisuje prośbę. Powtórzony zapis z tym samym kluczem zwraca tę samą prośbę."""
        with (
            self._transaction() as connection,
            connection.cursor(row_factory=class_row(ContactRequest)) as cursor,
        ):
            saved = cursor.execute(
                "INSERT INTO contact_requests (request_key, client_name, phone, matter, created_at)"
                " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (request_key) DO NOTHING"
                f" RETURNING {CONTACT_FIELDS}",
                [key, client_name, phone, matter, now],
            ).fetchone()
            return (
                saved
                or cursor.execute(
                    f"SELECT {CONTACT_FIELDS} FROM contact_requests WHERE request_key = %s", [key]
                ).fetchone()
            )

    def waiting(self, now: datetime) -> list[ContactRow]:
        """Niezałatwione, od najnowszej. Starsze niż 7 dni pomija, nawet gdy jeszcze są w bazie."""
        with (
            self._transaction() as connection,
            connection.cursor(row_factory=class_row(ContactRow)) as cursor,
        ):
            return cursor.execute(
                f"SELECT {ROW_FIELDS} FROM contact_requests"
                f" WHERE handled_at IS NULL AND {VISIBLE} ORDER BY created_at DESC, id DESC",
                {"oldest": now - KEEP_FOR},
            ).fetchall()

    def get(self, number: int, now: datetime) -> ContactRequest | None:
        with (
            self._transaction() as connection,
            connection.cursor(row_factory=class_row(ContactRequest)) as cursor,
        ):
            return cursor.execute(
                f"SELECT {CONTACT_FIELDS} FROM contact_requests WHERE id = %(id)s AND {VISIBLE}",
                {"id": number, "oldest": now - KEEP_FOR},
            ).fetchone()

    def set_handled(self, number: int, handled: bool, now: datetime) -> bool:
        """Oznacza prośbę jako załatwioną albo to cofa. Zwraca, czy prośba istnieje."""
        with self._transaction() as connection:
            # Drugie „Załatwione” nie zmienia czasu pierwszego.
            return bool(
                connection.execute(
                    "UPDATE contact_requests SET handled_at ="
                    " CASE WHEN %(handled)s THEN COALESCE(handled_at, %(now)s) END"
                    f" WHERE id = %(id)s AND {VISIBLE}",
                    {"id": number, "handled": handled, "now": now, "oldest": now - KEEP_FOR},
                ).rowcount
            )

    def delete_old(self, now: datetime) -> int:
        """Usuwa prośby starsze niż 7 dni, załatwione i niezałatwione. Zwraca ich liczbę."""
        with self._transaction() as connection:
            return connection.execute(
                f"DELETE FROM contact_requests WHERE NOT {VISIBLE}", {"oldest": now - KEEP_FOR}
            ).rowcount
