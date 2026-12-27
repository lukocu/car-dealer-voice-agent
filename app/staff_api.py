"""Adresy panelu pracownika. Poza logowaniem każdy wymaga sesji."""

import asyncio
import logging
from collections.abc import Callable, Coroutine
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Body, Cookie, Depends, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from psycopg_pool import ConnectionPool

from app.calendar_rules import TIMEZONE
from app.calendar_sync import CalendarStatus, LinksUnavailable, read_status
from app.contacts import ContactRequest, ContactRow, ContactStore, ContactsUnavailable
from app.conversations import (
    Conversation,
    ConversationRow,
    ConversationStore,
    ConversationsUnavailable,
)
from app.links import AccessLink, AccessLinksUnavailable, InvalidLabel, LinkStore, NewLink
from app.session import create_session, new_room
from app.staff import (
    SESSION_LIFETIME,
    FailedLogins,
    PinNotSet,
    StaffStore,
    StaffUnavailable,
)
from voice_agent.config import (
    ConfigError,
    LiveKitSettings,
    load_allowed_origins,
    load_livekit_settings,
)

PREFIX = "/api/staff"
COOKIE = "staff_session"
# Wystarcza na PIN i na kod z linku.
MAX_SECRET_BYTES = 4096
NO_CONTACT = "Nie ma takiej prośby"
DATABASE_FAILURES = (
    StaffUnavailable,
    ConversationsUnavailable,
    ContactsUnavailable,
    LinksUnavailable,
    AccessLinksUnavailable,
)

logger = logging.getLogger(__name__)


class PrivateRoute(APIRoute):
    """Przeglądarka nie zapamiętuje odpowiedzi, a błędy nie powtarzają wysłanych danych."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def run(request: Request) -> Response:
            try:
                response = await handle(request)
            except (RequestValidationError, InvalidLabel):
                response = problem(422, "Niepoprawne dane")
            except DATABASE_FAILURES:
                response = problem(503, "Baza chwilowo nie działa")
            except HTTPException as error:
                response = problem(error.status_code, error.detail)
            response.headers["Cache-Control"] = "no-store"
            return response

        return run


def problem(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status)


def clock() -> datetime:
    return datetime.now(TIMEZONE)


def get_pool(request: Request) -> ConnectionPool:
    """Pulę otwiera start serwera. Bez ustawień bazy jej nie ma."""
    pool = getattr(request.app.state, "pool", None)
    if pool is None:
        raise HTTPException(503, "Baza chwilowo nie działa")
    return pool


Pool = Annotated[ConnectionPool, Depends(get_pool)]


def get_livekit() -> LiveKitSettings:
    try:
        return load_livekit_settings()
    except ConfigError as error:
        # Komunikat podaje nazwy pól, nigdy wartości. Strona dostaje sam kod.
        logger.error("Ustawienia: %s", error)
        raise HTTPException(503, "Rozmowa jest teraz niedostępna") from None


LiveKit = Annotated[LiveKitSettings, Depends(get_livekit)]


def require_our_page(origin: Annotated[str | None, Header()] = None) -> None:
    if origin not in load_allowed_origins():
        raise HTTPException(403, "Niedozwolona strona")


def require_session(pool: Pool, token: Annotated[str | None, Cookie(alias=COOKIE)] = None) -> str:
    if not token or not StaffStore(pool).is_logged_in(token, clock()):
        raise HTTPException(401, "Zaloguj się")
    return token


Token = Annotated[str, Depends(require_session)]


class LoginDesk:
    """Skróty liczą się po jednym, bo każdy zajmuje ponad 100 MB pamięci."""

    def __init__(self) -> None:
        self.failed = FailedLogins()
        self.turn = asyncio.Lock()


desk = LoginDesk()

login_router = APIRouter(prefix=PREFIX, route_class=PrivateRoute)
# Nowy adres panelu dodawaj tutaj, wtedy sam wymaga sesji.
router = APIRouter(prefix=PREFIX, route_class=PrivateRoute, dependencies=[Depends(require_session)])


@login_router.post(
    "/login",
    status_code=204,
    dependencies=[Depends(require_our_page)],
    max_body_size=MAX_SECRET_BYTES,
)
async def log_in(
    request: Request,
    response: Response,
    pool: Pool,
    pin: Annotated[str, Body(embed=True)],
) -> None:
    address = request.client.host if request.client else ""
    async with desk.turn:
        now = clock()
        if desk.failed.is_blocked(address, now):
            raise HTTPException(429, "Za dużo prób. Spróbuj za 15 minut")
        try:
            token = await asyncio.to_thread(StaffStore(pool).log_in, pin, now)
        except PinNotSet:
            raise HTTPException(503, "Panel nie ma jeszcze PIN-u") from None
        if token is None:
            desk.failed.add(address, now)
            raise HTTPException(401, "Zły PIN")
        desk.failed.forget(address)
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path=PREFIX,
        httponly=True,
        samesite="strict",
        # Na zwykłym http część przeglądarek odrzuciłaby takie ciasteczko.
        secure=request.url.scheme == "https",
    )


@router.post("/logout", status_code=204, dependencies=[Depends(require_our_page)])
def log_out(response: Response, pool: Pool, token: Token) -> None:
    StaffStore(pool).log_out(token)
    response.delete_cookie(COOKIE, path=PREFIX, httponly=True, samesite="strict")


@router.get("/conversations")
def list_conversations(pool: Pool) -> list[ConversationRow]:
    return ConversationStore(pool).list(clock())


@router.get("/conversations/{number}")
def read_conversation(pool: Pool, number: int) -> Conversation:
    conversation = ConversationStore(pool).get(number, clock())
    if conversation is None:
        raise HTTPException(404, "Nie ma takiej rozmowy")
    return conversation


@router.get("/calendar")
def read_calendar(request: Request, pool: Pool) -> CalendarStatus:
    # Bez włączonego kalendarza start serwera niczego tu nie wpisuje.
    return read_status(pool, getattr(request.app.state, "calendar", None), clock())


@router.get("/contacts")
def list_contacts(pool: Pool) -> list[ContactRow]:
    return ContactStore(pool).waiting(clock())


@router.get("/contacts/{number}")
def read_contact(pool: Pool, number: int) -> ContactRequest:
    contact = ContactStore(pool).get(number, clock())
    if contact is None:
        raise HTTPException(404, NO_CONTACT)
    return contact


@router.put("/contacts/{number}/handled", status_code=204, dependencies=[Depends(require_our_page)])
def set_contact_handled(
    pool: Pool, number: int, handled: Annotated[bool, Body(embed=True, strict=True)]
) -> None:
    if not ContactStore(pool).set_handled(number, handled, clock()):
        raise HTTPException(404, NO_CONTACT)


@router.get("/links")
def list_links(pool: Pool) -> list[AccessLink]:
    return LinkStore(pool).list(clock())


@router.post("/links", status_code=201, dependencies=[Depends(require_our_page)])
def create_link(pool: Pool, label: Annotated[str, Body(embed=True)]) -> NewLink:
    """Jedyna odpowiedź z kodem."""
    return LinkStore(pool).create(label, clock())


@router.put("/links/{number}/disabled", status_code=204, dependencies=[Depends(require_our_page)])
def disable_link(pool: Pool, number: int) -> None:
    if not LinkStore(pool).disable(number, clock()):
        raise HTTPException(404, "Nie ma takiego linku")


@router.get("/session", status_code=204)
def check_session() -> None:
    """Strona rozmowy próbnej pyta, czy trzeba się zalogować. Sprawdza to już `router`."""


@router.post("/session", dependencies=[Depends(require_our_page)])
def start_trial(pool: Pool, settings: LiveKit) -> dict[str, str]:
    """Rozmowa próbna pracownika. Nie zużywa żadnego linku."""
    room = new_room()
    LinkStore(pool).reserve_trial(room, clock())
    return create_session(settings, room)
