import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import psycopg
import pytest

from app.calendar_rules import TIMEZONE, MoveProblem, TakenSlot, slot_start
from app.cars import create_pool
from app.db import migrate, replace_cars
from app.drives import (
    BookingRefused,
    CarUnavailable,
    DriveStore,
    DrivesUnavailable,
    MoveRefused,
    PhoneBusy,
    PhoneLimitReached,
    SlotUnavailable,
)

NOW = datetime(2026, 9, 7, 12, tzinfo=TIMEZONE)
DAY = date(2026, 9, 8)
PHONE = "512345678"
RESERVED, SOLD = 13, 14


@pytest.fixture
def store(database, empty_database_url):
    database.commit()
    with create_pool(empty_database_url) as pool:
        yield DriveStore(pool)


def save(store, car_id=1, hour=10, phone=PHONE, day=DAY, now=NOW):
    return store.save(car_id, day, hour, "Anna", phone, now)


def rows(database):
    query = "SELECT car_id, starts_at, client_name, phone FROM trial_drives ORDER BY id"
    found = database.execute(query).fetchall()
    database.commit()
    return found


def save_together(store, bookings):
    """Wszystkie zapisy ruszają w tej samej chwili, każdy na swoim połączeniu."""
    barrier = threading.Barrier(len(bookings))

    def run(booking):
        barrier.wait()
        try:
            return save(store, **booking)
        except BookingRefused as refusal:
            return type(refusal)

    with ThreadPoolExecutor(len(bookings)) as executor:
        return list(executor.map(run, bookings))


def test_saved_drive_matches_what_client_confirmed(store, database, sample_cars):
    drive = save(store)

    car = next(car for car in sample_cars if car["id"] == 1)
    assert drive.car_name == f"{car['brand']} {car['model']}"
    assert (drive.car_id, drive.starts_at) == (1, slot_start(DAY, 10))
    assert (drive.client_name, drive.phone) == ("Anna", PHONE)
    assert rows(database) == [(1, slot_start(DAY, 10), "Anna", PHONE)]


def test_two_clients_at_once_get_one_drive_for_the_same_car(store, database):
    for hour in range(9, 17):
        bookings = [{"hour": hour, "phone": f"{client}000000{hour:02}"} for client in (5, 6)]
        assert save_together(store, bookings).count(SlotUnavailable) == 1
    assert len(rows(database)) == 8


def test_three_cars_at_one_hour_give_two_drives(store, database):
    for hour in range(9, 17):
        bookings = [
            {"car_id": car_id, "hour": hour, "phone": f"{car_id}000000{hour:02}"}
            for car_id in (1, 2, 3)
        ]
        assert save_together(store, bookings).count(SlotUnavailable) == 1
    assert len(rows(database)) == 16


def test_one_phone_cannot_exceed_limit_with_drives_saved_at_once(store, database):
    bookings = [{"car_id": number, "hour": 9 + number} for number in (1, 2, 3, 4)]

    assert save_together(store, bookings).count(PhoneLimitReached) == 2
    assert len(rows(database)) == 2


def test_third_upcoming_drive_is_refused_but_past_ones_do_not_count(store, database):
    save(store, hour=10)
    save(store, car_id=2, hour=11)

    with pytest.raises(PhoneLimitReached):
        save(store, car_id=3, hour=12)
    assert len(rows(database)) == 2

    # Po pierwszej jeździe jest miejsce na następną.
    after_first = datetime(2026, 9, 8, 10, 30, tzinfo=TIMEZONE)
    save(store, car_id=3, day=date(2026, 9, 9), now=after_first)
    assert len(rows(database)) == 3


def test_repeated_save_returns_the_same_drive(store, database):
    first = save(store, hour=10)
    save(store, car_id=2, hour=11)

    assert save(store, hour=10) == first
    assert len(rows(database)) == 2


def test_identical_saves_at_once_give_one_drive(store, database):
    first, second = save_together(store, [{}, {}])

    assert first == second
    assert len(rows(database)) == 1


def test_one_phone_has_one_drive_at_an_hour(store, database):
    save(store)

    with pytest.raises(PhoneBusy):
        save(store, car_id=2)
    assert len(rows(database)) == 1


@pytest.mark.parametrize("car_id", [RESERVED, SOLD, 999])
def test_car_that_is_not_for_sale_is_refused(store, database, car_id):
    with pytest.raises(CarUnavailable):
        save(store, car_id=car_id)
    assert rows(database) == []


@pytest.mark.parametrize(
    ("day", "hour"),
    [
        (NOW.date(), 15),
        (date(2026, 9, 13), 10),
        (date(2026, 9, 12), 13),
        (DAY, 8),
        (DAY, 17),
        (date(2026, 9, 22), 10),
    ],
)
def test_calendar_is_checked_again_when_saving(store, database, day, hour):
    with pytest.raises(SlotUnavailable):
        save(store, day=day, hour=hour)
    assert rows(database) == []


def test_taken_slots_include_first_and_last_day(store):
    for number, day in enumerate((8, 9, 10, 11)):
        save(store, day=date(2026, 9, day), hour=16, phone=f"50000000{number}")

    taken = store.taken(date(2026, 9, 9), date(2026, 9, 10))

    assert sorted(taken, key=lambda slot: slot.starts_at) == [
        TakenSlot(1, slot_start(date(2026, 9, 9), 16)),
        TakenSlot(1, slot_start(date(2026, 9, 10), 16)),
    ]


def test_new_offer_and_repeated_migration_keep_drives(store, database, sample_cars):
    save(store)
    before = rows(database)

    replace_cars(database, [car for car in sample_cars if car["id"] != 1])
    assert migrate(database) == []
    database.commit()

    assert rows(database) == before


def test_moved_drive_frees_its_hour_and_takes_the_new_one(store, database):
    drive = save(store)

    assert store.move(drive.id, slot_start(DAY, 12), NOW)
    assert store.move(drive.id, slot_start(DAY, 12), NOW)

    assert [starts_at for _, starts_at, _, _ in rows(database)] == [slot_start(DAY, 12)]
    save(store, hour=10, phone="500000002")
    with pytest.raises(SlotUnavailable):
        save(store, hour=12, phone="500000003")


def test_drive_moves_next_to_another_one(store, database):
    first = save(store, car_id=1, hour=10, phone="500000001")
    second = save(store, car_id=2, hour=11, phone="500000002")

    store.move(second.id, slot_start(DAY, 10), NOW)

    assert {starts_at for _, starts_at, _, _ in rows(database)} == {first.starts_at}


def test_sold_car_does_not_block_a_move(store, database):
    drive = save(store)
    database.execute("UPDATE cars SET status = 'sold' WHERE id = 1")
    database.commit()

    assert store.move(drive.id, slot_start(DAY, 12), NOW)


@pytest.mark.parametrize(
    ("day", "hour", "problem"),
    [
        (NOW.date(), 12, MoveProblem.PAST),
        (NOW.date(), 13, None),
        (date(2026, 9, 12), 12, None),
        (date(2026, 9, 12), 13, MoveProblem.CLOSED),
        (date(2026, 9, 13), 10, MoveProblem.CLOSED),
        (date(2026, 12, 25), 10, MoveProblem.CLOSED),
        (date(2026, 12, 28), 10, None),
    ],
)
def test_staff_can_move_to_any_future_opening_hour(store, database, day, hour, problem):
    drive = save(store)
    if problem is None:
        assert store.move(drive.id, slot_start(day, hour), NOW)
        return

    with pytest.raises(MoveRefused) as refusal:
        store.move(drive.id, slot_start(day, hour), NOW)

    assert refusal.value.problem is problem
    assert [starts_at for _, starts_at, _, _ in rows(database)] == [drive.starts_at]


def test_booking_and_moving_to_the_last_place_at_once(store, database):
    for hour in range(9, 13):
        save(store, car_id=2, hour=hour, phone=f"7000000{hour:02}")
        drive = save(store, car_id=1, hour=hour + 4, phone=f"8000000{hour:02}")
        barrier = threading.Barrier(2, timeout=10)

        def move(drive=drive, hour=hour, barrier=barrier):
            barrier.wait()
            try:
                return store.move(drive.id, slot_start(DAY, hour), NOW)
            except MoveRefused as refusal:
                return refusal.problem

        def book(hour=hour, barrier=barrier):
            barrier.wait()
            try:
                return save(store, car_id=3, hour=hour, phone=f"9000000{hour:02}")
            except SlotUnavailable:
                return None

        with ThreadPoolExecutor(2) as executor:
            tasks = executor.submit(move), executor.submit(book)
            moved, booked = [task.result() for task in tasks]

        assert (moved is True) != (booked is not None)
        assert moved in (True, MoveProblem.FULL)


def test_cancelled_drive_frees_the_hour_and_the_phone_limit(store, database):
    drive = save(store)
    save(store, car_id=2, hour=11)

    assert store.cancel(drive.id, NOW)
    assert not store.cancel(drive.id, NOW)
    assert not store.move(drive.id, slot_start(DAY, 12), NOW)

    save(store, car_id=1, hour=10)
    assert len(rows(database)) == 2


def test_drive_that_has_started_cannot_be_cancelled(store, database):
    drive = save(store)

    assert not store.cancel(drive.id, drive.starts_at)

    assert len(rows(database)) == 1


def test_drive_disappears_after_seven_days(store, database):
    save(store, day=date(2026, 9, 8), hour=16, phone="500000001")
    save(store, day=date(2026, 9, 9), hour=9, phone="500000002")

    midnight = datetime(2026, 9, 16, tzinfo=TIMEZONE)
    assert store.delete_old(midnight - timedelta(minutes=1)) == 0
    assert store.delete_old(midnight) == 1
    assert [phone for *_, phone in rows(database)] == ["500000002"]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ((1, 10, 1, "500000001"), (1, 10, 2, "500000002")),
        ((1, 10, 1, "500000001"), (2, 10, 1, "500000002")),
        ((1, 10, 1, "500000001"), (2, 10, 2, "500000001")),
        ((1, 10, 1, "500000001"), (2, 11, 3, "500000002")),
        ((1, 10, 1, "500000001"), (2, 11, 1, "50000000")),
        ((1, 10, 1, "500000001"), (2, 11, 1, "+48500000")),
    ],
)
def test_table_itself_refuses_wrong_drives(database, first, second):
    def insert(car_id, hour, place, phone):
        database.execute(
            "INSERT INTO trial_drives (car_id, car_name, starts_at, place, client_name, phone)"
            " VALUES (%s, 'Kia Ceed', %s, %s, 'Anna', %s)",
            [car_id, slot_start(DAY, hour), place, phone],
        )

    insert(*first)
    with pytest.raises(psycopg.IntegrityError):
        insert(*second)


def test_database_failure_is_reported_without_client_data(store, database, caplog):
    # Baza odmawia zapisu komunikatem, w którym jest cały wiersz z danymi klienta.
    database.execute("ALTER TABLE trial_drives ADD CHECK (car_id > 100)")
    database.commit()

    with caplog.at_level(logging.DEBUG), pytest.raises(DrivesUnavailable) as failure:
        save(store)

    assert "CheckViolation" in caplog.text
    assert PHONE not in caplog.text + str(failure.value)
    assert failure.value.__suppress_context__
    assert rows(database) == []


def test_client_data_is_not_printed(store):
    text = repr(save(store))

    assert "Anna" not in text
    assert PHONE not in text


def test_stopped_database_is_reported(monkeypatch):
    monkeypatch.setattr("app.cars.QUERY_TIMEOUT_S", 1)
    with create_pool("postgresql://nikt@127.0.0.1:1/brak") as pool:
        store = DriveStore(pool)
        with pytest.raises(DrivesUnavailable):
            save(store)
        with pytest.raises(DrivesUnavailable):
            store.taken(DAY, DAY)
