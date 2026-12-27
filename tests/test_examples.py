from dataclasses import replace
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from app import examples
from app.calendar_rules import TIMEZONE, day_problem, opening_hours
from app.cars import create_pool
from app.contacts import ContactStore
from app.conversations import ConversationStore, ConversationsUnavailable, Message
from app.examples import (
    CAR,
    CONTACT_MATTER,
    CONTACT_NAME,
    CONTACT_PHONE,
    PHONE,
    make_examples,
)
from app.rating import RatingLabel
from app.rating_model import Answer, check_answer
from voice_agent.booking import claims_saved
from voice_agent.config import ConfigError

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)


@pytest.fixture
def store(database, empty_database_url):
    database.commit()
    with create_pool(empty_database_url) as pool:
        yield ConversationStore(pool)


@pytest.fixture
def contacts(store):
    return ContactStore(store._pool)


def test_second_run_gives_one_fresh_set_and_leaves_real_conversations(store):
    real = store.save(NOW, NOW, [Message("client", "Szukam Kii", NOW)])
    before = store.get(real, NOW)

    store.replace_examples(make_examples(NOW - timedelta(days=30)))
    store.replace_examples(make_examples(NOW))

    shown = [row for row in store.list(NOW) if row.is_example]
    assert [row.ended_at for row in shown] == [one.ended_at for one in make_examples(NOW)]
    assert store.get(real, NOW) == before


def test_second_run_gives_one_waiting_request_and_leaves_real_ones(store, contacts):
    real = contacts.save(uuid4(), "Anna", PHONE, "kredyt na Mazdę 6", NOW)
    store.replace_examples(make_examples(NOW - timedelta(days=30)))
    (example,) = [row for row in contacts.waiting(NOW) if row.is_example]
    contacts.set_handled(example.id, True, NOW)

    store.replace_examples(make_examples(NOW))

    left, shown = contacts.waiting(NOW)
    assert (shown.is_example, left.id) == (True, real.id)
    # Prośba otwiera rozmowę, w której padła.
    (linked,) = store.get(shown.conversation_id, NOW).contacts
    assert linked == contacts.get(shown.id, NOW)
    assert (linked.client_name, linked.phone) == (CONTACT_NAME, CONTACT_PHONE)
    assert [row.id for row in store.list(NOW) if row.has_contact] == [shown.conversation_id]


def test_examples_have_ready_ratings(store):
    store.replace_examples(make_examples(NOW))

    rows = store.list(NOW)
    assert [row.rating for row in rows] == [
        RatingLabel("hot", None),
        RatingLabel("warm", "cut_off"),
        RatingLabel("hot", "price"),
        RatingLabel("warm", "thinking"),
    ]
    assert store.claim_unrated(NOW) is None
    for row in rows[1:]:
        shown = store.get(row.id, NOW)
        assert not shown.rating.by_ai
        # Te same zasady, które musi spełnić odpowiedź AI.
        assert check_answer(Answer(**vars(shown.rating)), shown) == shown.rating


def test_failed_run_keeps_the_previous_set(store, contacts):
    store.replace_examples(make_examples(NOW))
    before = store.list(NOW), contacts.waiting(NOW)
    *good, last = make_examples(NOW - timedelta(days=1))

    with pytest.raises(ConversationsUnavailable):
        store.replace_examples([*good, replace(last, messages=())])

    assert (store.list(NOW), contacts.waiting(NOW)) == before


def test_examples_survive_cleaning_and_are_not_in_the_calendar(store, database):
    store.replace_examples(make_examples(NOW))

    assert store.delete_old(NOW + timedelta(days=100)) == 0

    assert len(store.list(NOW + timedelta(days=100))) == 4
    assert database.execute("SELECT count(*) FROM trial_drives").fetchone() == (0,)


def test_set_has_one_booked_drive_and_one_cut_off_conversation():
    made = make_examples(NOW)

    assert [len(one.drives) for one in made] == [1, 0, 0, 0]
    assert [one.messages[-1].interrupted for one in made] == [False, True, False, False]
    for one in made:
        times = [one.started_at, *(message.at for message in one.messages), one.ended_at]
        assert times == sorted(times)
        assert {message.role for message in one.messages} == {"client", "assistant"}
        said_saved = any(m.role == "assistant" and claims_saved(m.text) for m in one.messages)
        assert said_saved == bool(one.drives)


def test_conversation_and_booked_drive_say_the_same():
    booked = make_examples(NOW)[0]
    (drive,) = booked.drives

    assert (drive.car_name, drive.client_name, drive.phone) == (CAR, "Anna", PHONE)
    assert booked.messages[-3].text == (
        "Podsumowuję: Škoda Octavia, w środę 9 września o 10:00, imię Anna, "
        "numer telefonu 500 100 200. Czy wszystko się zgadza?"
    )
    assert drive.starts_at == datetime(2026, 9, 9, 10, tzinfo=TIMEZONE)


def test_conversation_and_request_say_the_same():
    (one,) = [one for one in make_examples(NOW) if one.contact]

    assert one.messages[-3].text == (
        f"Podsumowuję: prośba o kontakt, sprawa: {CONTACT_MATTER}, imię Marek, "
        "numer telefonu 500 200 300. Czy przekazać tę prośbę?"
    )
    assert (one.contact.client_name, one.contact.phone) == ("Marek", "500200300")
    assert one.contact.created_at == one.ended_at


def test_drive_fits_the_calendar_on_every_day_of_the_year():
    for number in range(366):
        now = datetime(2026, 1, 1, 0, 10, tzinfo=TIMEZONE) + timedelta(days=number)
        (one, *_) = make_examples(now)
        starts_at = one.drives[0].starts_at
        for moment in (now, one.ended_at):
            assert day_problem(starts_at.date(), moment) is None, now
        assert starts_at.hour in opening_hours(starts_at.date()), now


def test_command_explains_problems_without_details(monkeypatch, capsys):
    monkeypatch.setattr(
        examples, "load_database_url", lambda: "postgresql://nikt:tajne@127.0.0.1:1/brak"
    )
    monkeypatch.setattr("app.cars.QUERY_TIMEOUT_S", 1)
    assert examples.main() == 1
    output = capsys.readouterr().out
    assert "docker compose up" in output
    assert "tajne" not in output

    def missing():
        raise ConfigError("Brak DATABASE_URL")

    monkeypatch.setattr(examples, "load_database_url", missing)
    assert examples.main() == 1
    assert "Brak DATABASE_URL" in capsys.readouterr().out
