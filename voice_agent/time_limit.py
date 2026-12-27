"""Rozmowa trwa najwyżej 15 minut, żeby jedna niezamknięta nie zużyła budżetu."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from livekit.agents import AgentSession

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Times:
    """Sekundy od powitania, a niżej długości czekania."""

    warning: float = 14 * 60
    end: float = 15 * 60
    # Najpóźniej wtedy rozmowa się kończy, nawet gdy głos się zawiesił.
    last: float = 15 * 60 + 30
    # Tyle najwyżej zapowiedź czeka na ciszę.
    silence_limit: float = 20
    # Krótsza cisza bywa przerwą w zdaniu albo chwilą przed odpowiedzią agenta.
    silence: float = 1.5
    # Głos dochodzi do klienta trochę później, niż wysyła go agent.
    sound_delay: float = 0.5
    page_limit: float = 2


TIMES = Times()


class Speaker(Protocol):
    def warn_about_end(self, must_be_heard: bool) -> None: ...

    async def say_goodbye(self) -> None: ...


def limit_time(
    session: AgentSession,
    agent: Speaker,
    tell_page: Callable[[], Awaitable[None]],
    force_end: Callable[[], Awaitable[None]],
    times: Times | None = None,
) -> asyncio.Task[None]:
    """Uprzedza, żegna się i kończy rozmowę. Wcześniejszy koniec sesji wyłącza zegar."""
    clock = asyncio.create_task(_run(session, agent, tell_page, force_end, times or TIMES))
    session.on("close", lambda _: clock.cancel())
    return clock


async def _run(
    session: AgentSession,
    agent: Speaker,
    tell_page: Callable[[], Awaitable[None]],
    force_end: Callable[[], Awaitable[None]],
    times: Times,
) -> None:
    start = asyncio.get_running_loop().time()
    # Błąd głosu albo strony nie może zatrzymać zegara.
    try:
        await _sleep_until(start + times.warning)
        agent.warn_about_end(must_be_heard=not await _wait_for_silence(session, times))
    except Exception:
        logger.exception("Nie udało się uprzedzić o końcu rozmowy")
    await _sleep_until(start + times.end)
    try:
        async with asyncio.timeout_at(start + times.last - times.page_limit):
            await agent.say_goodbye()
            await asyncio.sleep(times.sound_delay)
    except TimeoutError:
        logger.warning("Pożegnanie nie skończyło się na czas")
    except Exception:
        logger.exception("Nie udało się pożegnać")
    try:
        async with asyncio.timeout(times.page_limit):
            await tell_page()
    except TimeoutError:
        # Zwykle strona rozłącza się tak szybko, że jej odpowiedź już nie dochodzi.
        logger.info("Strona nie potwierdziła końca rozmowy")
    except Exception:
        logger.exception("Nie udało się powiadomić strony o końcu rozmowy")
    session.shutdown(drain=False)
    # Zwykle sesja zamyka się od razu i wyłącza ten zegar.
    await _sleep_until(start + times.last)
    logger.warning("Sesja nie zamknęła się sama, więc kończę ją od razu")
    await force_end()


async def _sleep_until(moment: float) -> None:
    await asyncio.sleep(max(0, moment - asyncio.get_running_loop().time()))


async def _wait_for_silence(session: AgentSession, times: Times) -> bool:
    """Prawda, gdy przez chwilę nikt nie mówi i agent niczego nie przygotowuje."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + times.silence_limit
    quiet_since: float | None = None
    while (now := loop.time()) < deadline:
        quiet = session.user_state != "speaking" and session.agent_state in ("listening", "idle")
        quiet_since = (now if quiet_since is None else quiet_since) if quiet else None
        if quiet_since is not None and now - quiet_since >= times.silence:
            return True
        await asyncio.sleep(times.silence / 10)
    return False
