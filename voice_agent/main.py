"""Agent głosowy.

W przeglądarce: uv run python -m voice_agent.main dev --log-level info
W terminalu:    uv run python -m voice_agent.main console --log-level warn
"""

import asyncio
import logging
import os
import signal
import sys
import threading
from datetime import datetime

from livekit import rtc
from livekit.agents import AgentServer, AgentSession, JobContext, cli, inference
from livekit.agents.types import APIConnectOptions
from livekit.agents.voice.agent_session import SessionConnectOptions
from livekit.agents.voice.room_io import RoomOptions
from psycopg_pool import ConnectionPool

from app.calendar_rules import TIMEZONE
from app.cars import Car, Offer, format_price
from app.cleanup import clean_up
from app.contacts import ContactStore
from app.conversations import ConversationStore
from app.drives import DriveStore
from app.links import AccessLinksUnavailable, LinkStore
from voice_agent.agent import DealerAgent
from voice_agent.booking import DriveView
from voice_agent.cards import (
    ASK_CAR,
    BOOK_DRIVE,
    CardSender,
    DetailsSender,
    accept_button,
    load_photos,
    tell_time_is_up,
)
from voice_agent.config import (
    AGENT_NAME,
    PROJECT_ROOT,
    SESSIONS_DIR,
    ConfigError,
    Settings,
    load_database_url,
    load_livekit_settings,
    load_settings,
)
from voice_agent.contact import Contacts, ContactView, MemoryContacts
from voice_agent.metrics import SessionRecorder
from voice_agent.private_logs import hide_client_data
from voice_agent.services import build_llm, build_stt, build_tts
from voice_agent.speech import speak_naturally
from voice_agent.time_limit import limit_time
from voice_agent.transcript import RecordedContacts, RecordedDrives, Transcript

PHOTOS_FILE = PROJECT_ROOT / "design" / "photos.json"
CLIENT_ABSENCE_LIMIT_S = 60.0
CLIENT_ARRIVAL_LIMIT_S = 10.0
ROOM_DELETION_LIMIT_S = 2.0
# Google czasem nie odpowiada na pojedyncze pytanie, a następne obsługuje od razu.
# Domyślne 10 s czekania klient słyszał jako ciszę.
MODEL_RETRIES = APIConnectOptions(max_retry=4, retry_interval=1.0, timeout=4.0)

logger = logging.getLogger(__name__)

# Tylko ten komputer: próba nie wystawia portu w sieci domowej.
server = AgentServer(host="127.0.0.1")


def build_session(settings: Settings) -> AgentSession:
    return AgentSession(
        stt=build_stt(settings),
        llm=build_llm(settings),
        tts=build_tts(settings),
        vad=inference.VAD(),
        conn_options=SessionConnectOptions(llm_conn_options=MODEL_RETRIES),
        # Dwa pierwsze filtry są domyślne i własna lista by je wyłączyła.
        tts_text_transforms=["filter_markdown", "filter_emoji", speak_naturally],
        # Krótsza cisza niż 0,8 s dzieliła wypowiedzi na przecinku.
        turn_handling={
            "turn_detection": "vad",
            "endpointing": {"min_delay": 0.8},
            # Po „yyy” agent kończy zdanie. Domyślne 2 s ciszy brzmiały jak zawieszenie.
            "interruption": {
                # Domyślnie tryb zależy od sposobu uruchomienia, a „adaptive” ma limit miesięczny.
                "mode": "vad",
                "false_interruption_timeout": 1.0,
            },
        },
    )


def print_cards(cars: list[Car], others: list[Car]) -> None:
    """W terminalu wiersz z nazwą i ceną zastępuje karty, a drugi listę pod nimi."""

    def names(shown: list[Car]) -> str:
        return " | ".join(f"{car.name}, {format_price(car.price_pln)}" for car in shown)

    print("\nKARTY:", names(cars))
    if others:
        print("POSIADAMY RÓWNIEŻ:", names(others))


def print_details(details: DriveView | ContactView | None) -> None:
    if details is None:
        return
    if details.kind == "contact":
        saved, about = "PROŚBA ZAPISANA", details.matter
    else:
        saved, about = "JAZDA UMÓWIONA", f"{details.car}, {details.term}"
    print(f"\n{'SPRAWDŹ DANE' if details.state == 'to_confirm' else saved}: {about}")


def end_when_client_is_gone(
    room: rtc.Room, session: AgentSession, limit: float = CLIENT_ABSENCE_LIMIT_S
) -> None:
    """Czeka na powrót klienta po zerwaniu sieci. Zamknięcie strony kończy rozmowę od razu."""
    loop = asyncio.get_running_loop()
    timer: asyncio.TimerHandle | None = None

    def start(*_: object) -> None:
        nonlocal timer
        if timer is None and not room.remote_participants:
            timer = loop.call_later(limit, session.shutdown)

    def stop(*_: object) -> None:
        nonlocal timer
        if timer:
            timer.cancel()
            timer = None

    room.on("participant_disconnected", start)
    room.on("participant_connected", stop)
    # Klient mógł wyjść, zanim agent zdążył dołączyć.
    start()


async def may_talk(ctx: JobContext, pool: ConnectionPool) -> bool:
    """Zalicza rozmowę, gdy klient jest w pokoju. Bez zaliczenia nie rusza nic płatnego."""
    try:
        await asyncio.wait_for(ctx.wait_for_participant(), CLIENT_ARRIVAL_LIMIT_S)
        now = datetime.now(TIMEZONE)
        counted = await asyncio.to_thread(LinkStore(pool).claim, ctx.room.name, now)
    except (TimeoutError, RuntimeError):
        logger.info("Klient wyszedł, zanim dołączył asystent")
        return False
    except AccessLinksUnavailable:
        return False
    if not counted:
        logger.warning("Rozmowa bez ważnej rezerwacji, zamykam pokój")
    return counted


async def force_end(ctx: JobContext, reason: str) -> None:
    """Kończy rozmowę bez czekania na sesję. Zapis rozmowy robi jeszcze `finish`."""
    await asyncio.wait({ctx.delete_room()}, timeout=ROOM_DELETION_LIMIT_S)
    ctx.shutdown(reason)


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    hide_client_data()
    in_browser = not ctx.is_fake_job()
    # Przed zaliczeniem, żeby uszkodzony plik nie zużył klientowi rozmowy z linku.
    settings = load_settings()
    photos = load_photos(PHOTOS_FILE) if in_browser else {}
    offer = Offer(load_database_url())
    offer.open()
    if in_browser:
        await ctx.connect()
        if not await may_talk(ctx, offer.pool):
            await force_end(ctx, "brak rezerwacji")
            await asyncio.to_thread(offer.close)
            return

    session = build_session(settings)
    path = SESSIONS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    save_text = os.environ.get("PROBE_SAVE_TRANSCRIPT") != "0"
    recorder = SessionRecorder(path, save_text)
    recorder.attach(session)
    # W tle, żeby klient nie czekał na powitanie.
    cleaning = asyncio.create_task(asyncio.to_thread(clean_up, offer.pool, SESSIONS_DIR))

    drives, transcript = DriveStore(offer.pool), None
    # Prośba z terminala czekałaby w panelu na kogoś, kto o nic nie prosił.
    contacts: Contacts = ContactStore(offer.pool) if in_browser else MemoryContacts()
    # Próby w terminalu nie trafiają do panelu pracownika.
    if in_browser and save_text:
        transcript = Transcript(ConversationStore(offer.pool), lambda: datetime.now(TIMEZONE))
        transcript.attach(session)
        drives = RecordedDrives(drives, transcript)
        contacts = RecordedContacts(contacts, transcript)

    async def finish() -> None:
        # Najpierw zapis, bo na całe zamknięcie jest 10 sekund.
        if transcript:
            await transcript.finish(session)
        await cleaning
        await asyncio.to_thread(offer.close)

    ctx.add_shutdown_callback(finish)
    if in_browser:
        on_cards = CardSender(ctx.room, photos).show
        on_details = DetailsSender(ctx.room).show
        end_when_client_is_gone(ctx.room, session)
    else:
        on_cards, on_details = print_cards, print_details
    agent = DealerAgent(
        *(offer, drives, contacts, on_cards, on_details),
        *(recorder.on_price_blocked, recorder.on_term_blocked),
        on_term_stopped=recorder.on_term_stopped,
        on_no_reply=recorder.on_no_reply,
    )
    # Biblioteka domyślnie może nagrywać rozmowę, dlatego wyłączamy to wprost.
    await session.start(
        agent,
        room=ctx.room,
        room_options=RoomOptions(text_input=False, delete_room_on_close=in_browser),
        record=False,
    )
    if in_browser:
        accept_button(ctx.room, BOOK_DRIVE, agent.start_booking)
        accept_button(ctx.room, ASK_CAR, agent.ask_about)
        limit_time(
            session, agent, lambda: tell_time_is_up(ctx.room), lambda: force_end(ctx, "limit czasu")
        )


def forward_ctrl_c(args: threading.ExceptHookArgs) -> None:
    """Na Windows konsola LiveKit gubi pierwsze Ctrl+C w wątku klawiatury."""
    if issubclass(args.exc_type, KeyboardInterrupt):
        signal.raise_signal(signal.SIGINT)
    else:
        threading.__excepthook__(args)


if __name__ == "__main__":
    threading.excepthook = forward_ctrl_c
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        load_settings()
        load_database_url()
        # Próba w terminalu nie potrzebuje kluczy LiveKit.
        if "console" not in sys.argv:
            livekit = load_livekit_settings()
            server.update_options(
                ws_url=livekit.url, api_key=livekit.api_key, api_secret=livekit.api_secret
            )
    except ConfigError as error:
        sys.exit(f"BŁĄD  Ustawienia: {error}")
    cli.run_app(server)
