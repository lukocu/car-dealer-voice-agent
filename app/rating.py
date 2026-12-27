"""Szansa na sprzedaż i powód, dla którego klient nie umówił jazdy próbnej."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from app.conversations import BookedDrive, DriveTerm

Level = Literal["hot", "warm", "cold", "unclear"]
Reason = Literal[
    "price",
    "no_car",
    "no_slot",
    "thinking",
    "wants_person",
    "only_asking",
    "cut_off",
    "not_said",
    "other",
]


@dataclass(frozen=True)
class Rating:
    level: Level
    # Zdania mówią o kliencie, więc nie widać ich, gdy ktoś wypisze ocenę w logu.
    # Uzasadnienia nie ma przy „za mało danych”.
    basis: str | None = field(repr=False)
    reason: Reason | None = None
    reason_detail: str | None = field(default=None, repr=False)
    # Mówi tylko, skąd jest ocena. Nie dotyczy umówionej jazdy i gotowych przykładów.
    by_ai: bool = field(default=False, compare=False)


@dataclass(frozen=True)
class RatingLabel:
    """Ocena na listę rozmów: bez zdań o kliencie."""

    level: Level
    reason: Reason | None


def drive_rating(drives: Sequence[BookedDrive | DriveTerm]) -> Rating | None:
    """Umówiona jazda to pewny fakt, więc nie trzeba pytać AI. Bez jazdy zwraca None."""
    if not drives:
        return None
    cars = ", ".join(dict.fromkeys(drive.car_name for drive in drives))
    return Rating("hot", f"Klient umówił jazdę próbną: {cars}.")
