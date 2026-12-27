"""Ocenianie zakończonych rozmów w tle. Działa w serwerze panelu, bez udziału agenta głosowego."""

import asyncio
import logging
from datetime import datetime
from typing import TYPE_CHECKING

from psycopg_pool import ConnectionPool

from app.calendar_rules import TIMEZONE
from app.conversations import ConversationStore, ConversationsUnavailable
from voice_agent.config import ConfigError, load_settings

if TYPE_CHECKING:
    from livekit.agents import llm

CHECK_EVERY_S = 10
# Awaria Google lub bazy zwykle dotyczy wszystkich rozmów, więc następna poczeka.
PAUSE_AFTER_FAILURE_S = 60

logger = logging.getLogger(__name__)


async def rate_conversations(pool: ConnectionPool) -> None:
    """Działa do zamknięcia serwera. Bez ustawień Google wyłącza tylko ocenianie."""
    try:
        settings = load_settings()
        # Biblioteki AI ładują się kilka sekund, a potrzebuje ich tylko ocenianie.
        from livekit.agents import utils

        from voice_agent.private_logs import hide_client_data
        from voice_agent.services import build_llm

        hide_client_data()
        show_usage()
        async with utils.http_context.open(), build_llm(settings) as model:
            await keep_rating(ConversationStore(pool), model)
    except ConfigError as error:
        logger.error("Ocenianie rozmów wyłączone. Ustawienia: %s", error)
    except Exception as error:
        logger.error("Ocenianie rozmów wyłączone: %s", type(error).__name__)


def show_usage() -> None:
    """Serwer domyślnie pomija zwykłe wpisy, więc nie byłoby widać zużycia AI."""
    logger.setLevel(logging.INFO)
    if not logger.hasHandlers():
        logger.addHandler(logging.StreamHandler())


async def keep_rating(store: ConversationStore, model: "llm.LLM") -> None:
    while True:
        try:
            pause = await rate_next(store, model)
        except ConversationsUnavailable:
            pause = PAUSE_AFTER_FAILURE_S
        except Exception as error:
            # Treść błędu może cytować rozmowę.
            logger.error("Ocenianie rozmów: %s", type(error).__name__)
            pause = PAUSE_AFTER_FAILURE_S
        await asyncio.sleep(pause)


async def rate_next(store: ConversationStore, model: "llm.LLM") -> float:
    """Ocenia jedną rozmowę. Zwraca liczbę sekund do następnej."""
    from app.rating_model import AnswerRejected, RatingFailed, rate

    conversation = await asyncio.to_thread(store.claim_unrated, datetime.now(TIMEZONE))
    if conversation is None:
        return CHECK_EVERY_S
    try:
        rating, usage = await rate(model, conversation)
    except RatingFailed as error:
        logger.warning("Rozmowa %s bez oceny: %s", conversation.id, error)
        return 0 if isinstance(error, AnswerRejected) else PAUSE_AFTER_FAILURE_S
    await asyncio.to_thread(store.save_rating, conversation.id, rating, datetime.now(TIMEZONE))
    logger.info(
        "Rozmowa %s oceniona, tokeny: %s + %s",
        conversation.id,
        usage.input_tokens,
        usage.output_tokens,
    )
    return 0
