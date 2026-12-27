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
# Auto droższe o więcej niż tyle procent proponujemy tylko wtedy, gdy nie ma innego.
FAR_OVER_BUDGET_PERCENT = 50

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

# Z czego klient może zrezygnować, od najłatwiejszego. Marka i model są na końcu, bo kto pyta
# o Superba, chce Superba. Budżet ma osobne miejsce: zaraz po pierwszej propozycji.
GIVE_UP = (
    *("min_price", "colours", "features", "min_year", "max_mileage", "min_power"),
    *("drives", "transmissions", "fuels", "body_types"),
)
NAMES = ("models", "brands")
MAX_NEAREST = 2
MAX_OTHERS = 6
# O ile mniej podobne jest auto z innym nadwoziem lub paliwem. 0.5 to tyle, co cena inna o połowę.
OTHER_BODY = 0.5
OTHER_FUEL = 0.25
# „Zamiast” łączy się z dopełniaczem: „diesel zamiast benzyny”. Test pilnuje, żeby była tu każda
# wartość z oferty, także nieodmienna.
INSTEAD_OF = {
    "benzyna": "benzyny",
    "benzyna+LPG": "benzyny z LPG",
    "diesel": "diesla",
    "elektryczny": "auta elektrycznego",
    "hybryda": "hybrydy",
    "SUV": "SUV-a",
    "kombi": "kombi",
    "kompakt": "kompaktu",
    "miejskie": "auta miejskiego",
    "minivan": "minivana",
    "sedan": "sedana",
    "automatyczna": "automatycznej",
    "manualna": "manualnej",
    "4x4": "4x4",
    "przedni": "przedniego",
    "tylny": "tylnego",
    "beżowy": "beżowego",
    "biały": "białego",
    "brązowy": "brązowego",
    "czarny": "czarnego",
    "czerwony": "czerwonego",
    "niebieski": "niebieskiego",
    "srebrny": "srebrnego",
    "szary": "szarego",
    "zielony": "zielonego",
    "złoty": "złotego",
    "żółty": "żółtego",
}
# Paliwo i nadwozie agent mówi bez nazwy pola: „to diesel zamiast hybrydy”.
SAID_AS = {
    "benzyna+LPG": "benzyna z LPG",
    "elektryczny": "auto elektryczne",
    "miejskie": "auto miejskie",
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
class NearCar:
    """Auto, które prawie pasuje. `unmet` to pola SearchCriteria, których nie spełnia."""

    car: Car
    unmet: tuple[str, ...]


@dataclass(frozen=True)
class SearchResult:
    """`total` liczy wszystkie pasujące auta w budżecie, także te już pokazane.

    `missing` to marki i modele z pytania, z których nic nie pasuje, choć pasują inne.
    `nearest` to najbliższe auta. Jest puste, gdy w budżecie pasuje choć jedno. Gdy nie pasuje
    żadne, trochę droższe auto jest właśnie tam, a nie w `over_budget`.
    `others` to podobne auta na listę pod kartami. Nie ma w nim aut z pozostałych pól.
    """

    cars: list[Car]
    over_budget: Car | None
    total: int
    missing: Sequence[str] = ()
    nearest: Sequence[NearCar] = ()
    others: Sequence[Car] = ()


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


def find_unmet(car: Car, failed: Collection[str], criteria: SearchCriteria) -> tuple[str, ...]:
    """Porządkuje warunki, których auto nie spełnia, i dodaje do nich budżet."""
    over = criteria.max_price is not None and car.price_pln > criteria.max_price
    return tuple(
        name
        for name in (*GIVE_UP, "max_price", *NAMES)
        if name in failed or (name == "max_price" and over)
    )


def missing_features(car: Car, criteria: SearchCriteria) -> list[str]:
    return [feature for feature in criteria.features if feature not in car.features]


def pick_nearest(
    near: Sequence[NearCar], criteria: SearchCriteria, shown: Collection[int]
) -> list[NearCar]:
    """Najwyżej dwa auta bez jednego wymagania albo jedno, gdy trzeba zmienić więcej.

    `near` jest od najtańszego auta, a `shown` to auta, o których klient już słyszał.
    """
    if not near:
        return []
    # Liczone razem z pokazanymi, żeby „pokaż inne” nie schodziło do coraz dalszych aut.
    fewest = min(len(one.unmet) for one in near)
    left = [one for one in near if len(one.unmet) == fewest and one.car.id not in shown]

    def is_far(one: NearCar) -> bool:
        limit = (criteria.max_price or 0) * (100 + FAR_OVER_BUDGET_PERCENT)
        return "max_price" in one.unmet and one.car.price_pln * 100 > limit

    if fewest > 1:
        # Auto droższe spełnia tu więcej życzeń niż auto w budżecie, więc idzie przed nim.
        def order(one: NearCar) -> tuple[bool, ...]:
            names = ("brands" in one.unmet, "models" in one.unmet)
            return (*names, is_far(one), "max_price" not in one.unmet)

        return sorted(left, key=order)[:1]

    closest = {
        "min_price": lambda car: -car.price_pln,
        "features": lambda car: len(missing_features(car, criteria)),
        "min_year": lambda car: -car.year,
        "max_mileage": lambda car: car.mileage_km,
        "min_power": lambda car: -car.power_hp,
    }

    def pick(names: Sequence[str]) -> list[NearCar]:
        groups = [[one for one in left if one.unmet == (name,)] for name in names]
        return [
            min(group, key=lambda one: closest.get(one.unmet[0], lambda car: 0)(one.car))
            for group in groups
            if group
        ]

    in_budget = pick(GIVE_UP)
    dearer = [one for one in pick(["max_price"]) if not (in_budget and is_far(one))]
    chosen = in_budget[:1] + dearer + in_budget[1:]
    return (chosen or pick(NAMES))[:MAX_NEAREST]


def is_within_allowance(car: Car, budget: int | None) -> bool:
    return budget is None or car.price_pln * 100 <= budget * (100 + OVER_BUDGET_PERCENT)


def pick_others(
    near: Sequence[NearCar], cards: Sequence[Car], budget: int | None, shown: Collection[int]
) -> list[Car]:
    """Auta na listę pod kartami: najpierw spełniające wymagania, potem podobne do kart.

    `near` to wszystkie dostępne auta, a `shown` to auta, które klient już widział.
    """
    if not cards:
        return []

    def distance(car: Car) -> float:
        """Do najbliższej karty: względna różnica ceny, inne nadwozie i inne paliwo."""
        return min(
            abs(car.price_pln - card.price_pln) / card.price_pln
            + OTHER_BODY * (car.body_type != card.body_type)
            + OTHER_FUEL * (car.fuel != card.fuel)
            for card in cards
        )

    def order(one: NearCar) -> tuple[bool, bool, float, int, int]:
        car = one.car
        misses = one.unmet not in ((), ("max_price",))
        return (misses, car.id in shown, distance(car), car.price_pln, car.id)

    on_cards = {car.id for car in cards}
    left = [
        one for one in near if one.car.id not in on_cards and is_within_allowance(one.car, budget)
    ]
    return [one.car for one in sorted(left, key=order)[:MAX_OTHERS]]


def describe_unmet(near: NearCar, criteria: SearchCriteria) -> str:
    """Mówi, czym auto różni się od wymagań, np. „napęd przedni zamiast 4x4”."""
    car = near.car

    def instead(label: str, value: str, wanted: Sequence[str]) -> str:
        names = " lub ".join(INSTEAD_OF.get(name, name) for name in wanted)
        return f"{label} {SAID_AS.get(value, value)} zamiast {names}"

    fuel = instead("to", car.fuel, criteria.fuels)
    if car.fuel == "benzyna" and list(criteria.fuels) == ["benzyna+LPG"]:
        fuel = "to benzyna bez LPG"
    elif car.fuel == "benzyna+LPG" and list(criteria.fuels) == ["benzyna"]:
        fuel = "to benzyna z LPG"

    texts = {
        "min_price": "cena poniżej dolnej kwoty klienta",
        "colours": instead("kolor", car.colour, criteria.colours),
        "features": f"brakuje wyposażenia: {', '.join(missing_features(car, criteria))}",
        "min_year": f"starszy rocznik {car.year}",
        "max_mileage": f"większy przebieg {format_number(car.mileage_km)} kilometrów",
        "min_power": f"mniejsza moc {car.power_hp} koni mechanicznych",
        "drives": instead("napęd", car.drive, criteria.drives),
        "transmissions": instead("skrzynia", car.transmission, criteria.transmissions),
        "fuels": fuel,
        "body_types": instead("to", car.body_type, criteria.body_types),
        "max_price": "cena powyżej budżetu",
        "models": "inny model tej marki",
        "brands": "inna marka",
    }
    return ", ".join(texts[name] for name in near.unmet)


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
        # Warunek każdego wymagania osobno. Te same warunki mówią potem, czego brakuje autu.
        conditions: dict[str, tuple[sql.Composable, list[Any]]] = {}
        for name, column in CHOICES.items():
            if name in ("brands", "models"):
                continue
            if wanted := getattr(criteria, name):
                condition = sql.SQL("{} = ANY(%s)").format(sql.Identifier(column))
                conditions[name] = (condition, [list(wanted)])
        if criteria.features:
            conditions["features"] = (sql.SQL("features @> %s"), [Jsonb(list(criteria.features))])
        for name, condition in LIMITS.items():
            if (limit := getattr(criteria, name)) is not None:
                conditions[name] = (condition, [limit])
        budget = criteria.max_price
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
                    names = sql.SQL("(brand = ANY(%s) OR model = ANY(%s))")
                    conditions["models"] = (names, [brands, list(criteria.models)])
                near = self._find_near(connection, conditions, criteria, {*brands, *narrowed})
        except psycopg.Error as error:
            raise OfferUnavailable from error

        in_budget = [one.car for one in near if not one.unmet]
        above = [
            one.car
            for one in near
            if one.unmet == ("max_price",)
            and is_within_allowance(one.car, budget)
            and one.car.id not in exclude_ids
        ]
        asked = {brand: [car for car in in_budget if car.brand == brand] for brand in brands}
        for brand, model in models:
            name = f"{brand} {model}"
            asked[name] = [car for car in in_budget if car.name == name]
        found = pick_from_each(list(asked.values()) or [in_budget], exclude_ids)
        over_budget = above[0] if above and in_budget else None
        nearest = [] if in_budget else pick_nearest(near, criteria, exclude_ids)
        cards = [*found, *([over_budget] if over_budget else []), *(one.car for one in nearest)]
        return SearchResult(
            cars=found,
            over_budget=over_budget,
            total=len(in_budget),
            missing=[name for name, cars in asked.items() if not cars] if in_budget else [],
            nearest=nearest,
            others=pick_others(near, cards, budget, exclude_ids),
        )

    @staticmethod
    def _find_near(
        connection: psycopg.Connection,
        conditions: dict[str, tuple[sql.Composable, list[Any]]],
        criteria: SearchCriteria,
        brands: Collection[str],
    ) -> list[NearCar]:
        """Wszystkie dostępne auta z listą niespełnionych wymagań, od najtańszego."""
        checks = [part for part, _ in conditions.values()]
        values = [value for _, group in conditions.values() for value in group]
        query = sql.SQL(
            "SELECT ARRAY[{}]::boolean[], {} FROM cars WHERE status = 'available'"
            " ORDER BY price_pln, year DESC, id"
        ).format(sql.SQL(", ").join(checks), CAR_FIELDS)
        near = []
        for passed, *fields in connection.execute(query, values):
            car = Car(*fields)
            failed = {name for name, ok in zip(conditions, passed, strict=True) if not ok}
            # Inna marka to większa zmiana niż inny model tej samej marki.
            if "models" in failed and car.brand not in brands:
                failed = failed - {"models"} | {"brands"}
            near.append(NearCar(car, find_unmet(car, failed, criteria)))
        return near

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
    ("SUV do 15 tysięcy", SearchCriteria(["SUV"], max_price=15_000)),
    (
        "SUV, diesel, automat, 4x4, do 50 tysięcy",
        SearchCriteria(*(["SUV"], (), (), ["diesel"], ["automatyczna"], ["4x4"]), max_price=50_000),
    ),
    (
        "Minivan, automat, od 2018 roku, do 40 tysięcy",
        SearchCriteria(
            ["minivan"], transmissions=["automatyczna"], min_year=2018, max_price=40_000
        ),
    ),
    ("Elektryczne kombi", SearchCriteria(["kombi"], fuels=["elektryczny"])),
    ("Škoda Superb do 60 tysięcy", SearchCriteria(models=["Superb"], max_price=60_000)),
    (
        "BMW, kombi, benzyna, 4x4",
        SearchCriteria(["kombi"], brands=["BMW"], fuels=["benzyna"], drives=["4x4"]),
    ),
    (
        "Elektryczny SUV do 30 tysięcy",
        SearchCriteria(["SUV"], fuels=["elektryczny"], max_price=30_000),
    ),
)


def print_result(title: str, result: SearchResult, criteria: SearchCriteria) -> None:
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
    for near in result.nearest:
        print(
            f"  zamiast   {line(near.car)}\n            różnica: {describe_unmet(near, criteria)}"
        )
    for car in result.others:
        print(f"  lista     {line(car)}")


def main() -> int:
    try:
        with Offer(load_database_url()) as offer:
            for title, criteria in EXAMPLES:
                result = offer.search(criteria)
                print_result(title, result, criteria)
                if result.total > 3:
                    shown = {car.id for car in result.cars}
                    others = offer.search(criteria, shown)
                    print_result(f"{title}”, potem „pokaż inne", others, criteria)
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
