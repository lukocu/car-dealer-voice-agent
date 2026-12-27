import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from psycopg_pool import ConnectionPool

from app.calendar_rules import TIMEZONE
from app.calendar_sync import SyncHealth, sync_calendar
from app.cars import create_pool
from app.cleanup import clean_up
from app.rater import rate_conversations
from app.session import create_session
from app.staff_api import login_router, router
from voice_agent.config import (
    PROJECT_ROOT,
    SESSIONS_DIR,
    ConfigError,
    calendar_enabled,
    load_allowed_origins,
    load_database_url,
    load_livekit_settings,
    ratings_enabled,
)

WEB_DIR = PROJECT_ROOT / "web" / "dist"
PHOTOS_DIR = PROJECT_ROOT / "design" / "photos"
CLEAN_EVERY_S = 24 * 3600

logger = logging.getLogger(__name__)


def clean_old_data() -> None:
    try:
        url = load_database_url()
    except ConfigError as error:
        logger.error("Ustawienia: %s", error)
        return
    with create_pool(url) as pool:
        clean_up(pool, SESSIONS_DIR)


def open_pool() -> ConnectionPool | None:
    """Połączenia dla panelu. Bez ustawień bazy reszta strony działa dalej."""
    try:
        pool = create_pool(load_database_url())
    except ConfigError as error:
        logger.error("Ustawienia: %s", error)
        return None
    pool.open()
    return pool


async def clean_every_day() -> None:
    while True:
        await asyncio.to_thread(clean_old_data)
        await asyncio.sleep(CLEAN_EVERY_S)


@asynccontextmanager
async def lifespan(server: FastAPI) -> AsyncIterator[None]:
    """Dane znikają na czas także wtedy, gdy nikt nie rozmawia. Strona nie czeka na bazę."""
    server.state.pool = pool = open_pool()
    server.state.calendar = None
    tasks = [asyncio.create_task(clean_every_day())]
    if pool and ratings_enabled():
        tasks.append(asyncio.create_task(rate_conversations(pool)))
    if pool and calendar_enabled():
        server.state.calendar = SyncHealth(datetime.now(TIMEZONE))
        tasks.append(asyncio.create_task(sync_calendar(pool, server.state.calendar)))
    yield
    for task in tasks:
        task.cancel()
    for task in tasks:
        with suppress(asyncio.CancelledError):
            await task
    if pool:
        await asyncio.to_thread(pool.close)


app = FastAPI(title="Car Dealer Voice Agent", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/session")
def start_session(
    response: Response, origin: Annotated[str | None, Header()] = None
) -> dict[str, str]:
    """Tylko nasza strona może zacząć rozmowę, bo każda kosztuje."""
    if origin not in load_allowed_origins():
        raise HTTPException(403, "Niedozwolona strona")
    try:
        settings = load_livekit_settings()
    except ConfigError as error:
        # Komunikat podaje nazwy pól, nigdy wartości. Strona dostaje sam kod.
        logger.error("Ustawienia: %s", error)
        raise HTTPException(503, "Rozmowa jest teraz niedostępna") from None
    response.headers["Cache-Control"] = "no-store"
    return create_session(settings)


app.include_router(login_router)
app.include_router(router)
app.mount("/photos", StaticFiles(directory=PHOTOS_DIR))
# Folder powstaje dopiero po zbudowaniu strony. Musi być ostatni, bo obejmuje wszystkie adresy.
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True))
