import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any, Literal

from livekit.agents import (
    Agent,
    FlushSentinel,
    ModelSettings,
    function_tool,
    llm,
)
from livekit.agents.llm import ToolError

from app.cars import (
    Car,
    InvalidCriteria,
    Offer,
    OfferUnavailable,
    SearchCriteria,
    format_number,
    format_price,
)
from voice_agent.price_guard import guard_prices, last_car, spoken_amounts
from voice_agent.prompt import FILLER, GREETING, build_instructions
from voice_agent.services import OFFER_MODELS

# Zamknięte listy z oferty: model AI nie może wymyślić wartości.
Brand = Literal[tuple(OFFER_MODELS)]
Model = Literal[tuple(dict.fromkeys(model for models in OFFER_MODELS.values() for model in models))]
BodyType = Literal["SUV", "kombi", "kompakt", "miejskie", "minivan", "sedan"]
Fuel = Literal["benzyna", "benzyna+LPG", "diesel", "elektryczny", "hybryda"]
Transmission = Literal["automatyczna", "manualna"]
Drive = Literal["4x4", "przedni", "tylny"]
Colour = Literal["biały", "czarny", "srebrny", "szary"]
Feature = Literal[
    "Bluetooth",
    "Isofix",
    "alufelgi",
    "asystent parkowania",
    "asystent pasa ruchu",
    "czujnik martwego pola",
    "czujniki parkowania przód",
    "czujniki parkowania tył",
    "dach panoramiczny",
    "elektrycznie regulowane fotele",
    "hak",
    "kamera cofania",
    "klimatyzacja automatyczna",
    "klimatyzacja czterostrefowa",
    "klimatyzacja dwustrefowa",
    "klimatyzacja manualna",
    "nawigacja",
    "podgrzewana szyba przednia",
    "podgrzewane fotele przednie",
    "podgrzewane fotele tylne",
    "relingi dachowe",
    "szyberdach",
    "tapicerka skórzana",
    "tempomat",
    "tempomat aktywny",
    "wyświetlacz HUD",
    "światła LED",
    "światła ksenonowe",
]

OFFER_ERROR = (
    "Nie można teraz sprawdzić oferty. Powiedz to klientowi i zaproponuj ponowną próbę za chwilę. "
    "Nie mów, że nic nie pasuje, i nie podawaj żadnych aut."
)


def describe(car: Car) -> dict[str, Any]:
    """Dane auta dla modelu AI. Liczby są gotowym tekstem do przepisania."""
    return {
        "id": car.id,
        "nazwa": car.name,
        "cena": format_price(car.price_pln),
        "wersja": car.version,
        "rocznik": car.year,
        "przebieg": f"{format_number(car.mileage_km)} kilometrów",
        "moc": f"{car.power_hp} koni mechanicznych",
        "paliwo": car.fuel,
        "skrzynia": car.transmission,
        "napęd": car.drive,
        "nadwozie": car.body_type,
        "kolor": car.colour,
        "wyposażenie": car.features,
    }


class DealerAgent(Agent):
    def __init__(
        self,
        offer: Offer,
        on_cards: Callable[[list[Car]], None],
        on_price_blocked: Callable[[], None],
    ) -> None:
        self._offer = offer
        self._on_cards = on_cards
        self._on_price_blocked = on_price_blocked
        # Auta, które agent dostał w tej rozmowie. Tylko ich ceny może podać.
        self._cars: dict[int, Car] = {}
        self._visible: list[Car] = []
        self._budgets: set[int] = set()
        self._criteria: SearchCriteria | None = None
        # Pokazane i wspomniane auta, osobno dla każdego zestawu wymagań.
        self._shown: dict[SearchCriteria, set[int]] = {}
        self._mentioned: set[SearchCriteria] = set()
        super().__init__(instructions=build_instructions())

    async def on_enter(self) -> None:
        self.session.say(GREETING)

    async def llm_node(
        self,
        chat_ctx: llm.ChatContext,
        tools: list[llm.Tool],
        model_settings: ModelSettings,
    ) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
        budgets = set(self._budgets)
        previous: tuple[Car, ...] | None = None
        for message in reversed(chat_ctx.messages()):
            text = message.text_content or ""
            if message.role == "user":
                budgets |= spoken_amounts(text)
            if previous is None and message.role in ("user", "assistant"):
                named, last = last_car(text, self._cars.values())
                previous = last if named else None
        # Przed szukaniem agent zawsze coś mówi, bo cisza trwałaby ponad 1,5 s.
        needs_filler = not chat_ctx.items or chat_ctx.items[-1].type != "function_call_output"
        reply = Agent.default.llm_node(self, chat_ctx, tools, model_settings)
        async for chunk in guard_prices(
            reply, self._cars.values(), budgets, previous or (), self._on_price_blocked
        ):
            if isinstance(chunk, str):
                needs_filler = needs_filler and not chunk.strip()
            elif needs_filler and isinstance(chunk, llm.ChatChunk):
                if chunk.delta and chunk.delta.tool_calls:
                    yield FILLER
                    yield FlushSentinel()
                    needs_filler = False
            yield chunk

    @function_tool
    async def search_cars(
        self,
        body_types: list[BodyType] | None = None,
        brands: list[Brand] | None = None,
        models: list[Model] | None = None,
        fuels: list[Fuel] | None = None,
        transmissions: list[Transmission] | None = None,
        drives: list[Drive] | None = None,
        colours: list[Colour] | None = None,
        features: list[Feature] | None = None,
        min_price: int | None = None,
        max_price: int | None = None,
        min_year: int | None = None,
        max_mileage: int | None = None,
        min_power: int | None = None,
        show_others: bool = False,
    ) -> str:
        """Szuka aut w ofercie i pokazuje klientowi ich karty. Podaj komplet aktualnych wymagań.

        Args:
            body_types: Rodzaje nadwozia. Wystarczy jedno z listy.
            brands: Marki. Wynik pokaże auta każdej z nich.
            models: Modele bez marki, np. „Kuga”. Markę podaj w brands.
            fuels: Rodzaje paliwa. „Hybryda” i „elektryczny” to osobne wartości.
            transmissions: Skrzynia biegów. „Automat” to automatyczna.
            drives: Napęd.
            colours: Kolory.
            features: Wyposażenie, które auto musi mieć w całości.
            min_price: Najniższa cena w złotych.
            max_price: Budżet klienta w złotych, np. 60000 dla „do 60 tysięcy”.
            min_year: Najstarszy rocznik.
            max_mileage: Największy przebieg w kilometrach.
            min_power: Najmniejsza moc w koniach mechanicznych.
            show_others: Prawda, gdy klient chce zobaczyć inne auta przy tych samych wymaganiach.
        """
        # Kolejność na liście nie zmienia wymagań, więc „pokaż inne” rozpozna ten sam zestaw.
        criteria = SearchCriteria(
            body_types=tuple(sorted(body_types or ())),
            brands=tuple(sorted(brands or ())),
            models=tuple(sorted(models or ())),
            fuels=tuple(sorted(fuels or ())),
            transmissions=tuple(sorted(transmissions or ())),
            drives=tuple(sorted(drives or ())),
            colours=tuple(sorted(colours or ())),
            features=tuple(sorted(features or ())),
            min_price=min_price,
            max_price=max_price,
            min_year=min_year,
            max_mileage=max_mileage,
            min_power=min_power,
        )
        if show_others and self._criteria and criteria == SearchCriteria():
            criteria = self._criteria
        shown = self._shown.get(criteria, set()) if show_others else set()
        try:
            result = await asyncio.to_thread(self._offer.search, criteria, frozenset(shown))
        except InvalidCriteria as error:
            raise ToolError(str(error)) from None
        except OfferUnavailable:
            raise ToolError(OFFER_ERROR) from None

        self._criteria = criteria
        self._budgets |= {price for price in (min_price, max_price) if price is not None}
        self._shown[criteria] = shown | {car.id for car in result.cars}
        # O trochę droższym aucie agent mówi raz, a nie przy każdym „pokaż inne”.
        dearer = None if show_others and criteria in self._mentioned else result.over_budget
        if dearer:
            self._mentioned.add(criteria)
        # Karta trochę droższego auta pojawi się, gdy agent o nim powie.
        self._show_cards([*result.cars, *([dearer] if dearer else [])])

        if result.cars and dearer:
            hint = (
                "Omów auta, a potem w osobnym zdaniu wspomnij o aucie trochę_droższe, z nazwą i "
                "ceną. Powiedz, że jest trochę ponad budżet."
            )
        elif result.cars:
            hint = "Omów auta."
        elif dearer:
            hint = (
                "Najpierw powiedz, że w tej kwocie nic nie ma. Potem wspomnij o aucie "
                "trochę_droższe, z nazwą i ceną."
            )
        elif result.total:
            hint = "Klient widział już wszystkie pasujące auta. Powiedz to i zapytaj, co zmienić."
        else:
            hint = "Nic nie pasuje. Powiedz to wprost i poproś o zmianę wymagań."
        if result.missing and not show_others:
            hint += f" Powiedz też, że przy tych wymaganiach nie ma: {', '.join(result.missing)}."
        answer = {
            "auta": [describe(car) for car in result.cars],
            "pasuje_razem": result.total,
            "wskazówka": hint,
        }
        if dearer:
            answer["trochę_droższe"] = describe(dearer)
        return json.dumps(answer, ensure_ascii=False)

    @function_tool
    async def show_car(self, car_id: int) -> str:
        """Pokazuje kartę jednego auta, o którym była już mowa w tej rozmowie.

        Args:
            car_id: Pole id auta z wyniku search_cars.
        """
        if car_id not in self._cars:
            raise ToolError("Tego auta nie było w rozmowie. Znajdź je przez search_cars.")
        try:
            car = await asyncio.to_thread(self._offer.get_car, car_id)
        except OfferUnavailable:
            raise ToolError(OFFER_ERROR) from None
        if car is None:
            name = self._cars.pop(car_id).name
            raise ToolError(f"{name} nie jest już dostępne. Powiedz to i zaproponuj inne auta.")
        # Powrót do auta z ekranu nie zabiera pozostałych kart. Strona sama przeniesie na nie ramkę.
        if car not in self._visible:
            self._show_cards([car])
        return json.dumps({"auto": describe(car)}, ensure_ascii=False)

    def _show_cards(self, cars: list[Car]) -> None:
        self._cars |= {car.id: car for car in cars}
        if cars:
            self._visible = cars
            self._on_cards(cars)
