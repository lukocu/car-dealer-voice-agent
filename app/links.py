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
MAX_LABEL = 60

# Pusty czas wyłączenia nie liczy się w LEAST.
VISIBLE = "LEAST(expires_at, disabled_at) > %(oldest)s"
SELECT_LINK = (
    "SELECT id, label, created_at, expires_at, disabled_at,"
    " (SELECT count(*) FROM conversation_entries"
    "  WHERE link_id = access_links.id AND counted_at IS NOT NULL) AS counted"
    " FROM access_links"
)

LinkState = Literal["active", "used_up", "expired", "disabled"]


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
                {"oldest": now - KEEP_FOR},
            ).fetchall()
        return [read_link(row, now) for row in rows]

    def find(self, code: str, now: datetime) -> AccessLink | None:
        """Link z tym kodem i jego obecny stan. Nieznany kod nic nie zwraca."""
        with self._transaction() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                f"{SELECT_LINK} WHERE code_hash = %(hash)s AND {VISIBLE}",
                {"hash": hash_token(code), "oldest": now - KEEP_FOR},
            ).fetchone()
        return read_link(row, now) if row else None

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
