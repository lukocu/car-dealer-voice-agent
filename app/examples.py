"""Zmyślone rozmowy do pokazania panelu: `uv run python -m app.examples`.

Auta, ceny, imiona i numery są wymyślone. Terminy liczą się od chwili uruchomienia.
"""

import sys
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta

from app.calendar_rules import TIMEZONE, bookable_range, opening_hours, propose_hours, slot_start
from app.cars import create_pool
from app.conversations import (
    BookedDrive,
    ConversationStore,
    ConversationsUnavailable,
    Example,
    ExampleContact,
    Message,
)
from app.rating import Rating
from voice_agent.booking import drive_data, saved_text, sentence, summary_text
from voice_agent.calendar_text import day_text, hours_text, term_text
from voice_agent.config import ConfigError, load_database_url
from voice_agent.contact import SAVED_TEXT, contact_summary
from voice_agent.prompt import GREETING
from voice_agent.trial_details import TrialDetails

# Oczywisty ciąg, a nie numer z prawdziwej rozmowy.
PHONE = "500100200"
CONTACT_NAME = "Marek"
CONTACT_PHONE = "500200300"
CONTACT_MATTER = "rozmowa o cenie Volkswagena Passata"
CAR = "Škoda Octavia"
HOUR = 10
PAUSE_S = 2
LETTERS_PER_S = 14

# Wypowiedzi na przemian: najpierw agent, potem klient.
TOO_EXPENSIVE = (
    GREETING,
    "Szukam kombi z automatem, tak do czterdziestu tysięcy.",
    "Mam Volkswagena Passata z 2013 roku. Kosztuje 44 900 zł, ma 198 000 km i automat.",
    "To trochę za dużo. Da się zejść z ceny?",
    "Nie mogę zmienić ceny. Mogę przekazać pracownikowi salonu prośbę o kontakt w tej sprawie. "
    "Czy przekazać?",
    "Tak, poproszę. Mam na imię Marek, numer 500 200 300.",
    contact_summary(CONTACT_NAME, CONTACT_PHONE, CONTACT_MATTER),
    "Tak, proszę.",
    SAVED_TEXT,
)
UNDECIDED = (
    GREETING,
    "Dzień dobry, czy macie coś małego do miasta?",
    "Tak. Toyota Yaris z 2017 roku kosztuje 42 500 zł, a Hyundai i20 z 2016 roku 36 900 zł.",
    "A która mniej pali?",
    "Nie mam danych o spalaniu tych aut. Toyota ma silnik benzynowy 1.0, a Hyundai benzynowy 1.2.",
    "Dobrze, muszę to jeszcze przemyśleć.",
    "Oczywiście. Oba auta można obejrzeć w salonie.",
)
CUT_OFF = (
    GREETING,
    "Interesuje mnie SUV z hakiem, najlepiej diesel.",
    "Mam dwa takie auta. Pierwsze to Nissan Qashqai z 2015 roku, kosztuje",
)
# Gotowe oceny, żeby pokaz nie pytał AI. Umówiona jazda ma ocenę z samej zasady.
TOO_EXPENSIVE_RATING = Rating(
    "hot",
    "Klient chce rozmawiać z pracownikiem o cenie Volkswagena Passata.",
    "price",
    "Auto kosztuje 44 900 zł, a klient ma około 40 000 zł.",
)
UNDECIDED_RATING = Rating(
    "warm",
    "Klient szuka małego auta do miasta.",
    "thinking",
    "Klient chce się zastanowić nad Toyotą Yaris i Hyundaiem i20.",
)
CUT_OFF_RATING = Rating(
    "warm",
    "Klient szuka SUV-a z hakiem, najlepiej z silnikiem Diesla.",
    "cut_off",
    "Rozmowa skończyła się, zanim asystent przedstawił pierwsze auto.",
)


def drive_day(now: datetime) -> date:
    """Drugi dzień, w którym salon jest otwarty, żeby jazda nie minęła zaraz po pokazie."""
    first, last = bookable_range(now)
    days = (first + timedelta(days=number) for number in range((last - first).days + 1))
    return [day for day in days if opening_hours(day)][1]


def booked(now: datetime) -> tuple[tuple[str, ...], BookedDrive]:
    day = drive_day(now)
    details = TrialDetails(car_id=0, name="Anna", phone=PHONE, day=day, hour=HOUR)
    texts = (
        GREETING,
        "Szukam rodzinnego auta do sześćdziesięciu tysięcy, z dużym bagażnikiem.",
        f"Polecam auto {CAR} kombi z 2016 roku. Kosztuje 54 900 zł i ma 142 000 km.",
        "Brzmi dobrze. Chcę się nią przejechać.",
        "Który dzień Państwu pasuje?",
        f"Może {day_text(day)}.",
        f"{sentence(day_text(day))} jest wolne na przykład o "
        f"{hours_text(propose_hours(opening_hours(day)))}. "
        "Którą godzinę wybrać?",
        "O dziesiątej. Mam na imię Anna, numer 500 100 200.",
        summary_text(drive_data(CAR, details)),
        "Tak, zgadza się.",
        saved_text(CAR, term_text(day, HOUR)),
    )
    return texts, BookedDrive(CAR, slot_start(day, HOUR), details.name, details.phone)


def make_example(
    ended_at: datetime, texts: Sequence[str], drives: Sequence[BookedDrive] = (), cut: bool = False
) -> Example:
    """Rozkłada wypowiedzi w czasie tak, jak trwałoby ich powiedzenie. `cut` urywa ostatnią."""
    lengths = [timedelta(seconds=PAUSE_S + len(text) // LETTERS_PER_S) for text in texts]
    started_at = ended_at - sum(lengths, timedelta())
    messages = tuple(
        Message(
            role="client" if number % 2 else "assistant",
            text=text,
            at=started_at + sum(lengths[:number], timedelta()),
            interrupted=cut and number == len(texts) - 1,
        )
        for number, text in enumerate(texts)
    )
    return Example(started_at, ended_at, messages, tuple(drives))


def make_examples(now: datetime) -> list[Example]:
    texts, drive = booked(now)
    cut_off = make_example(now - timedelta(hours=4), CUT_OFF, cut=True)
    expensive = make_example(now - timedelta(days=1, hours=2), TOO_EXPENSIVE)
    undecided = make_example(now - timedelta(days=2, hours=5), UNDECIDED)
    contact = ExampleContact(CONTACT_NAME, CONTACT_PHONE, CONTACT_MATTER, expensive.ended_at)
    return [
        make_example(now - timedelta(minutes=25), texts, [drive]),
        replace(cut_off, rating=CUT_OFF_RATING),
        replace(expensive, contact=contact, rating=TOO_EXPENSIVE_RATING),
        replace(undecided, rating=UNDECIDED_RATING),
    ]


def main() -> int:
    examples = make_examples(datetime.now(TIMEZONE))
    try:
        with create_pool(load_database_url()) as pool:
            ConversationStore(pool).replace_examples(examples)
    except ConversationsUnavailable:
        print(
            "BŁĄD  Baza nie zapisała przykładów. Uruchom: docker compose up -d --wait, "
            "a potem: uv run python -m app.db migrate"
        )
        return 1
    except ConfigError as error:
        print(f"BŁĄD  {error}")
        return 1
    print(f"OK    Przykładowe rozmowy w panelu: {len(examples)}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
