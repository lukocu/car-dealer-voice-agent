"""Zapis rozmowy dla pracownika: wypowiedzi, jazdy i prośby, zbierane w pamięci do końca."""

import asyncio
import logging
from collections.abc import Callable
from datetime import date, datetime
from uuid import UUID

from livekit.agents import AgentSession, ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage

from app.calendar_rules import TIMEZONE, TakenSlot
from app.contacts import ContactRequest
from app.conversations import BookedDrive, ConversationStore, ConversationsUnavailable, Message
from app.drives import Drive
from voice_agent.booking import Drives
from voice_agent.contact import Contacts

ROLES = {"user": "client", "assistant": "assistant"}
# Cała rozmowa ma 10 sekund na zamknięcie, a po tym czekaniu jest jeszcze zapis do bazy.
CLOSE_LIMIT_S = 5.0

logger = logging.getLogger(__name__)


class Transcript:
    def __init__(self, store: ConversationStore, clock: Callable[[], datetime]) -> None:
        self._store = store
        self._clock = clock
        self._started_at = clock()
        self._messages: list[Message] = []
        # Powtórzony zapis zwraca tę samą jazdę, więc liczy się jej numer.
        self._drives: dict[int, BookedDrive] = {}
        # Prośba jest już w bazie. Po rozmowie trzeba ją tylko z nią połączyć.
        self._contact_ids: set[int] = set()
        self._saved = False

    def attach(self, session: AgentSession) -> None:
        session.on("conversation_item_added", self.on_item)

    def on_item(self, event: ConversationItemAddedEvent) -> None:
        item = event.item
        if not isinstance(item, ChatMessage) or item.role not in ROLES:
            return
        text = (item.text_content or "").strip()
        if text:
            at = datetime.fromtimestamp(item.created_at, TIMEZONE)
            self._messages.append(Message(ROLES[item.role], text, at, item.interrupted))

    def add_drive(self, drive: Drive) -> None:
        self._drives[drive.id] = BookedDrive(
            drive.car_name, drive.starts_at, drive.client_name, drive.phone, drive.id
        )

    def add_contact(self, contact: ContactRequest) -> None:
        self._contact_ids.add(contact.id)

    async def finish(self, session: AgentSession) -> None:
        """Zapisuje rozmowę po jej końcu. Awaria bazy nie zatrzymuje zamykania."""
        ended_at = max(self._clock(), self._started_at)
        # Biblioteka zamyka sesję w tym samym czasie, a ostatnia wypowiedź dochodzi przy zamykaniu.
        closing = asyncio.create_task(session.aclose())
        await asyncio.wait([closing], timeout=CLOSE_LIMIT_S)
        if self._saved or not any(message.role == "client" for message in self._messages):
            return
        self._saved = True
        try:
            await asyncio.to_thread(
                self._store.save,
                *(self._started_at, ended_at, tuple(self._messages), tuple(self._drives.values())),
                tuple(self._contact_ids),
            )
        except ConversationsUnavailable:
            logger.error("Rozmowa nie trafiła do panelu, bo baza nie działa")


class RecordedDrives:
    """Jazdy w bazie, a każda zapisana trafia też do zapisu rozmowy."""

    def __init__(self, drives: Drives, transcript: Transcript) -> None:
        self._drives = drives
        self._transcript = transcript

    def taken(self, first: date, last: date) -> list[TakenSlot]:
        return self._drives.taken(first, last)

    def save(
        self, car_id: int, day: date, hour: int, client_name: str, phone: str, now: datetime
    ) -> Drive:
        drive = self._drives.save(car_id, day, hour, client_name, phone, now)
        self._transcript.add_drive(drive)
        return drive


class RecordedContacts:
    """Prośby w bazie, a każda zapisana łączy się potem z zapisem rozmowy."""

    def __init__(self, contacts: Contacts, transcript: Transcript) -> None:
        self._contacts = contacts
        self._transcript = transcript

    def save(
        self, key: UUID, client_name: str, phone: str, matter: str, now: datetime
    ) -> ContactRequest:
        contact = self._contacts.save(key, client_name, phone, matter, now)
        self._transcript.add_contact(contact)
        return contact
