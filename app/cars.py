"""Wybór aut z oferty, bez modelu AI. Przykłady: uv run python -m app.cars"""

import sys
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any, Self

import psycopg
from psycopg import sql
from psycopg.rows import class_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from voice_agent.config import ConfigError, load_database_url

QUERY_TIMEOUT_S = 2
# O aucie do 5% ponad budżet agent tylko wspomina. Karty dostają auta w budżecie.
OVER_BUDGET_PERCENT = 5

# Kryterium z listą wartości i kolumna, której dotyczy. Pasuje dowolna wartość z listy.
CHOICES = {
    "body_types": "body_type",
    "brands": "brand",
    "models": "model",
    "fuels": "fuel",
    "transmissions": "transmission",
    "drives": "drive",
    "colours": "colour",
}
# Kryterium z liczbą i warunek. Górna cena jest osobno, bo ma zapas ponad budżet.
LIMITS = {
    "min_price": sql.SQL("price_pln >= %s"),
    "min_year": sql.SQL("year >= %s"),
    "max_mileage": sql.SQL("mileage_km <= %s"),
    "min_power": sql.SQL("power_hp >= %s"),
}


class OfferUnavailable(Exception):
    """Oferty nie da się teraz sprawdzić. To nie znaczy, że nic nie pasuje."""


class InvalidCriteria(ValueError):
    """Kryterium jest niemożliwe. Komunikat mówi, co poprawić."""


@dataclass(frozen=True)
class Car:
    id: int
    source_index: int
    brand: str
    model: str
    version: str
    year: int
    price_pln: int
    mileage_km: int
    power_hp: int
    engine_cm3: int | None
    fuel: str
    transmission: str
    drive: str
    body_type: str
    doors: int
    colour: str
    features: list[str]
    status: str

    @property
    def name(self) -> str:
        return f"{self.brand} {self.model}"


CAR_FIELDS = sql.SQL(", ").join(map(sql.Identifier, Car.__dataclass_fields__))


@dataclass(frozen=True)
class SearchCriteria:
    """Puste pole nie ogranicza wyniku. Auto musi mieć całe podane wyposażenie.

    Model zawęża tylko swoją markę: Opel i i3 to wszystkie Ople oraz BMW i3.
    """

    body_types: Sequence[str] = ()
    brands: Sequence[str] = ()
    models: Sequence[str] = ()
    fuels: Sequence[str] = ()
    transmissions: Sequence[str] = ()
    drives: Sequence[str] = ()
    colours: Sequence[str] = ()
    features: Sequence[str] = ()
    min_price: int | None = None
    max_price: int | None = None
    min_year: int | None = None
    max_mileage: int | None = None
    min_power: int | None = None


@dataclass(frozen=True)
class SearchResult:
    """`total` liczy wszystkie pasujące auta w budżecie, także te już pokazane.

    `missing` to marki i modele z pytania, z których nic nie pasuje, choć pasują inne.
    """

    cars: list[Car]
    over_budget: Car | None
    total: int
    missing: Sequence[str] = ()


def format_number(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def format_price(price_pln: int) -> str:
    return f"{format_number(price_pln)} zł"


def pick_spread(cars: Sequence[Car]) -> list[Car]:
    """Z listy od najtańszego wybiera auto tanie, średnie i drogie."""
    if len(cars) <= 3:
        return list(cars)
    return [cars[0], cars[len(cars) // 2], cars[-1]]


def pick_from_each(groups: Sequence[Sequence[Car]], shown: Collection[int]) -> list[Car]:
    """Dzieli 3 karty między marki i modele z pytania. Pierwszeństwo mają rzadziej pokazane."""
    left = [[car for car in group if car.id not in shown] for group in groups]
    order = sorted(
        (index for index, cars in enumerate(left) if cars),
        key=lambda index: (len(groups[index]) - len(left[index]), left[index][0].price_pln),
    )
    counts = dict.fromkeys(order, 0)
    for _ in range(3):
        free = [index for index in order if counts[index] < len(left[index])]
        if free:
            counts[min(free, key=counts.__getitem__)] += 1
    chosen: list[Car] = []
    for index, count in counts.items():
        cars = left[index]
        # Jedna karta to najtańsze auto, dwie to najtańsze i najdroższe.
        chosen += pick_spread(cars) if count == 3 else [cars[0], cars[-1]][:count]
    return sorted(chosen, key=lambda car: (car.price_pln, -car.year, car.id))


def check_numbers(criteria: SearchCriteria) -> None:
    for name in (*LIMITS, "max_price"):
        value = getattr(criteria, name)
        if value is not None and value < 0:
            raise InvalidCriteria(f"{name} nie może być liczbą ujemną")
    if (
        criteria.min_price is not None
        and criteria.max_price is not None
        and criteria.min_price > criteria.max_price
    ):
        raise InvalidCriteria("min_price jest większe niż max_price")


def check_values(connection: psycopg.Connection, criteria: SearchCriteria) -> None:
    """Porównuje wartości z całą ofertą, także z autami sprzedanymi."""
    for name, column in (*CHOICES.items(), ("features", "features")):
        wanted = getattr(criteria, name)
        if not wanted:
            continue
        source = "jsonb_array_elements_text(features)" if name == "features" else "{}"
        query = sql.SQL("SELECT DISTINCT " + source + " FROM cars").format(sql.Identifier(column))
        known = {value for (value,) in connection.execute(query)}
        unknown = [value for value in wanted if value not in known]
        if unknown:
            raise InvalidCriteria(
                f"{name}: w ofercie nie ma wartości {', '.join(unknown)}. "
                f"Dostępne: {', '.join(sorted(known))}"
            )


def create_pool(url: str) -> ConnectionPool:
    """Zamknięta pula połączeń. Otwiera ją `with` albo `open`."""
    return ConnectionPool(
        url,
        min_size=1,
        max_size=4,
        timeout=QUERY_TIMEOUT_S,
        # Po ponownym starcie bazy stare połączenie jest wymieniane na nowe.
        check=ConnectionPool.check_connection,
        open=False,
        kwargs={
            "connect_timeout": QUERY_TIMEOUT_S,
            "options": f"-c statement_timeout={QUERY_TIMEOUT_S * 1000}",
        },
    )


class Offer:
    """Auta w bazie. Użyj `with Offer(url) as offer` albo `open` i `close`."""

    def __init__(self, url: str) -> None:
        self.pool = create_pool(url)

    def open(self) -> None:
        """Nie czeka na bazę: brak połączenia zgłosi dopiero szukanie."""
        self.pool.open()

    def close(self) -> None:
        self.pool.close()

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def search(
        self, criteria: SearchCriteria, exclude_ids: Collection[int] = frozenset()
    ) -> SearchResult:
        """Zwraca do 3 aut w budżecie i osobno jedno trochę droższe, jeśli jest."""
        check_numbers(criteria)
        conditions: list[sql.Composable] = [sql.SQL("status = 'available'")]
        values: list[Any] = []
        for name, column in CHOICES.items():
            if name in ("brands", "models"):
                continue
            if wanted := getattr(criteria, name):
                conditions.append(sql.SQL("{} = ANY(%s)").format(sql.Identifier(column)))
                values.append(list(wanted))
        if criteria.features:
            conditions.append(sql.SQL("features @> %s"))
            values.append(Jsonb(list(criteria.features)))
        for name, condition in LIMITS.items():
            if (limit := getattr(criteria, name)) is not None:
                conditions.append(condition)
                values.append(limit)
        budget = criteria.max_price
        if budget is not None:
            conditions.append(sql.SQL("price_pln <= %s"))
            values.append(budget * (100 + OVER_BUDGET_PERCENT) // 100)
        try:
            with self.pool.connection() as connection:
                check_values(connection, criteria)
                # Także auta sprzedane: „Škoda Superb” nie może zmienić się w dowolną Škodę.
                models = connection.execute(
                    "SELECT DISTINCT brand, model FROM cars WHERE model = ANY(%s) ORDER BY 1, 2",
                    [list(criteria.models)],
                ).fetchall()
                narrowed = {brand for brand, _ in models}
                brands = [brand for brand in criteria.brands if brand not in narrowed]
                if brands or models:
                    conditions.append(sql.SQL("(brand = ANY(%s) OR model = ANY(%s))"))
                    values += [brands, list(criteria.models)]
                query = sql.SQL(
                    "SELECT {} FROM cars WHERE {} ORDER BY price_pln, year DESC, id"
                ).format(CAR_FIELDS, sql.SQL(" AND ").join(conditions))
                with connection.cursor(row_factory=class_row(Car)) as cursor:
                    matching = cursor.execute(query, values).fetchall()
        except psycopg.Error as error:
            raise OfferUnavailable from error

        in_budget = [car for car in matching if budget is None or car.price_pln <= budget]
        above = [car for car in matching[len(in_budget) :] if car.id not in exclude_ids]
        asked = {brand: [car for car in in_budget if car.brand == brand] for brand in brands}
        for brand, model in models:
            name = f"{brand} {model}"
            asked[name] = [car for car in in_budget if car.name == name]
        return SearchResult(
            cars=pick_from_each(list(asked.values()) or [in_budget], exclude_ids),
            over_budget=above[0] if above else None,
            total=len(in_budget),
            missing=[name for name, cars in asked.items() if not cars] if in_budget else [],
        )

    def get_car(self, car_id: int) -> Car | None:
        """Zwraca auto, jeśli nadal jest dostępne."""
        query = sql.SQL("SELECT {} FROM cars WHERE id = %s AND status = 'available'").format(
            CAR_FIELDS
        )
        try:
            with (
                self.pool.connection() as connection,
                connection.cursor(row_factory=class_row(Car)) as cursor,
            ):
                return cursor.execute(query, [car_id]).fetchone()
        except psycopg.Error as error:
            raise OfferUnavailable from error


EXAMPLES = (
    ("Szukam SUV-a", SearchCriteria(body_types=["SUV"])),
    ("SUV do 60 tysięcy", SearchCriteria(body_types=["SUV"], max_price=60_000)),
    (
        "Kombi, diesel, automat",
        SearchCriteria(["kombi"], fuels=["diesel"], transmissions=["automatyczna"]),
    ),
    ("Dla rodziny, do 50 tysięcy", SearchCriteria(["kombi", "SUV", "minivan"], max_price=50_000)),
    ("Małe miejskie auto do 40 tysięcy", SearchCriteria(["miejskie"], max_price=40_000)),
    ("Napęd 4x4 i hak", SearchCriteria(drives=["4x4"], features=["hak"])),
    ("Škoda Superb", SearchCriteria(brands=["Škoda"], models=["Superb"])),
    ("Opel oraz BMW i3", SearchCriteria(brands=["Opel"], models=["i3"])),
    ("Coś do 20 tysięcy", SearchCriteria(max_price=20_000)),
)


def print_result(title: str, result: SearchResult) -> None:
    def line(car: Car) -> str:
        return (
            f"{car.name:<22} {format_price(car.price_pln):>10}  {car.year}  "
            f"{format_number(car.mileage_km):>7} km  "
            f"{car.body_type}, {car.fuel}, {car.transmission}, {car.drive}"
        )

    print(f"\n„{title}” (pasuje: {result.total})")
    for car in result.cars:
        print(f"  karta     {line(car)}")
    if not result.cars:
        print("  brak aut do pokazania")
    if result.over_budget:
        print(f"  wzmianka  {line(result.over_budget)}")


def main() -> int:
    try:
        with Offer(load_database_url()) as offer:
            for title, criteria in EXAMPLES:
                result = offer.search(criteria)
                print_result(title, result)
                if result.total > 3:
                    shown = {car.id for car in result.cars}
                    print_result(f"{title}”, potem „pokaż inne", offer.search(criteria, shown))
    except ConfigError as error:
        print(f"BŁĄD  {error}")
        return 1
    except OfferUnavailable as error:
        print("BŁĄD  Nie można sprawdzić oferty. Uruchom: docker compose up -d --wait")
        print(f"      potem: uv run python -m app.db migrate\n{error.__cause__}")
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
