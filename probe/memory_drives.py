"""Jazdy w pamięci do prób i testów. Prawdziwa baza zostaje nietknięta."""

from collections.abc import Sequence
from datetime import date, datetime

from app.calendar_rules import TIMEZONE, TakenSlot, free_hours, slot_start
from app.drives import (
    MAX_UPCOMING_DRIVES,
    Drive,
    DrivesUnavailable,
    PhoneBusy,
    PhoneLimitReached,
    SlotUnavailable,
)


class MemoryDrives:
    """Te same zasady i kolejność sprawdzeń co w `DriveStore`."""

    def __init__(self, drives: Sequence[Drive] = (), names: dict[int, str] | None = None) -> None:
        self.drives = list(drives)
        self.names = names or {}
        self.broken = False
        # Tyle razy agent uznał, że klient się zgodził, także gdy zapis się nie udał.
        self.attempts = 0

    def taken(self, first: date, last: date) -> list[TakenSlot]:
        if self.broken:
            raise DrivesUnavailable
        return [
            TakenSlot(drive.car_id, drive.starts_at)
            for drive in self.drives
            if first <= drive.starts_at.astimezone(TIMEZONE).date() <= last
        ]

    def save(
        self, car_id: int, day: date, hour: int, client_name: str, phone: str, now: datetime
    ) -> Drive:
        self.attempts += 1
        taken = self.taken(day, day)
        starts_at = slot_start(day, hour)
        upcoming = [d for d in self.drives if d.phone == phone and d.starts_at > now]
        for drive in upcoming:
            if (drive.car_id, drive.starts_at) == (car_id, starts_at):
                return drive
        if hour not in free_hours(day, car_id, taken, now):
            raise SlotUnavailable
        if any(drive.starts_at == starts_at for drive in upcoming):
            raise PhoneBusy
        if len(upcoming) >= MAX_UPCOMING_DRIVES:
            raise PhoneLimitReached
        name = self.names.get(car_id, f"Auto {car_id}")
        self.drives.append(Drive(len(self.drives) + 1, car_id, name, starts_at, client_name, phone))
        return self.drives[-1]
