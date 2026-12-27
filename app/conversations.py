"""Zakończone rozmowy w bazie. Znikają po 7 dniach, a zmyślone przykłady zostają."""

import re
from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

import psycopg
from psycopg.rows import class_row, dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.contacts import CONTACT_FIELDS, ContactRequest
from app.contacts import VISIBLE as CONTACT_VISIBLE
from app.db import private_transaction
from app.rating import Rating, RatingLabel, drive_rating

KEEP_FOR = timedelta(days=7)
FIRST_WORDS_LENGTH = 160
HIDDEN_NUMBER = "[numer]"
# Odstępy między próbami oceny. Po ostatniej, piątej próbie nie ma następnej.
RETRY_AFTER = (timedelta(minutes=2), timedelta(minutes=10), timedelta(hours=1), timedelta(hours=12))
RATING_FIELDS = "level, basis, reason, reason_detail"

# Dziewięć cyfr z odstępami lub kreskami albo trzy trójki po przecinku, także z „+48”.
# Kolejna trójka oznacza dwie kwoty obok siebie, np. „100 000, 120 000”, a nie telefon.
PHONE = re.compile(
    r"(?<!\d)(?:\+?48[\s–-]*)?"
    r"(?:[1-9](?:[\s–-]*\d){8}|[1-9]\d{2}[\s.,–-]+\d{3}[\s.,–-]+\d{3})"
    r"(?!\d|\s\d{3}(?!\d))"
)
# Mówi, co stało się z jazdą po rozmowie, np. w kalendarzu pracownika.
DriveState = Literal["booked", "moved", "cancelled"]
VISIBLE = "(is_example OR ended_at >= %(oldest)s)"


@dataclass(frozen=True)
class Message:
    role: Literal["client", "assistant"]
    # Treści i danych klienta nie widać, gdy ktoś wypisze rozmowę w logu.
    text: str = field(repr=False)
    at: datetime
    interrupted: bool = False


@dataclass(frozen=True)
class BookedDrive:
    car_name: str
    starts_at: datetime
    client_name: str = field(repr=False)
    phone: str = field(repr=False)
    # Starsze rozmowy i przykłady nie mają numeru jazdy, więc ich stan się nie zmienia.
    id: int | None = None
    # Wynika z bazy przy odczycie i nie jest zapisywany.
    state: DriveState = "booked"


@dataclass(frozen=True)
class Conversation:
    id: int
    started_at: datetime
    ended_at: datetime
    messages: tuple[Message, ...]
    drives: tuple[BookedDrive, ...]
    contacts: tuple[ContactRequest, ...]
    is_example: bool
    # Puste, dopóki rozmowa nie jest oceniona.
    rating: Rating | None = None


@dataclass(frozen=True)
class ExampleContact:
    client_name: str
    phone: str
    matter: str
    created_at: datetime


@dataclass(frozen=True)
class Example:
    """Zmyślona rozmowa na pokaz."""

    started_at: datetime
    ended_at: datetime
    messages: tuple[Message, ...]
    drives: tuple[BookedDrive, ...] = ()
    contact: ExampleContact | None = None
    rating: Rating | None = None


@dataclass(frozen=True)
class DriveTerm:
    car_name: str
    starts_at: datetime
    state: DriveState = "booked"


@dataclass(frozen=True)
class ConversationRow:
    """Rozmowa na liście: bez imienia, telefonu i pełnej treści."""

    id: int
    started_at: datetime
    ended_at: datetime
    first_words: str = field(repr=False)
    drives: tuple[DriveTerm, ...]
    has_contact: bool
    is_example: bool
    rating: RatingLabel | None


class ConversationsUnavailable(Exception):
    """Baza nie odpowiada. To nie znaczy, że nie ma rozmów."""


class ConversationStore:
    """Rozmowy w bazie. Korzysta z otwartej puli, np. `offer.pool`."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def _transaction(self) -> AbstractContextManager[psycopg.Connection]:
        return private_transaction(self._pool, "Baza rozmów", ConversationsUnavailable)

    def save(
        self,
        started_at: datetime,
        ended_at: datetime,
        messages: Sequence[Message],
        drives: Sequence[BookedDrive] = (),
        contact_ids: Sequence[int] = (),
    ) -> int:
        """Zapisuje całą rozmowę naraz, łączy z nią prośby o kontakt i zwraca jej numer."""
        with self._transaction() as connection:
            (number,) = connection.execute(
                "INSERT INTO conversations (started_at, ended_at, messages, drives)"
                " VALUES (%s, %s, %s, %s) RETURNING id",
                [started_at, ended_at, to_json(messages), to_json(drives)],
            ).fetchone()
            if contact_ids:
                connection.execute(
                    "UPDATE contact_requests SET conversation_id = %s WHERE id = ANY(%s)",
                    [number, list(contact_ids)],
                )
            return number

    def replace_examples(self, examples: Sequence[Example]) -> None:
        """Wymienia cały zestaw naraz. Prawdziwych rozmów nie dotyka."""
        with self._transaction() as connection:
            connection.execute("DELETE FROM contact_requests WHERE is_example")
            connection.execute("DELETE FROM conversations WHERE is_example")
            for one in examples:
                (number,) = connection.execute(
                    "INSERT INTO conversations (started_at, ended_at, messages, drives, is_example)"
                    " VALUES (%s, %s, %s, %s, true) RETURNING id",
                    [one.started_at, one.ended_at, to_json(one.messages), to_json(one.drives)],
                ).fetchone()
                if one.contact:
                    connection.execute(
                        "INSERT INTO contact_requests (request_key, client_name, phone, matter,"
                        " created_at, conversation_id, is_example)"
                        " VALUES (gen_random_uuid(), %(client_name)s, %(phone)s, %(matter)s,"
                        " %(created_at)s, %(conversation_id)s, true)",
                        vars(one.contact) | {"conversation_id": number},
                    )
                if one.rating:
                    connection.execute(
                        "INSERT INTO conversation_ratings"
                        f" (conversation_id, attempts, rated_at, {RATING_FIELDS})"
                        " VALUES (%(id)s, 1, %(rated_at)s, %(level)s, %(basis)s, %(reason)s,"
                        " %(reason_detail)s)",
                        vars(one.rating) | {"id": number, "rated_at": one.ended_at},
                    )

    def list(self, now: datetime) -> list[ConversationRow]:
        """Od ostatnio zakończonej. Starsze niż 7 dni pomija, nawet gdy jeszcze są w bazie."""
        with self._transaction() as connection, connection.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(
                "SELECT id, started_at, ended_at, is_example, drives, jsonb_path_query_first("
                """messages, '$[*] ? (@.role == "client").text') #>> '{}' AS first_words,"""
                " EXISTS (SELECT 1 FROM contact_requests"
                f" WHERE conversation_id = conversations.id AND {CONTACT_VISIBLE}) AS has_contact,"
                f" {RATING_FIELDS} FROM conversations"
                " LEFT JOIN conversation_ratings ON conversation_id = conversations.id"
                f" WHERE {VISIBLE} ORDER BY ended_at DESC, id DESC",
                {"oldest": now - KEEP_FOR},
            ).fetchall()
            add_current_state(connection, [drive for row in rows for drive in row["drives"]])
        found = []
        for row in rows:
            drives = tuple(
                DriveTerm(drive["car_name"], drive["starts_at"], drive["state"])
                for drive in row["drives"]
            )
            words = first_words(row["first_words"] or "")
            rating = take_rating(row, drives)
            label = RatingLabel(rating.level, rating.reason) if rating else None
            changed = {"first_words": words, "drives": drives, "rating": label}
            found.append(ConversationRow(**row | changed))
        return found

    def get(self, number: int, now: datetime) -> Conversation | None:
        with self._transaction() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                "SELECT id, started_at, ended_at, messages, drives, is_example,"
                f" {RATING_FIELDS} FROM conversations"
                " LEFT JOIN conversation_ratings ON conversation_id = conversations.id"
                f" WHERE id = %(id)s AND {VISIBLE}",
                {"id": number, "oldest": now - KEEP_FOR},
            ).fetchone()
            if row is None:
                return None
            add_current_state(connection, row["drives"])
            cursor.row_factory = class_row(ContactRequest)
            contacts = cursor.execute(
                f"SELECT {CONTACT_FIELDS} FROM contact_requests"
                f" WHERE conversation_id = %(id)s AND {CONTACT_VISIBLE} ORDER BY id",
                {"id": number, "oldest": now - KEEP_FOR},
            ).fetchall()
        messages = tuple(Message(**from_json(message, "at")) for message in row["messages"])
        drives = tuple(BookedDrive(**drive) for drive in row["drives"])
        rating = take_rating(row, drives)
        changed = {"messages": messages, "drives": drives, "contacts": tuple(contacts)}
        return Conversation(**row | changed | {"rating": rating})

    def claim_unrated(self, now: datetime) -> Conversation | None:
        """Rezerwuje najnowszą rozmowę do oceny i od razu ustala czas następnej próby.

        Dzięki temu dwa serwery nie ocenią jej naraz, a po nagłym wyłączeniu próba się powtórzy.
        """
        with self._transaction() as connection:
            claimed = connection.execute(
                "INSERT INTO conversation_ratings AS rating"
                " (conversation_id, attempts, next_try_at)"
                " SELECT id, 1, %(now)s + (%(waits)s::interval[])[1] FROM conversations"
                " LEFT JOIN conversation_ratings AS earlier ON conversation_id = id"
                " WHERE NOT is_example AND ended_at >= %(oldest)s AND drives = '[]'"
                " AND (conversation_id IS NULL OR level IS NULL AND next_try_at <= %(now)s)"
                " ORDER BY ended_at DESC, id DESC LIMIT 1"
                " ON CONFLICT (conversation_id) DO UPDATE SET attempts = rating.attempts + 1,"
                " next_try_at = %(now)s + (%(waits)s::interval[])[rating.attempts + 1]"
                # Drugi serwer mógł zarezerwować ją przed chwilą.
                " WHERE rating.level IS NULL AND rating.next_try_at <= %(now)s"
                " RETURNING conversation_id",
                {"now": now, "oldest": now - KEEP_FOR, "waits": list(RETRY_AFTER)},
            ).fetchone()
        return self.get(claimed[0], now) if claimed else None

    def save_rating(self, number: int, rating: Rating, now: datetime) -> None:
        """Zapisuje pierwszą ocenę. Gdy rozmowa już zniknęła, nic nie powstaje."""
        with self._transaction() as connection:
            connection.execute(
                "UPDATE conversation_ratings SET level = %(level)s, basis = %(basis)s,"
                " reason = %(reason)s, reason_detail = %(reason_detail)s, rated_at = %(now)s"
                " WHERE conversation_id = %(id)s AND level IS NULL",
                vars(rating) | {"id": number, "now": now},
            )

    def delete_old(self, now: datetime) -> int:
        """Usuwa rozmowy, od których końca minęło ponad 7 dni. Zwraca ich liczbę."""
        with self._transaction() as connection:
            return connection.execute(
                f"DELETE FROM conversations WHERE NOT {VISIBLE}", {"oldest": now - KEEP_FOR}
            ).rowcount


def take_rating(row: dict[str, Any], drives: Sequence[BookedDrive | DriveTerm]) -> Rating | None:
    """Wyjmuje z wiersza pola oceny. Umówiona jazda jest ważniejsza od oceny AI."""
    fields = [row.pop(name) for name in RATING_FIELDS.split(", ")]
    if not fields[0]:
        return drive_rating(drives)
    return drive_rating(drives) or Rating(*fields, by_ai=not row["is_example"])


def add_current_state(connection: psycopg.Connection, drives: Sequence[dict[str, Any]]) -> None:
    """Uzupełnia kopie jazd o aktualny termin i stan.

    Jazda jest w bazie dłużej niż rozmowa, więc jej brak oznacza odwołanie.
    """
    numbers = [drive["id"] for drive in drives if drive.get("id")]
    terms = dict(
        connection.execute(
            "SELECT id, starts_at FROM trial_drives WHERE id = ANY(%s)", [numbers]
        ).fetchall()
    )
    for drive in drives:
        booked_at = datetime.fromisoformat(drive["starts_at"])
        # Bez numeru nie wiadomo, która to jazda, więc zostaje termin z rozmowy.
        known = drive.get("id") is None or drive["id"] in terms
        drive["starts_at"] = terms.get(drive.get("id"), booked_at)
        drive["state"] = "cancelled"
        if known:
            drive["state"] = "booked" if drive["starts_at"] == booked_at else "moved"


def to_json(items: Sequence[Message | BookedDrive]) -> Jsonb:
    return Jsonb(
        [
            {
                name: value.isoformat() if isinstance(value, datetime) else value
                for name, value in vars(item).items()
                if name != "state"
            }
            for item in items
        ]
    )


def from_json(item: dict[str, Any], time_name: str) -> dict[str, Any]:
    return item | {time_name: datetime.fromisoformat(item[time_name])}


def first_words(text: str) -> str:
    """Początek rozmowy na listę. Numer telefonu widać dopiero po otwarciu rozmowy."""
    hidden = PHONE.sub(HIDDEN_NUMBER, text)
    if len(hidden) <= FIRST_WORDS_LENGTH:
        return hidden
    return hidden[:FIRST_WORDS_LENGTH].rstrip() + "…"
