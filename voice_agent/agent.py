import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Literal

from livekit.agents import Agent, function_tool
from livekit.agents.llm import ToolError

from voice_agent.prompt import GREETING, build_instructions
from voice_agent.services import CAR_NAMES

OTHER_CAR = "inne auto"
# Model AI może wybrać tylko wartość z listy, więc w danych nie pojawi się zniekształcona nazwa.
CarName = Literal[(*CAR_NAMES, OTHER_CAR)]


@dataclass(frozen=True)
class TrialDetails:
    car: str
    name: str
    phone: str
    day: str
    time: str


def parse_details(
    car: str, name: str, phone: str, day: str, time: str, now: datetime
) -> TrialDetails:
    """Sprawdza dane przed zapisem. Komunikaty błędów czyta model AI."""
    if car not in (*CAR_NAMES, OTHER_CAR):
        raise ValueError("Auto spoza listy. Dopytaj o markę i model.")
    if not name.strip():
        raise ValueError("Brakuje imienia. Zapytaj o imię.")
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 11 and digits.startswith("48"):
        digits = digits[2:]
    if len(digits) != 9:
        raise ValueError("Numer telefonu musi mieć dziewięć cyfr. Poproś o cały numer.")
    try:
        parsed_day = date.fromisoformat(day)
        parsed_time = datetime.strptime(time, "%H:%M").time()
    except ValueError:
        raise ValueError("Nieprawidłowy dzień lub godzina. Dopytaj o termin.") from None
    if parsed_day < now.date():
        raise ValueError("Ten dzień już minął. Poproś o inny termin.")
    if datetime.combine(parsed_day, parsed_time) <= now:
        raise ValueError("Ta godzina już minęła. Poproś o późniejszą godzinę lub inny dzień.")
    return TrialDetails(
        car=car,
        name=name.strip(),
        phone=digits,
        day=parsed_day.isoformat(),
        time=parsed_time.strftime("%H:%M"),
    )


class DealerAgent(Agent):
    def __init__(self, clock: Callable[[], datetime] = datetime.now) -> None:
        self._clock = clock
        self.details: TrialDetails | None = None
        super().__init__(instructions=build_instructions(clock()))

    async def on_enter(self) -> None:
        self.session.say(GREETING)

    @function_tool
    async def save_details(self, car: CarName, name: str, phone: str, day: str, time: str) -> str:
        """Zapisuje dane jazdy próbnej. Użyj dopiero, gdy rozmówca potwierdzi powtórzone dane.

        Args:
            car: Auto z listy albo „inne auto”, gdy rozmówca chce auta spoza listy.
            name: Imię rozmówcy w mianowniku.
            phone: Dziewięć cyfr numeru telefonu, bez spacji.
            day: Dzień w formacie RRRR-MM-DD.
            time: Godzina w formacie GG:MM.
        """
        try:
            self.details = parse_details(car, name, phone, day, time, self._clock())
        except ValueError as error:
            raise ToolError(str(error)) from None
        # Tylko na ekran: w próbie dane klienta nie trafiają na dysk.
        print(f"\nDANE: {json.dumps(asdict(self.details), ensure_ascii=False)}\n")
        return "Dane przyjęte w próbie. Podziękuj i pożegnaj się. Nie obiecuj rezerwacji."
