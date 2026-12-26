import random
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import psycopg
import pytest

from app import cars
from app.cars import (
    CHOICES,
    Car,
    InvalidCriteria,
    Offer,
    OfferUnavailable,
    SearchCriteria,
    pick_from_each,
    pick_spread,
)
from app.db import read_offer, replace_cars
from voice_agent.config import PROJECT_ROOT

FULL_OFFER = PROJECT_ROOT / "db" / "local" / "cars_50.csv"
SUV = SearchCriteria(body_types=["SUV"])


@pytest.fixture
def offer(database, empty_database_url):
    database.commit()
    with Offer(empty_database_url) as offer:
        yield offer


def ids(found: list[Car]) -> list[int]:
    return [car.id for car in found]


@pytest.mark.parametrize(
    ("count", "expected"),
    [(0, []), (1, [0]), (2, [0, 1]), (3, [0, 1, 2]), (4, [0, 2, 3]), (14, [0, 7, 13])],
)
def test_spread_is_cheap_middle_and_expensive(count, expected):
    assert pick_spread(range(count)) == expected


def test_only_available_cars_are_found_from_cheapest(offer):
    result = offer.search(SUV)

    # 13 jest zarezerwowany, a pasuje do kryteriów.
    assert result.total == 6
    assert ids(result.cars) == [1, 4, 6]
    assert result.over_budget is None


@pytest.mark.parametrize("car_id", [13, 14])
def test_reserved_and_sold_cars_never_appear(offer, sample_cars, car_id):
    car = next(car for car in sample_cars if car["id"] == car_id)

    result = offer.search(SearchCriteria(brands=[car["brand"]], models=[car["model"]]))

    assert (result.cars, result.over_budget, result.total) == ([], None, 0)
    assert offer.get_car(car_id) is None


@pytest.mark.parametrize(
    ("max_price", "in_budget", "over_budget"),
    [
        (60_000, [1, 2, 3], 4),  # 60 000 zł mieści się w budżecie, a 63 000 zł w zapasie 5%
        (59_999, [1, 2], 3),  # zapas kończy się na 62 998 zł
        (57_142, [1, 2], None),  # zapas kończy się na 59 999 zł
        (57_143, [1, 2], 3),  # zapas kończy się na 60 000 zł
        (44_000, [], 1),  # nic w budżecie, ale jedno trochę droższe
        (20_000, [], None),
    ],
)
def test_budget_is_inclusive_and_one_dearer_car_is_separate(
    offer, max_price, in_budget, over_budget
):
    result = offer.search(SearchCriteria(body_types=["SUV"], max_price=max_price))

    assert ids(result.cars) == in_budget
    assert result.total == len(in_budget)
    assert (result.over_budget and result.over_budget.id) == over_budget


def test_car_at_63001_is_above_the_allowance(offer):
    criteria = SearchCriteria(body_types=["SUV"], max_price=60_000)

    # Bez auta za 63 000 zł następne kosztuje 63 001 zł.
    assert offer.search(criteria, {4}).over_budget is None


def test_dearer_car_meets_all_other_criteria(offer):
    criteria = SearchCriteria(body_types=["SUV"], fuels=["benzyna"], max_price=60_001)

    assert offer.search(criteria).over_budget.id == 5


def test_equal_prices_prefer_newer_then_lower_id(offer):
    assert ids(offer.search(SearchCriteria(max_price=33_000)).cars) == [8, 10, 9]


def test_show_others_never_repeats_until_the_list_ends(offer):
    shown: list[int] = []
    while found := ids(offer.search(SUV, shown).cars):
        assert not set(found) & set(shown)
        shown += found

    assert sorted(shown) == [1, 2, 3, 4, 5, 6]
    # Liczba pasujących pozwala odróżnić „to już wszystkie” od „nic nie pasuje”.
    assert offer.search(SUV, shown).total == 6


@pytest.mark.parametrize(
    ("criteria", "expected"),
    [
        (SearchCriteria(features=["nawigacja", "hak"]), [3, 7]),
        (SearchCriteria(body_types=["kombi", "minivan"]), [12, 7]),
        (SearchCriteria(fuels=["elektryczny"]), [11]),
        (SearchCriteria(min_power=177, drives=["4x4"]), [3, 6]),
        (SearchCriteria(brands=["Škoda"], max_mileage=60_000), [8]),
        (SearchCriteria(min_price=72_000, max_price=85_000), [7, 11]),
        (SearchCriteria(min_year=2018, colours=["czarny"]), [6]),
        (SearchCriteria(brands=["Škoda"], transmissions=["manualna"]), [8]),
    ],
)
def test_each_criterion_narrows_the_offer(offer, criteria, expected):
    assert ids(offer.search(criteria).cars) == expected


@pytest.mark.parametrize("field", [*CHOICES, "features"])
def test_unknown_value_is_an_error_with_a_hint(offer, field):
    with pytest.raises(InvalidCriteria, match=f"{field}: .*nieznane.*Dostępne: ") as error:
        offer.search(SearchCriteria(**{field: ["nieznane"]}))

    assert len(str(error.value).split("Dostępne: ")[1]) > 0


@pytest.mark.parametrize(
    ("criteria", "message"),
    [
        (SearchCriteria(min_price=2, max_price=1), "min_price jest większe"),
        (SearchCriteria(max_price=-1), "max_price nie może"),
        (SearchCriteria(min_year=-1), "min_year nie może"),
    ],
)
def test_impossible_numbers_are_errors(offer, criteria, message):
    with pytest.raises(InvalidCriteria, match=message):
        offer.search(criteria)


def test_car_has_all_fields_from_the_offer(offer, sample_cars):
    assert asdict(offer.get_car(11)) == sample_cars[10]
    assert offer.get_car(11).name == "BMW i3"
    assert offer.get_car(999) is None


def test_unreachable_database_is_not_an_empty_result(monkeypatch):
    monkeypatch.setattr(cars, "QUERY_TIMEOUT_S", 1)
    with Offer("postgresql://u:p@127.0.0.1:1/x") as offer:
        with pytest.raises(OfferUnavailable):
            offer.search(SUV)
        with pytest.raises(OfferUnavailable):
            offer.get_car(1)


def test_slow_query_is_stopped(database, empty_database_url, monkeypatch):
    monkeypatch.setattr(cars, "QUERY_TIMEOUT_S", 1)
    database.commit()
    with Offer(empty_database_url) as offer:
        database.execute("LOCK TABLE cars IN ACCESS EXCLUSIVE MODE")
        with pytest.raises(OfferUnavailable):
            offer.search(SUV)
        database.rollback()
        assert offer.search(SUV).total == 6


def test_search_works_again_after_lost_connections(database, offer):
    assert offer.search(SUV).total == 6
    database.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
        " WHERE datname = current_database() AND pid <> pg_backend_pid()"
    )

    assert offer.search(SUV).total == 6


@pytest.mark.parametrize(
    ("brands", "models", "expected"),
    [
        (["Škoda"], ["i3"], [8, 7, 11]),
        (["Škoda", "BMW"], ["i3"], [8, 7, 11]),
        ([], ["i3", "Kuga"], [4, 11]),
        (["Ford"], ["Kuga"], [4]),
    ],
)
def test_model_narrows_only_its_own_brand(offer, brands, models, expected):
    result = offer.search(SearchCriteria(brands=brands, models=models))

    assert ids(result.cars) == expected
    assert result.missing == []


def test_requested_car_that_does_not_fit_is_named(offer):
    criteria = SearchCriteria(brands=["Škoda"], models=["i3"], max_price=50_000)

    assert offer.search(criteria).missing == ["BMW i3"]
    # Gdy nic nie pasuje, mówi o tym już zwykła wskazówka.
    assert offer.search(replace(criteria, max_price=1_000)).missing == []


@pytest.mark.parametrize(
    ("sizes", "expected"),
    [
        ([5], [0, 2, 4]),
        ([5, 1], [0, 4, 100]),
        ([5, 5], [0, 4, 100]),
        ([5, 0, 5], [0, 4, 200]),
        ([1, 1, 5], [0, 100, 200]),
        ([5, 5, 5, 5], [0, 100, 200]),
        ([0, 0], []),
    ],
)
def test_cards_are_shared_between_requested_cars(sample_cars, sizes, expected):
    assert ids(pick_from_each(make_groups(sample_cars, sizes), set())) == expected


def test_show_others_reaches_every_requested_car(sample_cars):
    groups = make_groups(sample_cars, [5, 5, 5, 5])
    first = ids(pick_from_each(groups, set()))

    assert 300 in ids(pick_from_each(groups, first))
    shown: list[int] = []
    while found := ids(pick_from_each(groups, shown)):
        assert not set(found) & set(shown)
        shown += found
    assert len(shown) == 20


def make_groups(sample_cars, sizes: list[int]) -> list[list[Car]]:
    """Grupa nr 2 ma auta 200, 201… Droższe auto ma wyższy numer."""
    base = Car(**sample_cars[0])
    return [
        [replace(base, id=n * 100 + i, price_pln=n * 100 + i) for i in range(size)]
        for n, size in enumerate(sizes)
    ]


def matches(car: dict[str, Any], criteria: SearchCriteria, stock: list[dict[str, Any]]) -> bool:
    """Drugi, niezależny zapis reguł: bez budżetu i bez bazy."""
    narrowed = {other["brand"] for other in stock if other["model"] in criteria.models}
    return (
        car["status"] == "available"
        and all(
            not getattr(criteria, name) or car[column] in getattr(criteria, name)
            for name, column in CHOICES.items()
            if name not in ("brands", "models")
        )
        and (
            not (criteria.brands or criteria.models)
            or car["model"] in criteria.models
            or (car["brand"] in criteria.brands and car["brand"] not in narrowed)
        )
        and set(criteria.features) <= set(car["features"])
        and car["price_pln"] >= (criteria.min_price or 0)
        and car["year"] >= (criteria.min_year or 0)
        and (criteria.max_mileage is None or car["mileage_km"] <= criteria.max_mileage)
        and car["power_hp"] >= (criteria.min_power or 0)
    )


def random_criteria(rng: random.Random, stock: list[dict[str, Any]]) -> SearchCriteria:
    """Bierze wartości z losowych aut, żeby zestawy nie były prawie zawsze puste."""
    fields: dict[str, Any] = {}
    for name in rng.sample([*CHOICES], rng.randint(0, 2)):
        fields[name] = list({rng.choice(stock)[CHOICES[name]] for _ in range(rng.randint(1, 3))})
    if rng.random() < 0.3:
        fields["features"] = rng.sample(rng.choice(stock)["features"], 1)
    if rng.random() < 0.7:
        # Kwota tuż przy cenie prawdziwego auta sprawdza granice budżetu i zapasu.
        fields["max_price"] = rng.choice(stock)["price_pln"] * 100 // rng.choice([100, 103, 105])
    for name, column in (
        ("min_price", "price_pln"),
        ("min_year", "year"),
        ("max_mileage", "mileage_km"),
        ("min_power", "power_hp"),
    ):
        if rng.random() < 0.2:
            fields[name] = rng.choice(stock)[column]
    if fields.get("min_price", 0) > fields.get("max_price", 10**9):
        del fields["min_price"]
    return SearchCriteria(**fields)


@pytest.mark.parametrize(
    "path",
    [
        None,
        pytest.param(
            FULL_OFFER,
            marks=pytest.mark.skipif(
                not FULL_OFFER.is_file(), reason="pełnej oferty nie ma w repozytorium"
            ),
        ),
    ],
    ids=["zmyślone", "pełna oferta"],
)
def test_random_searches_match_independent_rules(
    database: psycopg.Connection, empty_database_url, sample_cars, path: Path | None
):
    stock = read_offer(path) if path else sample_cars
    replace_cars(database, stock)
    database.commit()
    rng = random.Random(20261225)
    not_empty = with_dearer = 0

    with Offer(empty_database_url) as offer:
        for _ in range(500):
            criteria = random_criteria(rng, stock)
            budget = criteria.max_price
            fitting = sorted(
                (car for car in stock if matches(car, criteria, stock)),
                key=lambda car: (car["price_pln"], -car["year"], car["id"]),
            )
            inside = [c["id"] for c in fitting if budget is None or c["price_pln"] <= budget]
            dearer = [
                car["id"]
                for car in fitting
                if budget is not None and budget * 100 < car["price_pln"] * 100 <= budget * 105
            ]

            result = offer.search(criteria)

            assert result.total == len(inside), criteria
            found = ids(result.cars)
            asked = len(criteria.brands) + len(criteria.models)
            if asked <= 1:
                assert found == pick_spread(inside), criteria
            assert found == [car_id for car_id in inside if car_id in found], criteria
            assert len(found) == min(3, len(inside)), criteria
            # Każda pasująca marka z pytania ma kartę, dopóki starcza miejsca.
            brands = {car["brand"] for car in fitting if car["id"] in inside}
            if asked and len(brands) <= 3 and not criteria.models:
                assert {car.brand for car in result.cars} == brands, criteria
            assert (result.over_budget and result.over_budget.id) == next(iter(dearer), None)
            not_empty += bool(inside)
            with_dearer += bool(dearer)

    # Test ma sens tylko wtedy, gdy losowanie naprawdę trafia w auta i w zapas.
    assert not_empty > 100
    assert with_dearer > 30


def test_preview_shows_cards_and_mentions(offer, empty_database_url, monkeypatch, capsys):
    monkeypatch.setattr(cars, "load_database_url", lambda: empty_database_url)

    assert cars.main() == 0
    output = capsys.readouterr().out
    assert "„SUV do 60 tysięcy” (pasuje: 3)" in output
    assert "wzmianka  Ford Kuga" in output
    assert "brak aut do pokazania" in output
