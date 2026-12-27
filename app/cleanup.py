"""Usuwanie danych klientów po 7 dniach: rozmów, jazd, próśb o kontakt i linków.

Usuwa też wygasłe sesje panelu.
"""

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from psycopg_pool import ConnectionPool

from app.calendar_rules import TIMEZONE
from app.contacts import ContactStore, ContactsUnavailable
from app.conversations import ConversationStore, ConversationsUnavailable
from app.drives import DriveStore, DrivesUnavailable
from app.links import AccessLinksUnavailable, LinkStore
from app.staff import StaffStore, StaffUnavailable

TEXT_DAYS = 7
# Pola, z których można odczytać treść rozmowy.
TEXT_FIELDS = ("text", "calls")

logger = logging.getLogger(__name__)


def clean_up(pool: ConnectionPool, sessions_dir: Path) -> None:
    """Awaria bazy lub pliku trafia do logu i nie zatrzymuje strony ani rozmowy."""
    try:
        forget_old_texts(sessions_dir)
    except OSError as error:
        logger.error("Usuwanie tekstów rozmów: %s", type(error).__name__)
    now = datetime.now(TIMEZONE)
    try:
        ConversationStore(pool).delete_old(now)
    except ConversationsUnavailable:
        logger.error("Stare rozmowy nie zostały usunięte, następna próba później")
    try:
        DriveStore(pool).delete_old(now)
    except DrivesUnavailable:
        logger.error("Stare jazdy nie zostały usunięte, następna próba później")
    try:
        ContactStore(pool).delete_old(now)
    except ContactsUnavailable:
        logger.error("Stare prośby o kontakt nie zostały usunięte, następna próba później")
    try:
        LinkStore(pool).delete_old(now)
    except AccessLinksUnavailable:
        logger.error("Stare linki nie zostały usunięte, następna próba później")
    try:
        StaffStore(pool).delete_expired(now)
    except StaffUnavailable:
        logger.error("Wygasłe sesje nie zostały usunięte, następna próba później")


def forget_old_texts(folder: Path) -> None:
    """Usuwa treść rozmów starszych niż 7 dni. Czasy zostają do porównań."""
    limit = time.time() - TEXT_DAYS * 24 * 3600
    for path in folder.glob("*.jsonl"):
        if path.stat().st_mtime > limit:
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        rows = [row for line in lines if (row := read_row(line)) is not None]
        if len(rows) < len(lines) or any(name in row for row in rows for name in TEXT_FIELDS):
            kept = [{k: v for k, v in row.items() if k not in TEXT_FIELDS} for row in rows]
            text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in kept)
            path.write_text(text, encoding="utf-8")


def read_row(line: str) -> dict | None:
    """Wiersz urwany przy awarii też może zawierać treść, więc nie zostaje w pliku."""
    try:
        row = json.loads(line)
    except ValueError:
        return None
    return row if isinstance(row, dict) else None
