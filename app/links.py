"""Linki dla klientów: 5 rozmów, 14 dni. Znikają 7 dni po wygaśnięciu lub wyłączeniu."""

import secrets
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.db import private_transaction
from app.staff import hash_token

MAX_CONVERSATIONS = 5
LINK_LIFETIME = timedelta(days=14)
KEEP_FOR = timedelta(days=7)
KEEP_TRIAL_FOR = timedelta(days=1)
# Dłużej niż token, bo agent dołącza dopiero po kliencie.
RESERVED_FOR = timedelta(minutes=4)
MAX_LABEL = 60

# Pusty czas wyłączenia nie liczy się w LEAST.
VISIBLE = "LEAST(expires_at, disabled_at) > %(oldest)s"
SELECT_LINK = (
    "SELECT id, label, created_at, expires_at, disabled_at,"
    " (SELECT count(*) FROM conversation_entries"
    "  WHERE link_id = access_links.id AND counted_at IS NOT NULL) AS counted,"
    " (SELECT count(*) FROM conversation_entries WHERE link_id = access_links.id"
    "  AND counted_at IS NULL AND reserved_until > %(now)s) AS reserved"
    " FROM access_links"
)

LinkState = Literal["active", "used_up", "expired", "disabled"]
EntryState = Literal["active", "invalid", "expired", "used_up", "busy"]


@dataclass(frozen=True)
class AccessLink:
    id: int
    # Podpis często zawiera imię klienta, więc nie widać go, gdy ktoś wypisze link w logu.
    label: str = field(repr=False)
    created_at: datetime
    expires_at: datetime
    state: LinkState
    remaining: int


@dataclass(frozen=True)
class NewLink(AccessLink):
    """Jedyne miejsce z kodem. Później nie da się go odczytać."""

    code: str = field(repr=False)


@dataclass(frozen=True)
class Entry:
    """To, co o linku może wiedzieć klient. Wyłączony link wygląda jak nieznany."""

    state: EntryState
    remaining: int


class AccessLinksUnavailable(Exception):
    """Baza nie odpowiada."""


class InvalidLabel(ValueError):
    """Podpis jest pusty albo za długi."""


class LinkStore:
    """Linki w bazie. Korzysta z otwartej puli, np. `offer.pool`."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def _transaction(self) -> AbstractContextManager[psycopg.Connection]:
        return private_transaction(self._pool, "Baza linków", AccessLinksUnavailable)

    def create(self, label: str, now: datetime) -> NewLink:
        label = clean_label(label)
        code = secrets.token_urlsafe(16)
        expires_at = now + LINK_LIFETIME
        with self._transaction() as connection:
            (number,) = connection.execute(
                "INSERT INTO access_links (label, code_hash, created_at, expires_at)"
                " VALUES (%s, %s, %s, %s) RETURNING id",
                [label, hash_token(code), now, expires_at],
            ).fetchone()
        return NewLink(number, label, now, expires_at, "active", MAX_CONVERSATIONS, code)

    def list(self, now: datetime) -> list[AccessLink]:
        """Od najnowszego. Stare linki pomija, nawet gdy jeszcze są w bazie."""
        with self._transaction() as connection, connection.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(
                f"{SELECT_LINK} WHERE {VISIBLE} ORDER BY created_at DESC, id DESC",
                {"now": now, "oldest": now - KEEP_FOR},
            ).fetchall()
        return [read_link(row, now) for row in rows]

    def check(self, code: str, now: datetime) -> Entry:
        """Mówi, czy kod pozwala teraz zacząć rozmowę. Nie zajmuje miejsca."""
        with self._transaction() as connection:
            return read_entry(find_link(connection, code, now), now)

    def reserve(self, code: str, room: str, now: datetime) -> Entry:
        """Zajmuje miejsce na rozmowę, ale tylko przy stanie „active”."""
        with self._transaction() as connection:
            # Blokada musi być osobnym zapytaniem. Dopiero następne widzi miejsca zajęte
            # przez start, na który ta blokada czekała.
            connection.execute(
                "SELECT 1 FROM access_links WHERE code_hash = %s FOR UPDATE", [hash_token(code)]
            )
            row = find_link(connection, code, now)
            entry = read_entry(row, now)
            if row and entry.state == "active":
                insert_entry(connection, room, row["id"], now)
        return entry

    def reserve_trial(self, room: str, now: datetime) -> None:
        """Miejsce na rozmowę próbną pracownika. Nie zużywa żadnego linku."""
        with self._transaction() as connection:
            insert_entry(connection, room, None, now)

    def claim(self, room: str, now: datetime) -> bool:
        """Zalicza rozmowę dokładnie raz. Bez ważnej rezerwacji rozmowy nie wolno zacząć."""
        with self._transaction() as connection:
            return bool(
                connection.execute(
                    "UPDATE conversation_entries SET counted_at = %(now)s"
                    " WHERE room = %(room)s AND counted_at IS NULL AND reserved_until > %(now)s"
                    " AND NOT EXISTS (SELECT 1 FROM access_links"
                    "  WHERE id = link_id AND disabled_at IS NOT NULL)",
                    {"room": room, "now": now},
                ).rowcount
            )

    def disable(self, number: int, now: datetime) -> bool:
        """Wyłącza link na stałe. Zwraca, czy link istnieje."""
        with self._transaction() as connection:
            # Drugie wyłączenie nie zmienia czasu pierwszego.
            return bool(
                connection.execute(
                    "UPDATE access_links SET disabled_at = COALESCE(disabled_at, %(now)s)"
                    f" WHERE id = %(id)s AND {VISIBLE}",
                    {"id": number, "now": now, "oldest": now - KEEP_FOR},
                ).rowcount
            )

    def delete_old(self, now: datetime) -> None:
        """Usuwa stare linki razem z ich rozmowami i miejsca po rozmowach próbnych."""
        with self._transaction() as connection:
            connection.execute(
                f"DELETE FROM access_links WHERE NOT ({VISIBLE})", {"oldest": now - KEEP_FOR}
            )
            connection.execute(
                "DELETE FROM conversation_entries WHERE link_id IS NULL AND reserved_until <= %s",
                [now - KEEP_TRIAL_FOR],
            )


def clean_label(label: str) -> str:
    """Jeden wiersz bez niewidocznych znaków, które mogły trafić tu z wklejonym tekstem."""
    line = " ".join(label.split())
    line = "".join(letter for letter in line if letter.isprintable()).strip()
    if not 1 <= len(line) <= MAX_LABEL:
        raise InvalidLabel
    return line


def find_link(connection: psycopg.Connection, code: str, now: datetime) -> dict[str, Any] | None:
    with connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            f"{SELECT_LINK} WHERE code_hash = %(hash)s AND {VISIBLE}",
            {"hash": hash_token(code), "now": now, "oldest": now - KEEP_FOR},
        ).fetchone()


def insert_entry(
    connection: psycopg.Connection, room: str, link: int | None, now: datetime
) -> None:
    connection.execute(
        "INSERT INTO conversation_entries (room, link_id, reserved_until) VALUES (%s, %s, %s)",
        [room, link, now + RESERVED_FOR],
    )


def read_entry(row: dict[str, Any] | None, now: datetime) -> Entry:
    if row is None:
        return Entry("invalid", 0)
    link = read_link(row, now)
    if link.state == "disabled":
        return Entry("invalid", 0)
    if link.state == "active" and row["reserved"] >= link.remaining:
        return Entry("busy", link.remaining)
    return Entry(link.state, link.remaining)


def read_link(row: dict[str, Any], now: datetime) -> AccessLink:
    remaining = max(0, MAX_CONVERSATIONS - row["counted"])
    state: LinkState = "active"
    if row["disabled_at"] is not None:
        state = "disabled"
    elif row["expires_at"] <= now:
        state = "expired"
    elif remaining == 0:
        state = "used_up"
    return AccessLink(
        row["id"], row["label"], row["created_at"], row["expires_at"], state, remaining
    )
