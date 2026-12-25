import logging
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.staticfiles import StaticFiles

from app.session import create_session
from voice_agent.config import (
    PROJECT_ROOT,
    ConfigError,
    load_allowed_origins,
    load_livekit_settings,
)

WEB_DIR = PROJECT_ROOT / "web" / "dist"
PHOTOS_DIR = PROJECT_ROOT / "design" / "photos"

logger = logging.getLogger(__name__)

app = FastAPI(title="Car Dealer Voice Agent")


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


app.mount("/photos", StaticFiles(directory=PHOTOS_DIR))
# Folder powstaje dopiero po zbudowaniu strony. Musi być ostatni, bo obejmuje wszystkie adresy.
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True))
