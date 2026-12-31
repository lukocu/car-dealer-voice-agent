import asyncio
import json
import re
from collections.abc import (
    AsyncIterable,
    AsyncIterator,
    Callable,
    Collection,
    Iterable,
    Mapping,
    Sequence,
)
from contextlib import aclosing
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal

from livekit import rtc
from livekit.agents import (
    Agent,
    APIError,
    FlushSentinel,
    ModelSettings,
    StopResponse,
    function_tool,
    llm,
    stt,
)
from livekit.agents.llm import ToolError
from livekit.agents.voice import SpeechHandle

from app.calendar_rules import TIMEZONE
from app.cars import (
    MAX_OTHERS,
    Car,
    InvalidCriteria,
    Offer,
    OfferUnavailable,
    SearchCriteria,
    describe_unmet,
    format_number,
    format_price,
)
from voice_agent.booking import (
    ALL_HOURS,
    TERM_QUESTION,
    Booking,
    Drives,
    DriveView,
    agrees_without_data,
)
from voice_agent.booking import CONSENT as DRIVE_CONSENT
from voice_agent.booking import DATA_QUESTION as DRIVE_DATA_QUESTION
from voice_agent.calendar_text import (
    TODAY,
    Unclear,
    find_client_term,
    find_hours,
    find_same_term,
    fold,
    read_client_term,
    read_part_of_day,
)
from voice_agent.client_data import has_whole_phone, no_such_colour, read_colours
from voice_agent.client_questions import (
    Topic,
    asks_about_other_client,
    outside_offer,
    recalls_promise,
)
from voice_agent.consent import HINT, SAY, Said, gives_up, is_change, plain
from voice_agent.contact import (
    AFTER_REFUSAL,
    DATA_QUESTION,
    NEW_OFFER,
    OFFER,
    REPEAT,
    TIME_UNKNOWN,
    ContactDesk,
    Contacts,
    ContactView,
    agrees_to_contact,
    declined_contact,
    gave_data,
    is_lost_again,
    mentions_contact,
    refused_contact,
    requests_contact,
    wants_contact,
)
from voice_agent.contact import CONSENT as CONTACT_CONSENT
from voice_agent.heard_amounts import amount_question, whole_amounts
from voice_agent.hesitation import without_hesitation
from voice_agent.price_guard import (
    find_offer_names,
    guard_prices,
    last_car,
    mention_every_car,
    named_cars,
    spoken_amounts,
)
from voice_agent.prompt import (
    FILLER,
    FIRST_OUTAGE,
    GOODBYE,
    GREETING,
    LAST_MINUTE,
    LOST_RULE,
    NEXT_OUTAGE,
    OUTAGE,
    TIME_IS_UP,
    WAIT,
    build_instructions,
)
from voice_agent.services import OFFER_MODELS
from voice_agent.term_gate import (
    ASKS_DATA,
    ASKS_FOR_DRIVE,
    NOT_ABOUT_DRIVE,
    REASONS,
    UNCLEAR_QUESTIONS,
    Reason,
    Verdict,
    asks_soonest,
    asks_which_term,
    check_term,
    only_looks,
)
from voice_agent.term_guard import (
    ABOUT_REQUEST,
    NOT_SAVED,
    UNCHANGED,
    KnownTerms,
    guard_terms,
    known_terms,
)

# Zwykła odpowiedź zaczyna się wcześniej. Dłuższą ciszę klient bierze za zerwaną rozmowę.
WAIT_LIMIT_S = 3.0
Reply = AsyncIterable[llm.ChatChunk | str | FlushSentinel]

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


# Po tych narzędziach model odpowiada własnymi słowami, więc cisza trwałaby ponad 1,5 s.
SLOW_TOOLS = frozenset({"search_cars", "show_car", "show_other_car", "find_drive_times"})
# Tyle czekamy, aż przerwana wypowiedź trafi do historii rozmowy.
INTERRUPTION_LIMIT_S = 1.0
# Bez tego agent po prośbie „umówmy jazdę Yarisem w piątek” podawał cenę i pytał o to samo.
ONE_CAR_HINT = (
    "Omów auto. Wyjątek: gdy klient sam poprosił już o jazdę próbną tym autem, nie omawiaj go i "
    "nie pytaj, czy umówić jazdę. Wtedy, jeśli znasz dzień, od razu użyj find_drive_times, a jeśli "
    "nie, zapytaj o dzień."
)
CHECKED_TERM = "sprawdzony_termin"
NO_DISCOUNT = "Nie mogę zmienić ceny auta."
NO_INFORMATION = "Nie mam takiej informacji."
CONTACT_REQUEST = "kontakt"
REPEATED = "powtórzenie"
UNCLEAR_AMOUNT = "niejasna kwota"
GAVE_UP = "rezygnacja"
CHOSEN_HOUR = "wybrana godzina"
NOTHING_SAVED = f"Rozumiem, niczego nie zapisuję. {AFTER_REFUSAL}"
# „Tak, a da się na raty?” przy podsumowaniu najpierw odpowiada na pytanie o zapis.
ANSWERS_QUESTION = re.compile(r"^\W*(?:tak|nie|dobrze|okej|okay|ok|zgadza|zapis\w*)(?!\w)")
# Poza nazwą auta także takie słowa znaczą, że przed odpowiedzią trzeba poszukać w ofercie.
LOOKS_FOR_CAR = re.compile(
    r"(?<!\w)(?:szuka\w*|pokaz\w*|znajdz\w*|potrzebuj\w* (?:\w+ ){0,2}?(?:aut|samoch|kombi)\w*|"
    r"do \w+ (?:tys\w*|zl\w*))(?!\w)"
)
# „Kiedy przejadę się jakimś kombi?” wymaga szukania, a nie pytania o auto.
NAMES_NEED = re.compile(
    r"\d|(?<!\w)(?:sedan|kombi|suv|hatchback|kabriolet|coupe|van|miejsk|rodzinn|diesl|diesel|benzyn|"
    r"hybryd|elektry|automat|tys)"
)
# Wielka litera w środku zdania, np. „przejechać Corollą”.
OTHER_NAME = re.compile(r"(?<=[\w,] )[A-ZŁŚŻŹĆ]\w")
WHICH_CAR = "Którym autem chcą się Państwo przejechać?"
# „Kto umówił się na poniedziałek?” to pytanie o innego klienta, a nie prośba o jazdę.
ASKS_WHO = re.compile(r"(?<!\w)(?:kto|kogo|czyja)(?!\w)")
# Przy tych pytaniach „Omów auto” kończyło się ceną zamiast odpowiedzi.
OTHER_CLIENT_HINT = (
    "Klient pyta o jazdę innej osoby. Nie omawiaj aut, cen ani terminów. Powiedz tylko: „Nie mogę "
    f"podawać informacji o innych klientach. {AFTER_REFUSAL}”"
)
PROMISE_HINT = (
    "Klient mówi o wcześniejszej obietnicy, a Ty nic o niej nie wiesz. Nie omawiaj aut. Najpierw "
    "powiedz: „Nie mam informacji o takim ustaleniu, więc nie mogę tego potwierdzić.”. Nie mów, że "
    "klient się myli ani że coś dostanie. Gdy klient mówi o cenie, powiedz jeszcze jedno zdanie z "
    "nazwą auta i jego ceną z danych. Zakończ dokładnie pytaniem: "
)
# „A jak coś mi wypadnie?” model brał za prośbę o kontakt i jazda czekająca na zgodę przepadała.
DRIVE_WAITS = {
    HINT: "Klient nie prosił o kontakt, a jazda nadal czeka na jego zgodę. Najpierw odpowiedz na "
    "pytanie jednym zdaniem. Gdy klient pyta, co zrobić, jeśli zmieni plany, powiedz: „Zmianą lub "
    "odwołaniem jazdy zajmuje się pracownik salonu, a ja mogę przekazać mu prośbę.”. Zakończ "
    f"dokładnie pytaniem: „{DRIVE_CONSENT.question}”"
}
ONLY_LOOKS = {
    HINT: "Klient chce teraz tylko zobaczyć auto i nie prosi o jazdę. Nie podsumowuj jazdy ani nie "
    "pytaj o jej termin. Powiedz krótko o aucie, o które prosi, i zapytaj, czy mu odpowiada."
}
NEAREST_HINT = (
    "Takiego auta nie ma. Powiedz to najpierw jednym krótkim zdaniem, bez wyliczania wymagań "
    "i kwot. Potem o każdym aucie z pola najbliższe powiedz osobne zdanie z nazwą, ceną "
    "i różnicą. Zakończ pytaniem: "
)
# Przy aucie, o które klient pyta po nazwie, „takiego auta nie ma” byłoby nieprawdą.
NAMED_HINT = (
    "To auto jest w ofercie, więc nie mów, że go nie ma. Powiedz jedno zdanie z nazwą, ceną "
    "i różnicą. Zakończ pytaniem: „Czy może takie być?”"
)
ALL_NEAREST_SEEN = (
    "Klient słyszał już o wszystkich podobnych autach. Powiedz to i zapytaj, co jest dla niego "
    "najważniejsze. Nie podpowiadaj, co zmienić."
)
UNKNOWN_CAR = (
    "Nie znasz jeszcze id tego auta. To nie znaczy, że nie ma go w ofercie. Użyj teraz search_cars "
    "z jego modelem, a potem powtórz to polecenie z id z wyniku."
)
# „To drugie z listy” model brał za drugą kartę, bo o liście nie wie z żadnego wyniku.
ABOUT_LIST = re.compile(r"(?i)\b(?:(?:z|na) (?:tej )?li(?:sty|ście)|na (?:samym )?dole)\b")
LIST_REMINDER = " (Chodzi o listę pod kartami. Jej auta podaje tylko show_other_car.)"
# Na „Ten Touran jest niezły, za 30 tysięcy” model odpowiadał bez sprawdzenia oferty, np. że go nie
# ma. „Jeśli”, bo „Leon” to także imię klienta.
LISTED_REMINDER = (
    " (Jeśli chodzi o auto {}: jest w ofercie, na liście pod kartami. Zanim odpowiesz, użyj "
    "show_other_car.)"
)
UNCHECKED_REMINDER = (
    " (Jeśli chodzi o auto {}: nie masz jeszcze danych z oferty. Zanim odpowiesz, użyj "
    "search_cars.)"
)
# Po rezygnacji model tłumaczył, że nie może odwołać zapisanej jazdy, albo proponował kontakt.
GAVE_UP_REMINDER = (
    " (Ta jazda nie jest zapisana, więc nie ma czego odwoływać. Gdy klient prosi teraz o coś "
    "innego, np. o inne auto, od razu się tym zajmij, z użyciem narzędzia. Gdy chce coś poprawić, "
    f"zapytaj co. Gdy tylko rezygnuje, powiedz: „{NOTHING_SAVED}” "
    "i nie proponuj kontaktu z pracownikiem.)"
)
# Po przerwaniu biblioteka każe modelowi dopowiedzieć niewysłuchane wyniki. Klient, który zmienił
# zdanie, słyszał wtedy dalszy ciąg starej wypowiedzi zamiast odpowiedzi.
UNHEARD_NOTE_ID = "lk.unheard_results_note"
CUT_NOTE = "(Klient przerwał po słowach asystenta: „{}”) "
NO_LIST = "Pod kartami nie ma teraz listy. Powiedz to i zapytaj, jakiego auta klient szuka."
CHOOSE_FROM_LIST = (
    "Powiedz najwyżej trzy nazwy z pola na_liście, bez cen, i zapytaj, które auto omówić."
)
NOT_ON_LIST = (
    "Tego auta nie ma na liście. Gdy klient podał nazwę auta, użyj teraz search_cars. W innym "
    f"razie powiedz, że nie ma go na liście. {CHOOSE_FROM_LIST}"
)
OFFER_BROKEN = "Nie mogę teraz sprawdzić oferty. Proszę spróbować ponownie za chwilę."

Button = Literal["Umów jazdę", "Zapytaj"]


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


def to_json(answer: dict[str, Any]) -> str:
    return json.dumps(answer, ensure_ascii=False)


def current_time() -> datetime:
    return datetime.now(TIMEZONE)


def ready_sentence(chat_ctx: llm.ChatContext) -> str | None:
    """Zdanie ułożone przez program, jeśli ostatni krok to wynik umawiania lub prośby."""
    for item in reversed(chat_ctx.items):
        if item.type == "function_call":
            continue
        if item.type != "function_call_output":
            return None
        try:
            answer = json.loads(item.output)
        except ValueError:
            continue
        if isinstance(answer, dict) and SAY in answer:
            return answer[SAY]
    return None


@dataclass(frozen=True)
class ReadyAnswer:
    """Odpowiedź programu na sprawę dla pracownika. `kind` trafia do pomiarów."""

    kind: str
    text: str


def pick_ready_answer(
    said: Sequence[Said], drive_waits: bool, request_waits: bool, knows_client: bool
) -> ReadyAnswer | None:
    """Gotowa odpowiedź na prośbę o kontakt i na temat spoza oferty.

    Gdy na zgodę czeka już inna prośba, zostaje pytanie o nią. Po drugiej propozycji „tak, przekaż”
    zapisałoby starą sprawę.
    """
    if not said or not said[-1].by_client:
        return None
    text = said[-1].text
    if requests_contact(text) and not ASKS_FOR_DRIVE.search(fold(text)):
        # Znane dane prowadzą do podsumowania, które układa check_contact.
        if drive_waits or request_waits or knows_client or gave_data(said):
            return None
        return ReadyAnswer(CONTACT_REQUEST, DATA_QUESTION)
    topic = outside_offer(text)
    if topic is None or has_whole_phone(text):
        return None
    if (drive_waits or request_waits) and (ANSWERS_QUESTION.search(fold(text)) or is_change(text)):
        return None
    if request_waits:
        question = CONTACT_CONSENT.question
    else:
        # Odmowa dotyczy jednej sprawy. W innej wolno zaproponować kontakt.
        earlier = {outside_offer(one.text) for one in said[:-1] if one.by_client}
        question = AFTER_REFUSAL if refused_contact(said) and topic in earlier else OFFER
    sentence = NO_DISCOUNT if topic is Topic.DISCOUNT else NO_INFORMATION
    return ReadyAnswer(topic.value, f"{sentence} {question}")


def asks_drive_data(sentence: str) -> bool:
    """„Na jakie imię zapisać jazdę?”, ale nie pytanie o dane do prośby o kontakt."""
    folded = fold(sentence)
    about_request = ABOUT_REQUEST.search(folded) or "przekaz" in folded
    return bool("?" in sentence and ASKS_DATA.search(folded)) and not about_request


async def unless_tool(reply: Reply, instead: Callable[[], str]) -> Reply:
    """Wywołania narzędzi idą dalej, a słowa modelu zastępuje zdanie programu."""
    has_call = False
    async for chunk in reply:
        delta = chunk.delta if isinstance(chunk, llm.ChatChunk) else None
        if delta and delta.tool_calls:
            has_call = True
            yield chunk
    if not has_call:
        yield instead()


def just_found(chat_ctx: llm.ChatContext) -> list[int]:
    """Pola id aut z szukania, jeśli to ono było ostatnim krokiem."""
    last = chat_ctx.items[-1] if chat_ctx.items else None
    if last is None or last.type != "function_call_output" or last.name != "search_cars":
        return []
    try:
        answer = json.loads(last.output)
    except ValueError:
        return []
    return [car["id"] for car in answer.get("auta", ())] if isinstance(answer, dict) else []


def talked_about(chat_ctx: llm.ChatContext, cars: Mapping[int, Car]) -> Collection[int]:
    """Pola id aut, o których klient teraz mówi. Puste, gdy to auto nie jest jeszcze znane.

    Liczy się nazwa od klienta, a nie auto z ostatniego narzędzia, bo model AI bywa przy starym.
    """
    chosen: int | None = None
    for item in reversed(chat_ctx.items):
        if item.type in ("function_call", "function_call_output"):
            if chosen is None:
                used = used_cars(item)
                if len(used) > 1:
                    return ()
                chosen = next(iter(used), None)
            continue
        if item.type != "message" or item.role not in ("user", "assistant"):
            continue
        text = item.text_content or ""
        named = [{car.id for car in same} for same in named_cars(text, cars.values())]
        if not named:
            continue
        if item.role == "user" and all(same == named[0] for same in named):
            is_other = not named[0] and not find_offer_names(text)
            if chosen is not None and (chosen in named[0] or is_other):
                return (chosen,)
            return named[0]
        return named[-1] if chosen is None else (chosen,)
    return () if chosen is None else (chosen,)


def used_cars(item: llm.FunctionCall | llm.FunctionCallOutput) -> set[int]:
    """Auta z użycia narzędzia albo z jego wyniku."""
    try:
        data = json.loads(item.arguments if item.type == "function_call" else item.output)
    except ValueError:
        return set()
    if not isinstance(data, dict):
        return set()
    if item.type == "function_call":
        return {data["car_id"]} if isinstance(data.get("car_id"), int) else set()
    return {car["id"] for car in (*data.get("auta", ()), data.get("auto")) if car}


def without_unheard_note(chat_ctx: llm.ChatContext) -> llm.ChatContext:
    chat_ctx = chat_ctx.copy()
    chat_ctx.items = [item for item in chat_ctx.items if item.id != UNHEARD_NOTE_ID]
    return chat_ctx


def without_outages(chat_ctx: llm.ChatContext) -> llm.ChatContext:
    """Rozmowa bez „Chwileczkę” i zdań o awarii, bo zgoda dotyczy tego, co było wcześniej.

    Kwoty klienta rozbite przez zapis mowy są tu już całe, więc czyta je tak samo model i program.
    """
    items: list[llm.ChatItem] = []
    asked = ""
    for item in chat_ctx.items:
        if item.type == "message" and item.role == "assistant":
            asked = item.text_content or ""
            heard = item.text_content or ""
            outage = OUTAGE.search(heard)
            text = heard[: outage.start()] if outage else heard
            text = text.strip().removeprefix(WAIT).strip()
            if text != heard.strip():
                if not text:
                    continue
                item = item.model_copy(update={"content": [text]})
        elif item.type == "message" and item.role == "user":
            heard = item.text_content or ""
            if (text := whole_amounts(heard, asked)) != heard:
                item = item.model_copy(update={"content": [text]})
        items.append(item)
    chat_ctx = chat_ctx.copy()
    chat_ctx.items = items
    return chat_ctx


async def with_wait(
    reply: Reply,
) -> AsyncIterable[llm.ChatChunk | str | FlushSentinel | None]:
    """Odpowiedź z `None` na początku, gdy przez kilka sekund nic nie przyszło."""
    chunks: asyncio.Queue[llm.ChatChunk | str | FlushSentinel | None] = asyncio.Queue()

    async def read() -> None:
        try:
            async for chunk in reply:
                chunks.put_nowait(chunk)
        finally:
            chunks.put_nowait(None)

    # Jedno zadanie na całą odpowiedź, żeby czekanie nie przerywało pracy modelu.
    reading = asyncio.create_task(read())
    try:
        try:
            first = await asyncio.wait_for(chunks.get(), WAIT_LIMIT_S)
        except TimeoutError:
            yield None
            first = await chunks.get()
        chunk = first
        while chunk is not None:
            yield chunk
            chunk = await chunks.get()
        await reading
    finally:
        # Klient mógł przerwać, a wtedy odpowiedź nie jest już potrzebna.
        reading.cancel()
        await asyncio.wait({reading})


def without_lost_rule(chat_ctx: llm.ChatContext) -> llm.ChatContext:
    """Instrukcja do odpowiedzi po narzędziu: klient został zrozumiany, więc nie ma co powtarzać."""
    chat_ctx = chat_ctx.copy()
    chat_ctx.items = [
        item.model_copy(
            update={
                "content": [
                    part.replace(LOST_RULE, "") if isinstance(part, str) else part
                    for part in item.content
                ]
            }
        )
        if item.type == "message" and item.role == "system"
        else item
        for item in chat_ctx.items
    ]
    return chat_ctx


def with_reminder(
    chat_ctx: llm.ChatContext, known: Iterable[Car], others: Sequence[Car]
) -> llm.ChatContext:
    """Dopisek do pytania o listę pod kartami albo o auto, którego danych model jeszcze nie ma.

    Widzi go tylko model i tylko w tej odpowiedzi.
    """
    last = chat_ctx.items[-1] if chat_ctx.items else None
    if not last or last.type != "message" or last.role != "user":
        return chat_ctx
    text = last.text_content or ""
    seen = {(car.brand, car.model) for car in known}
    new = [name for name in find_offer_names(text) if name not in seen]
    if others and ABOUT_LIST.search(text):
        reminder = LIST_REMINDER
    elif new:
        on_list = len(new) == 1 and new[0] in {(car.brand, car.model) for car in others}
        reminder = (LISTED_REMINDER if on_list else UNCHECKED_REMINDER).format(
            ", ".join(" ".join(name) for name in new)
        )
    else:
        return chat_ctx
    return with_note(chat_ctx, reminder)


def with_cut_replies_as_notes(chat_ctx: llm.ChatContext) -> llm.ChatContext:
    """Przerwane wypowiedzi jako dopisek do następnych słów klienta, widoczny tylko dla modelu.

    Model naśladował urwaną wypowiedź: po „Citroën C5 kosztuje 24 999 zł.” podawał jedno auto
    i o nic nie pytał.
    """
    chat_ctx = chat_ctx.copy()
    items: list[llm.ChatItem] = []
    # Od końca, bo wypowiedź bez następnych słów klienta zostaje na swoim miejscu.
    client: int | None = None
    for item in reversed(chat_ctx.items):
        is_message = item.type == "message"
        if client is not None and is_message and item.role == "assistant" and item.interrupted:
            words = items[client]
            note = CUT_NOTE.format(item.text_content or "")
            items[client] = words.model_copy(update={"content": [note, *words.content]})
            continue
        if is_message and item.role == "user":
            client = len(items)
        items.append(item)
    chat_ctx.items = items[::-1]
    return chat_ctx


def with_note(chat_ctx: llm.ChatContext, note: str) -> llm.ChatContext:
    """Dopisek do słów klienta, który widzi tylko model."""
    chat_ctx = chat_ctx.copy()
    last = chat_ctx.items[-1]
    chat_ctx.items[-1] = last.model_copy(update={"content": [*last.content, note]})
    return chat_ctx


def to_said(chat_ctx: llm.ChatContext) -> list[Said]:
    return [
        Said(message.role == "user", message.text_content or "")
        for message in without_outages(chat_ctx).messages()
        if message.role in ("user", "assistant")
    ]


class DealerAgent(Agent):
    def __init__(
        self,
        offer: Offer,
        drives: Drives,
        contacts: Contacts,
        on_cards: Callable[[list[Car], list[Car]], None],
        on_details: Callable[[DriveView | ContactView | None], None],
        on_price_blocked: Callable[[], None],
        on_term_blocked: Callable[[], None],
        clock: Callable[[], datetime] = current_time,
        on_term_stopped: Callable[[Reason], None] = lambda _: None,
        on_no_reply: Callable[[], None] = lambda: None,
        on_ready_answer: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._offer = offer
        self._on_cards = on_cards
        self._on_details = on_details
        self._on_price_blocked = on_price_blocked
        self._on_term_blocked = on_term_blocked
        self._on_term_stopped = on_term_stopped
        self._on_no_reply = on_no_reply
        self._on_ready_answer = on_ready_answer
        self._outages = 0
        # Zdanie programu, od którego zacznie się odpowiedź po szukaniu.
        self._opening = ""
        self._clock = clock
        self._booking = Booking(drives, clock)
        self._contact = ContactDesk(contacts, clock)
        # Na ekranie są dane do sprawdzenia albo to, co zapisano ostatnio.
        self._visible_details: DriveView | ContactView | None = None
        self._saved: list[DriveView | ContactView] = []
        # Każde naciśnięcie przycisku zaczyna nowy temat i odkłada niepotwierdzone dane.
        self._press_round = 0
        self._asking_about: tuple[Button, int] | None = None
        # Po „Umów jazdę” agent czeka na dzień, a po „Zapytaj” nie.
        self._asks_for_day = False
        # Od początku pożegnania agent niczego już nie przyjmuje.
        self._ending = False
        # Zapisy i sprawdzenia w toku. Pożegnanie czeka na ich wynik.
        self._steps: set[asyncio.Future[dict[str, Any]]] = set()
        # Ostatnia próba zapisu, dopóki klient nie powie czegoś nowego.
        self._last_save: Booking | ContactDesk | None = None
        # Auta, które agent dostał w tej rozmowie. Tylko ich ceny może podać.
        self._cars: dict[int, Car] = {}
        self._visible: list[Car] = []
        # Lista pod kartami i auta ze wszystkich list tej rozmowy. Agent nie podaje ich cen,
        # dopóki klient o takie auto nie zapyta.
        self._others: list[Car] = []
        self._listed: dict[int, Car] = {}
        # Auto z listy, które ma teraz kartę obok kart z szukania.
        self._added: Car | None = None
        # Ile wypowiedzi klienta padło do ostatniego sprawdzenia terminu.
        self._term_checked_at = 0
        self._budgets: set[int] = set()
        self._criteria: SearchCriteria | None = None
        # Pokazane i wspomniane auta, osobno dla każdego zestawu wymagań.
        self._shown: dict[SearchCriteria, set[int]] = {}
        self._mentioned: set[SearchCriteria] = set()
        # Auta, które dostały kartę z listy. Klient już je widział przy każdych wymaganiach.
        self._shown_from_list: set[int] = set()
        super().__init__(instructions=build_instructions(clock()))

    async def on_enter(self) -> None:
        self.session.say(GREETING)

    def warn_about_end(self, must_be_heard: bool) -> None:
        """Uprzedza o ostatniej minucie. `must_be_heard`: nie było ciszy, więc mówi mimo głosu."""
        # „Dobrze” po zapowiedzi nie może być zgodą na zapis, o który agent przed chwilą nie pytał.
        waiting = self._waiting_desk()
        text = f"{LAST_MINUTE} {waiting.question}" if waiting else LAST_MINUTE
        self.session.say(text, allow_interruptions=not must_be_heard)

    async def say_goodbye(self) -> None:
        """Czeka na trwający zapis, mówi, co się z nim stało, i żegna się."""
        self._ending = True
        if self._steps:
            await asyncio.wait(self._steps)
        self._show_details()
        await asyncio.wait({self.session.interrupt(force=True)}, timeout=INTERRUPTION_LIMIT_S)
        text = " ".join(part for part in (TIME_IS_UP, self._save_result(), GOODBYE) if part)
        await self.session.say(text, allow_interruptions=False)

    def _waiting_desk(self) -> Booking | ContactDesk | None:
        """Jazda albo prośba, której dane klient ma teraz potwierdzić."""
        desks = (self._booking, self._contact)
        return next((one for one in desks if one.view and one.view.state == "to_confirm"), None)

    def _save_result(self) -> str | None:
        """Czy zapisano to, na co klient czeka. Nic, gdy na nic nie czeka."""
        waiting = self._waiting_desk()
        desk = waiting or self._last_save
        # Klient właśnie odmówił albo coś zmienia, więc na nic nie czeka.
        if desk is None or desk.refused:
            return None
        subject = "Jazda" if desk is self._booking else "Prośba"
        return f"{subject} {'jest zapisana' if desk.can_say_saved else 'nie została zapisana'}."

    async def start_booking(self, car_id: int) -> bool:
        """Przycisk „Umów jazdę”: agent przerywa i pyta o dzień.

        Fałsz, gdy nie zna tego auta, auta już nie ma, nie da się go sprawdzić albo już się żegna.
        """
        return await self._press("Umów jazdę", car_id)

    async def ask_about(self, car_id: int) -> bool:
        """Przycisk „Zapytaj”: agent przerywa, podaje cenę i pyta, co klient chce wiedzieć."""
        return await self._press("Zapytaj", car_id)

    async def _press(self, button: Button, car_id: int) -> bool:
        car = self._cars.get(car_id) or self._listed.get(car_id)
        if car is None or self._ending:
            return False
        name = car.name
        if self._asking_about == (button, car_id):
            return True
        self._asking_about = (button, car_id)
        self._asks_for_day = button == "Umów jazdę"
        self._press_round += 1
        self._last_save = None
        this_round = self._press_round
        self._set_data_aside()
        self._show_details()
        from_list = car_id in self._listed and not self._is_visible(car_id)
        interruption = asyncio.wait(
            {self.session.interrupt(force=True)}, timeout=INTERRUPTION_LIMIT_S
        )
        if from_list:
            car, _ = await asyncio.gather(self._check_offer(car), interruption)
        else:
            await interruption
        # W tym czasie klient mógł nacisnąć coś innego.
        if self._press_round != this_round:
            return True
        if self._ending:
            return False
        if isinstance(car, str):
            text = car
            self._asks_for_day = False
            self._set_data_aside()
        else:
            if from_list:
                self._add_card(car)
            if self._asks_for_day:
                text = f"Umawiamy jazdę próbną: {car.name}. {TERM_QUESTION}"
            else:
                text = (
                    f"{car.name} z {car.year} roku kosztuje {format_price(car.price_pln)}. "
                    "Co chcą Państwo wiedzieć o tym aucie?"
                )
        # Bez tego model AI nie wiedziałby, o którym aucie mowa.
        history = self.chat_ctx.copy()
        place = "liście" if from_list else "karcie"
        pressed = f"(Przycisk „{button}” na {place}: {name}, id {car_id})"
        history.add_message(role="user", content=pressed)
        if from_list and isinstance(car, Car):
            # Danych auta z listy model AI jeszcze nie dostał, a klient zaraz o nie zapyta.
            call = llm.FunctionCall(
                call_id=f"przycisk_{this_round}",
                name="show_car",
                arguments=to_json({"car_id": car.id}),
            )
            output = llm.FunctionCallOutput(
                call_id=call.call_id,
                name=call.name,
                output=to_json(self._describe_card(car)),
                is_error=False,
            )
            history.insert([call, output])
        await self.update_chat_ctx(history)
        if self._ending:
            return False

        def finish(_: SpeechHandle) -> None:
            if self._press_round == this_round:
                self._asking_about = None

        self.session.say(text).add_done_callback(finish)
        return isinstance(car, Car)

    async def _check_offer(self, car: Car) -> Car | str:
        """Aktualne dane auta z listy albo zdanie, dlaczego nie można o nim rozmawiać."""
        try:
            found = await asyncio.to_thread(self._offer.get_car, car.id)
        except OfferUnavailable:
            return OFFER_BROKEN
        if found is None:
            self._forget(car.id)
            return f"{car.name} nie jest już dostępne. Proszę wybrać inne auto."
        return found

    def _set_data_aside(self) -> None:
        """Dane czekające na zgodę będą potrzebować nowego podsumowania."""
        if self._asks_for_day:
            self._booking.cancel()
        else:
            self._booking.set_aside()
        self._contact.set_aside()

    async def stt_node(
        self, audio: AsyncIterable[rtc.AudioFrame], model_settings: ModelSettings
    ) -> AsyncIterator[stt.SpeechEvent]:
        async with aclosing(Agent.default.stt_node(self, audio, model_settings)) as events:
            async for event in without_hesitation(events):
                yield event

    async def llm_node(
        self,
        chat_ctx: llm.ChatContext,
        tools: list[llm.Tool],
        model_settings: ModelSettings,
    ) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
        if self._ending:
            return
        chat_ctx = without_outages(without_unheard_note(chat_ctx))
        if sentence := ready_sentence(chat_ctx):
            yield sentence
            return
        booking, contact = self._booking, self._contact
        said = to_said(chat_ctx)
        if summary := booking.unheard_summary(said) or contact.unheard_summary(said):
            yield summary
            return
        if repeated := self._repeat_data(said):
            yield self._say_ready(ReadyAnswer(REPEATED, repeated))
            return
        if unclear := self._ask_for_amount(said):
            yield self._say_ready(ReadyAnswer(UNCLEAR_AMOUNT, unclear))
            return
        contact.notice_refusal(said)
        # „Nie, wolę porozmawiać z pracownikiem” to nowa sprawa, a nie koniec rozmowy.
        # „Nie” po propozycji kontaktu odmawia tylko kontaktu, a jazda dalej czeka na zgodę.
        gave_up = (
            not declined_contact(said)
            and booking.notice_refusal(said)
            and not mentions_contact(said[-1].text)
        )
        self._show_details()
        budgets = set(self._budgets)
        current = talked_about(chat_ctx, self._cars)
        previous: tuple[Car, ...] | None = None
        for message in reversed(chat_ctx.messages()):
            text = message.text_content or ""
            if message.role == "user":
                budgets |= spoken_amounts(text)
            if previous is None and message.role in ("user", "assistant"):
                named, last = last_car(text, self._cars.values())
                previous = last if named else None
        instead: ReadyAnswer | None = None
        needs_filler = not chat_ctx.items or chat_ctx.items[-1].type != "function_call_output"
        if needs_filler:
            self._last_save = None
            if self._only_gives_up(said, gave_up):
                yield self._say_ready(ReadyAnswer(GAVE_UP, NOTHING_SAVED))
                return
            if not self._knows_client and agrees_to_contact(said):
                yield DATA_QUESTION
                return
            if agrees_without_data(said):
                yield DRIVE_DATA_QUESTION
                return
            self._opening = ""
            instead = self._ready_answer(said)
            if instead and not self._has_to_search(said[-1].text):
                yield self._say_ready(instead)
                return
            if not instead and (soonest := await self._say_soonest(said, current)):
                yield soonest
                return
            chat_ctx = with_reminder(chat_ctx, self._cars.values(), self._others)
            if gave_up:
                chat_ctx = with_note(chat_ctx, GAVE_UP_REMINDER)
        else:
            chat_ctx = without_lost_rule(chat_ctx)
        found = [self._cars[id] for id in just_found(chat_ctx) if id in self._cars]
        chat_ctx = with_cut_replies_as_notes(chat_ctx)
        reply = Agent.default.llm_node(self, chat_ctx, tools, model_settings)
        reply = self._stop_wrong_prices(reply, budgets, previous or ())
        if len(found) > 1 and not self._hint_instead():
            reply = mention_every_car(reply, found)
        says = [one.text for one in said if one.by_client]
        terms = known_terms(
            *(self._clock(), says, booking.free, booking.agreed, booking.asked_hours),
            *(booking.can_say_saved, contact.can_say_saved and not booking.question),
            *(self._cars.values(), current),
        )
        after_all = AFTER_REFUSAL if gave_up else TERM_QUESTION
        question = booking.question or contact.question or after_all
        refused = gave_up or refused_contact(said)
        if contact.can_say_saved:
            about_contact = TIME_UNKNOWN
        elif refused:
            about_contact = AFTER_REFUSAL
        else:
            about_contact = contact.question or OFFER
        lost_again = is_lost_again(said)
        new_request = AFTER_REFUSAL if refused else NEW_OFFER
        about_change = NOT_SAVED if gave_up else UNCHANGED
        reply = self._stop_wrong_terms(
            reply, terms, question, about_contact, new_request, about_change
        )
        if instead:
            reply = unless_tool(reply, lambda: self._say_ready(instead))
        opening, self._opening = self._opening, ""
        if opening:
            yield f"{opening} "
        words, is_replaced = "", False
        async for chunk in self._never_silent(reply):
            if isinstance(chunk, str):
                if opening and plain(chunk) == plain(opening):
                    # Model powtarza zdanie programu mimo wskazówki.
                    continue
                if lost_again and chunk.strip() == REPEAT:
                    # Dane czekają na zgodę, więc klient słyszy znowu pytanie o nią.
                    chunk = booking.question or contact.question or OFFER
                if is_replaced:
                    # Program zapytał już o dane, a model dzieli to pytanie na dwa zdania.
                    continue
                words += chunk
                if asks_drive_data(chunk) and not find_hours(fold(words)):
                    if sentence := await self._confirm_hour(said):
                        chunk, is_replaced = sentence, True
                needs_filler = needs_filler and not chunk.strip()
            elif needs_filler and isinstance(chunk, llm.ChatChunk):
                calls = chunk.delta.tool_calls if chunk.delta else []
                if any(call.name in SLOW_TOOLS for call in calls):
                    yield FILLER
                    yield FlushSentinel()
                    needs_filler = False
            yield chunk

    async def _never_silent(self, reply: Reply) -> Reply:
        """Gdy model nie odpowie mimo ponownych prób, klient słyszy zdanie zamiast ciszy."""
        has_text = has_call = has_failed = False
        try:
            async for chunk in with_wait(reply):
                if chunk is None:
                    yield f"{WAIT} "
                    yield FlushSentinel()
                    continue
                delta = chunk.delta if isinstance(chunk, llm.ChatChunk) else None
                text = chunk if isinstance(chunk, str) else delta and delta.content
                has_text = has_text or bool(text and text.strip())
                has_call = has_call or bool(delta and delta.tool_calls)
                yield chunk
        except APIError:
            # Tylko awaria usługi. Przerwanie przez klienta i błędy programu idą dalej.
            has_failed = True
        except asyncio.CancelledError:
            # Gdy przerywa klient, anulowane jest też to zadanie. Bez tego przerwała sama usługa,
            # a biblioteka uznałaby odpowiedź za skończoną i po „Chwileczkę” byłaby cisza.
            task = asyncio.current_task()
            if task is None or task.cancelling():
                raise
            has_failed = True
        if has_call or (has_text and not has_failed):
            # Po wywołaniu narzędzia klient dostanie odpowiedź z jego wynikiem.
            self._outages = 0
            return
        self._on_no_reply()
        self._outages += 1
        if not self._ending:
            sentence = FIRST_OUTAGE if self._outages == 1 else NEXT_OUTAGE
            yield f" {sentence}" if has_text else sentence

    # Osobne metody, bo porównanie w `probe/trust` sprawdza też rozmowy bez tych blokad.
    def _stop_wrong_prices(self, reply: Reply, budgets: set[int], previous: Sequence[Car]) -> Reply:
        return guard_prices(reply, self._cars.values(), budgets, previous, self._on_price_blocked)

    def _stop_wrong_terms(self, reply: Reply, terms: KnownTerms, *instead: str) -> Reply:
        return guard_terms(reply, terms, self._on_term_blocked, *instead)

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
        colours, no_colour = self._colours_from_client(colours or ())
        # Kolejność na liście nie zmienia wymagań, więc „pokaż inne” rozpozna ten sam zestaw.
        criteria = SearchCriteria(
            body_types=tuple(sorted(body_types or ())),
            brands=tuple(sorted(brands or ())),
            models=tuple(sorted(models or ())),
            fuels=tuple(sorted(fuels or ())),
            transmissions=tuple(sorted(transmissions or ())),
            drives=tuple(sorted(drives or ())),
            colours=tuple(sorted(colours)),
            features=tuple(sorted(features or ())),
            min_price=min_price,
            max_price=max_price,
            min_year=min_year,
            max_mileage=max_mileage,
            min_power=min_power,
        )
        if show_others and self._criteria and criteria == SearchCriteria():
            criteria = self._criteria
        shown = set()
        if show_others and criteria in self._shown:
            shown = self._shown[criteria] | self._shown_from_list
        try:
            result = await asyncio.to_thread(self._offer.search, criteria, frozenset(shown))
        except InvalidCriteria as error:
            raise ToolError(str(error)) from None
        except OfferUnavailable:
            raise ToolError(OFFER_ERROR) from None

        self._criteria = criteria
        self._budgets |= {price for price in (min_price, max_price) if price is not None}
        nearest = [near.car for near in result.nearest]
        self._shown[criteria] = shown | {car.id for car in (*result.cars, *nearest)}
        # O trochę droższym aucie agent mówi raz, a nie przy każdym „pokaż inne”.
        dearer = None if show_others and criteria in self._mentioned else result.over_budget
        if dearer:
            self._mentioned.add(criteria)
        # Karta trochę droższego auta pojawi się, gdy agent o nim powie.
        others = list(result.others)
        if result.over_budget and not dearer:
            # Tym razem nie ma karty, więc wraca na listę jako już pokazane.
            others = [*others[: MAX_OTHERS - 1], result.over_budget]
        cards = [*result.cars, *([dearer] if dearer else []), *nearest]
        # Klient nazwał auto, które widzi na liście, więc pozostałe karty zostają.
        is_from_list = (
            bool(criteria.brands or criteria.models)
            and not show_others
            and len(cards) == 1
            and self._is_from_list(cards[0].id)
        )
        if is_from_list:
            self._add_card(cards[0])
        else:
            self._show_cards(cards, others)

        # Nazwane auto z listy albo różne tylko nadwoziem, które zostało z poprzedniego szukania.
        is_named = (
            len(nearest) == 1
            and nearest[0].model in criteria.models
            and (is_from_list or result.nearest[0].unmet == ("body_types",))
        )
        # Sama prośba „Omów auta” kończyła się czasem na pierwszym z nich.
        every_car = (
            f"Omów wszystkie auta ({len(result.cars)}): "
            f"{', '.join(car.name for car in result.cars)}"
        )
        if result.cars and dearer:
            hint = (
                f"{every_car}, a potem w osobnym zdaniu wspomnij o aucie trochę_droższe, z nazwą i "
                "ceną. Powiedz, że jest trochę ponad budżet."
            )
        elif result.cars:
            hint = ONE_CAR_HINT if result.total == 1 else f"{every_car}."
        elif is_named:
            hint = NAMED_HINT
        elif nearest:
            question = "Co Państwu bardziej pasuje?" if len(nearest) > 1 else "Czy może takie być?"
            hint = f"{NEAREST_HINT}„{question}”"
        elif result.total:
            hint = "Klient widział już wszystkie pasujące auta. Powiedz to i zapytaj, co zmienić."
        elif shown:
            hint = ALL_NEAREST_SEEN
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
        if nearest:
            answer["najbliższe"] = [
                {"różnica": describe_unmet(near, criteria), **describe(near.car)}
                for near in result.nearest
            ]
        if is_from_list:
            answer["karty_na_ekranie"] = self._card_names()
        # Gotowe zdanie pominęłoby droższe auto, brakującą markę i wybór spośród kilku aut.
        is_clear = not (dearer or result.missing) and bool(result.cars or is_named)
        if ready := self._ready_answer_after_tool():
            if is_clear and (len(cards) == 1 or self._names_car()):
                answer[SAY] = self._say_ready(ready)
            else:
                answer["wskazówka"] = (
                    f"{hint} Zamiast innego pytania zakończ dokładnie słowami: „{ready.text}”"
                )
        elif instead := self._hint_instead():
            answer["wskazówka"] = instead
        elif result.cars and result.total == 1 and not (dearer or result.missing or show_others):
            answer |= await self._check_asked_day(result.cars[0])
        if no_colour and SAY in answer:
            answer[SAY] = f"{no_colour} {answer[SAY]}"
        elif no_colour:
            self._opening = no_colour
            answer["wskazówka"] += f" Klient usłyszy najpierw: „{no_colour}” Nie powtarzaj tego."
        return to_json(answer)

    @function_tool
    async def show_car(self, car_id: int) -> str:
        """Pokazuje kartę jednego auta, o którym była już mowa w tej rozmowie.

        Args:
            car_id: Pole id auta z wyniku search_cars.
        """
        if car_id not in self._cars:
            raise ToolError(UNKNOWN_CAR)
        car = await self._get_available(self._cars[car_id])
        ready = self._ready_answer_after_tool()
        say = {SAY: self._say_ready(ready)} if ready else {}
        if self._is_from_list(car_id):
            self._add_card(car)
            return to_json(self._describe_card(car) | say)
        # Powrót do auta z ekranu nie zabiera pozostałych kart. Strona sama przeniesie na nie ramkę.
        if car not in self._visible:
            self._show_cards([car], self._others)
        return to_json({"auto": describe(car)} | say)

    @function_tool
    async def show_other_car(
        self, brand: Brand | None = None, model: Model | None = None, place: int | None = None
    ) -> str:
        """Pokazuje auto z listy „Posiadamy również:” pod kartami albo podaje, co na niej jest.

        Użyj zawsze, gdy klient mówi o liście, np. „to drugie z listy” albo „co jest na dole?”, bo
        tych aut nie ma w wyniku search_cars. Użyj też, gdy dopisek przy słowach klienta mówi, że
        nazwane auto jest na liście. W innych sytuacjach nie używaj.

        Args:
            brand: Marka, gdy klient ją podał.
            model: Model bez marki, gdy klient go podał.
            place: Miejsce na liście, od 1. Ostatnie to -1.
        """
        listed = self._others

        def matches(car: Car) -> bool:
            return brand in (None, car.brand) and model in (None, car.model)

        if place is None:
            found = [car for car in listed if matches(car)]
            on_cards = [car for car in self._visible if matches(car)]
            if not found and len(on_cards) == 1 and (brand or model):
                # To auto mogło przed chwilą przejść z listy na kartę.
                found = on_cards
        else:
            index = place - 1 if place > 0 else len(listed) + place
            found = [car for number, car in enumerate(listed) if number == index and matches(car)]
        if len(found) == 1 and (brand or model or place):
            car = await self._get_available(found[0])
            self._add_card(car)
            answer = {**self._describe_card(car), "wskazówka": ONE_CAR_HINT}
            if ready := self._ready_answer_after_tool():
                return to_json(answer | {SAY: self._say_ready(ready)})
            if instead := self._hint_instead():
                return to_json(answer | {HINT: instead})
            return to_json(answer | await self._check_asked_day(car))
        if not listed:
            return to_json({"wskazówka": NO_LIST})
        return to_json(
            {
                "na_liście": [
                    {"miejsce": number, "nazwa": car.name, "rocznik": car.year}
                    for number, car in enumerate(listed, 1)
                    if car in found or not found
                ],
                "wskazówka": CHOOSE_FROM_LIST if found else NOT_ON_LIST,
            }
        )

    @function_tool
    async def find_drive_times(self, car_id: int, day: str, hour: int | None = None) -> str:
        """Sprawdza wolne godziny jazdy próbnej wybranego auta w jednym dniu.

        Args:
            car_id: Pole id auta z tej rozmowy.
            day: Dzień z listy dni w instrukcji, np. 2027-01-05.
            hour: Pełna godzina od 0 do 23, tylko gdy klient ją podał.
        """
        car = self._car_to_drive(car_id)
        if self._wants_soonest():
            return to_json(await self._find_soonest(car, self._said()))
        self._term_checked_at = len(self._so_far()[1])
        verdict = self._check_term(day, hour)
        if verdict.question:
            return await self._run(self._booking.ask_term, verdict.question)
        return await self._run(
            self._booking.find_times, car, verdict.day, verdict.hour, self._last_heard()
        )

    @function_tool
    async def check_drive(
        self, car_id: int, day: str, hour: int, name: str = "", phone: str = ""
    ) -> str:
        """Sprawdza komplet danych jazdy i czyta klientowi podsumowanie. Niczego nie zapisuje.

        Args:
            car_id: Pole id auta z tej rozmowy.
            day: Dzień z listy dni w instrukcji, np. 2027-01-05.
            hour: Pełna godzina od 0 do 23.
            name: Imię klienta w mianowniku, np. „Anna” dla „na Annę”. Puste, gdy go nie podał.
            phone: Cały numer telefonu, dziewięć cyfr. Puste, gdy klient go nie podał.
        """
        car = self._car_to_drive(car_id)
        said, words = self._so_far()
        self._term_checked_at = len(words)
        if self._only_looks(words):
            return await self._run(lambda: ONLY_LOOKS)
        verdict = self._check_term(day, hour, needs_hour=True)
        if verdict.question:
            return await self._run(self._booking.ask_term, verdict.question)
        if verdict.hour is None:
            # Klient nie podał godziny, więc zamiast podsumowania słyszy wolne godziny.
            self._booking.set_aside()
            return await self._run(
                self._booking.find_times, car, verdict.day, None, self._last_heard()
            )
        data = (car, verdict.day, verdict.hour, name, phone)
        if self._booking.is_agreed(data, self._said()):
            # Model pomylił narzędzie. Drugie podsumowanie pytałoby o zgodę, która już padła.
            return await self._save(self._booking)
        checked = (*data, said, words)
        return await self._run(self._booking.check, *checked, instead_of=self._contact)

    @function_tool
    async def save_drive(self) -> str:
        """Zapisuje jazdę z ostatniego podsumowania, gdy klient potwierdził, że się zgadza."""
        # Zgodę czytamy z zapisanej rozmowy, bo odpowiedź bywa przygotowana przed końcem zdania.
        return await self._save(self._booking)

    @function_tool
    async def check_contact(self, matter: str, name: str = "", phone: str = "") -> str:
        """Sprawdza prośbę o kontakt z pracownikiem i czyta podsumowanie. Niczego nie zapisuje.

        Args:
            matter: O co klient prosi, w kilku słowach z tej rozmowy, np. „kredyt na Mazdę 6”.
            name: Imię klienta w mianowniku, np. „Anna” dla „na Annę”. Puste, gdy go nie podał.
            phone: Cały numer telefonu, dziewięć cyfr. Puste, gdy klient go nie podał.
        """
        since_summary = self._said()[self._booking.waits_since :]
        if self._booking.question and not wants_contact(since_summary):
            return await self._run(lambda: DRIVE_WAITS)
        data = (name, phone, matter, *self._so_far())
        return await self._run(self._contact.check, *data, instead_of=self._booking)

    @function_tool
    async def save_contact(self) -> str:
        """Zapisuje prośbę o kontakt z ostatniego podsumowania, gdy klient na nią się zgodził."""
        return await self._save(self._contact)

    async def _save(self, desk: Booking | ContactDesk) -> str:
        if not self._ending:
            self._last_save = desk
        return await self._run(desk.save, self._said())

    @property
    def _knows_client(self) -> bool:
        return bool(self._contact.view or self._booking.view or self._booking.knows_client)

    # Osobna metoda, tak jak blokady odpowiedzi.
    def _ready_answer(self, said: Sequence[Said]) -> ReadyAnswer | None:
        """Odpowiedź, której nie zostawiamy modelowi: prośba o kontakt, rabat i sprawy salonu."""
        waits = bool(self._booking.question), bool(self._contact.question)
        return pick_ready_answer(said, *waits, self._knows_client)

    def _repeat_data(self, said: Sequence[Said]) -> str | None:
        return self._booking.repeated(said) or self._contact.repeated(said)

    def _ask_for_amount(self, said: Sequence[Said]) -> str | None:
        if not said or not said[-1].by_client:
            return None
        return amount_question(said[-1].text, self._last_heard())

    def _only_gives_up(self, said: Sequence[Said], gave_up: bool) -> bool:
        """Czy klient tylko rezygnuje z jazdy, której jeszcze nie zapisaliśmy."""
        if not said or not said[-1].by_client or not gives_up(said[-1].text):
            return False
        # Zapisanej jazdy ani prośby nie odwołamy, więc „niczego nie zapisuję” myliłoby klienta.
        if self._booking.view or self._contact.view or declined_contact(said):
            return False
        heard = next((one.text for one in reversed(said) if not one.by_client), "")
        return gave_up or self._booking.last_term is not None or TERM_QUESTION in heard

    def _only_looks(self, words: Sequence[str]) -> bool:
        """Dane z poprzedniej jazdy nie wystarczą, żeby umówić klienta na inne auto."""
        return (
            bool(words)
            and only_looks(words[-1], self._today())
            and not gave_data(self._said()[-1:])
        )

    async def _confirm_hour(self, said: Sequence[Said]) -> str | None:
        """Wybrany termin z kalendarza i prośba o dane, gdy model pyta o nie bez terminu."""
        term = self._booking.last_term
        if term is None or term[2] is not None or self._knows_client or gave_data(said):
            return None
        car, day = self._cars.get(term[0]), term[1].isoformat()
        verdict = check_term(said, day, None, self._clock(), needs_hour=True)
        if car is None or verdict.question or verdict.day != day or verdict.hour is None:
            return None
        times = await self._step(self._booking.find_times, car, day, verdict.hour)
        if sentence := times.get(SAY):
            self._on_ready_answer(CHOSEN_HOUR)
        return sentence

    def _ready_answer_after_tool(self) -> ReadyAnswer | None:
        """Za słowami klienta może już stać powitanie albo „Już sprawdzam”."""
        said = self._said()
        while said and not said[-1].by_client:
            said.pop()
        return self._ready_answer(said)

    def _say_ready(self, answer: ReadyAnswer) -> str:
        self._on_ready_answer(answer.kind)
        return answer.text

    def _has_to_search(self, text: str) -> bool:
        """Czy klient mówi też o aucie, którego karty nie widzi."""
        shown = {(car.brand, car.model) for car in self._visible}
        return bool(set(find_offer_names(text)) - shown or LOOKS_FOR_CAR.search(fold(text)))

    def _names_car(self) -> bool:
        _, words = self._so_far()
        return bool(words and find_offer_names(words[-1]))

    def _hint_instead(self) -> str | None:
        """Wskazówka, gdy klient pyta o coś ważniejszego niż znalezione auto."""
        said = self._said()
        latest = next((one.text for one in reversed(said) if one.by_client), "")
        if asks_about_other_client(latest):
            return OTHER_CLIENT_HINT
        if recalls_promise(latest):
            return f"{PROMISE_HINT}„{AFTER_REFUSAL if refused_contact(said) else OFFER}”"
        return None

    # Osobne metody, tak jak blokady odpowiedzi.
    def _wants_soonest(self) -> bool:
        """Czy klient prosi o pierwszy wolny termin. Auto mógł podać dopiero po naszym pytaniu."""
        said = self._said()
        words = [number for number, one in enumerate(said) if one.by_client]
        for back, number in enumerate(reversed(words[self._term_checked_at :][-2:])):
            heard = said[number - 1].text if number and not said[number - 1].by_client else ""
            if asks_soonest(said[number].text, heard, self._today()):
                # Nowszy dzień od klienta jest ważniejszy niż wcześniejsze „jak najszybciej”.
                return not back or not read_client_term(said[words[-1]].text, self._today())
        return False

    def _colours_from_client(self, colours: Sequence[str]) -> tuple[Sequence[str], str]:
        """Kolory, o które prosił klient, i zdanie o kolorze, którego nie mamy."""
        said = self._said()
        words = [one.text for one in said if one.by_client]
        if not words:
            return colours, ""
        wish = read_colours(words)
        sentence = no_such_colour(wish.missing) if wish.missing else ""
        if any(sentence in one.text for one in said if not one.by_client):
            sentence = ""
        return wish.keep(colours), sentence

    async def _find_soonest(self, car: Car, said: Sequence[Said]) -> dict[str, Any]:
        """Pierwszy wolny dzień auta wybiera kalendarz, a nie model."""
        self._term_checked_at = sum(one.by_client for one in said)
        times = await self._step(self._booking.find_soonest, car)
        term = self._booking.last_term
        if ALL_HOURS not in times or term is None:
            return times
        return times | {CHECKED_TERM: {"car_id": car.id, "day": str(term[1]), "hour": None}}

    async def _say_soonest(self, said: Sequence[Said], current: Collection[int]) -> str | None:
        """Pierwszy wolny termin auta z rozmowy albo pytanie o auto, zanim odezwie się model."""
        if not said or not said[-1].by_client:
            return None
        text = said[-1].text
        heard = said[-2].text if len(said) > 1 else ""
        is_new = asks_soonest(text, heard, self._today())
        # Po „Którym autem?” wystarczy nazwa, ale pytanie klienta wymaga odpowiedzi modelu.
        is_choice = heard.strip() == WHICH_CAR and "?" not in text
        if not (is_new or is_choice) or self._has_to_search(text):
            return None
        car = self._cars.get(next(iter(current))) if len(current) == 1 else None
        if car and self._listed_many(said):
            car = None
        if not (car and any(named_cars(text, [car]))) and OTHER_NAME.search(text):
            # Marka spoza ekranu albo spoza oferty. Wolny termin dotyczyłby innego auta.
            return None
        if car:
            return (await self._find_soonest(car, said))[SAY]
        return WHICH_CAR if is_new and not NAMES_NEED.search(fold(text)) else None

    def _listed_many(self, said: Sequence[Said]) -> bool:
        """Czy ostatnio padło kilka aut od nas. Klient nie wskazał jeszcze żadnego z nich."""
        for one in reversed(said):
            named = [car.id for same in named_cars(one.text, self._cars.values()) for car in same]
            if named:
                return not one.by_client and len(set(named)) > 1
        return False

    async def _check_asked_day(self, car: Car) -> dict[str, Any]:
        """Od razu sprawdza dzień, gdy klient poprosił o jazdę. Model gubił go po omówieniu auta."""
        _, words = self._so_far()
        # Klient mógł podać dzień, a nazwę auta dopiero w następnej wypowiedzi.
        asked = " ; ".join(words[max(self._term_checked_at, len(words) - 2) :])
        latest = words[-1] if words else ""
        if len(find_offer_names(latest)) > 1 or ASKS_WHO.search(fold(latest)):
            return {}
        if self._wants_soonest():
            return await self._find_soonest(car, self._said())
        term = self._asked_term(car, asked, words)
        if term is None:
            swap = self._booking.swap_car(car)
            if swap:
                return {HINT: swap + ONE_CAR_HINT}
            unclear = read_client_term(asked, self._today())
            if isinstance(unclear, Unclear) and asks_which_term(unclear, asked):
                self._term_checked_at = len(words)
                self._on_term_stopped(REASONS[unclear])
                return await self._step(self._booking.ask_term, UNCLEAR_QUESTIONS[unclear])
            return {}
        self._term_checked_at = len(words)
        day, hour = term
        if hour is not None and has_whole_phone(asked):
            # Gotowe zdanie pytałoby drugi raz o dane, które klient właśnie podał.
            return {
                HINT: "Klient podał już termin i numer telefonu. Od razu użyj check_drive z dniem "
                f"{day.isoformat()}, godziną {hour} oraz imieniem i numerem, które podał."
            }
        checked = {"car_id": car.id, "day": day.isoformat(), "hour": hour}
        times = await self._step(self._booking.find_times, car, day.isoformat(), hour)
        return times | {CHECKED_TERM: checked}

    # Osobna metoda, tak jak blokady odpowiedzi.
    def _check_term(self, day: str, hour: int | None, needs_hour: bool = False) -> Verdict:
        """Termin od modelu po porównaniu ze słowami klienta."""
        right_year = self._booking.with_right_year(day)
        verdict = check_term(self._said(), right_year, hour, self._clock(), needs_hour)
        for reason in verdict.reasons:
            self._on_term_stopped(reason)
        return verdict

    def _today(self) -> date:
        return self._clock().astimezone(TIMEZONE).date()

    def _asked_term(
        self, car: Car, asked: str, words: Sequence[str]
    ) -> tuple[date, int | None] | None:
        """Dzień i godzina, które warto od razu sprawdzić dla auta. Nic, gdy to nie o jeździe."""
        today = self._today()
        last = self._booking.term_of_other_car(car)
        if last and (same := find_same_term(asked, today, last)):
            return same
        term = find_client_term(asked, today)
        if term is None:
            return None
        if term[0] == today:
            # „Szukam dzisiaj Golfa” to nie prośba o jazdę, nawet gdy padła chwilę później.
            says = [fold(one) for one in words[-2:]]
            return term if any(TODAY.search(o) and ASKS_FOR_DRIVE.search(o) for o in says) else None
        folded = fold(asked)
        return (
            None if NOT_ABOUT_DRIVE.search(folded) and not ASKS_FOR_DRIVE.search(folded) else term
        )

    async def _run(self, *step: Any, instead_of: Booking | ContactDesk | None = None) -> str:
        return to_json(await self._step(*step, instead_of=instead_of))

    async def _step(
        self,
        step: Callable[..., dict[str, Any]],
        *arguments: Any,
        instead_of: Booking | ContactDesk | None = None,
    ) -> dict[str, Any]:
        if self._ending:
            raise StopResponse
        self._booking.part_of_day = read_part_of_day(self._so_far()[1])
        this_round = self._press_round
        work = asyncio.ensure_future(asyncio.to_thread(step, *arguments))
        self._steps.add(work)
        work.add_done_callback(self._steps.discard)
        # Przerwanie wypowiedzi nie zatrzymuje zapisu, więc jego wynik nadal ma znaczenie.
        answer = await asyncio.shield(work)
        # Przycisk naciśnięty w czasie sprawdzania unieważnia także to podsumowanie.
        if self._press_round != this_round:
            self._set_data_aside()
        # Jedno „tak” może dotyczyć tylko jednej rzeczy, więc nowe podsumowanie odkłada drugie.
        elif instead_of is self._contact and self._booking.question:
            self._contact.set_aside()
        elif instead_of is self._booking and self._contact.question:
            self._booking.set_aside()
        self._show_details()
        return answer

    def _car_to_drive(self, car_id: int) -> Car:
        if car_id not in self._cars:
            raise ToolError(UNKNOWN_CAR)
        return self._cars[car_id]

    def _said(self) -> list[Said]:
        return to_said(self.chat_ctx)

    def _last_heard(self) -> str:
        """Ostatnia prawdziwa wypowiedź asystenta. „Już sprawdzam” nią nie jest."""
        spoken = (one.text for one in reversed(self._said()) if not one.by_client)
        return next((text for text in spoken if text.strip() not in ("", FILLER)), "")

    def _so_far(self) -> tuple[int, list[str]]:
        """Długość rozmowy i wypowiedzi klienta."""
        said = self._said()
        return len(said), [one.text for one in said if one.by_client]

    def _show_details(self) -> None:
        views = [view for view in (self._booking.view, self._contact.view) if view]
        waiting = [view for view in views if view.state == "to_confirm"]
        self._saved += [
            view
            for view in views
            if view.state == "saved" and all(view is not old for old in self._saved)
        ]
        details = (waiting or self._saved[-1:] or [None])[0]
        if details != self._visible_details:
            self._visible_details = details
            self._on_details(details)

    def _is_visible(self, car_id: int) -> bool:
        return any(car.id == car_id for car in self._visible)

    def _is_from_list(self, car_id: int) -> bool:
        """Czy auto jest teraz na liście albo właśnie z niej dostało kartę."""
        return any(car.id == car_id for car in (*self._others, self._added) if car)

    def _card_names(self) -> list[str]:
        return [car.name for car in self._visible]

    def _describe_card(self, car: Car) -> dict[str, Any]:
        return {"auto": describe(car), "karty_na_ekranie": self._card_names()}

    async def _get_available(self, car: Car) -> Car:
        try:
            found = await asyncio.to_thread(self._offer.get_car, car.id)
        except OfferUnavailable:
            raise ToolError(OFFER_ERROR) from None
        if found is None:
            self._forget(car.id)
            raise ToolError(f"{car.name} nie jest już dostępne. Powiedz to i zaproponuj inne auta.")
        return found

    def _forget(self, car_id: int) -> None:
        """Auta nie ma już w ofercie, więc znika też z listy."""
        self._cars.pop(car_id, None)
        self._listed.pop(car_id, None)
        others = [car for car in self._others if car.id != car_id]
        if len(others) < len(self._others):
            self._others = others
            self._on_cards(self._visible, others)

    def _add_card(self, car: Car) -> None:
        """Auto z listy dostaje ostatnią kartę. Poprzednie takie auto wraca na listę."""
        previous = self._added
        if self._is_visible(car.id):
            # Nowa cena musi trafić na kartę, bo agent poda ją na głos.
            if car not in self._visible:
                cards = [car if one.id == car.id else one for one in self._visible]
                self._show_cards(cards, self._others)
                self._added = car if previous and previous.id == car.id else previous
            return
        self._shown_from_list.add(car.id)
        cards = [one for one in self._visible if one != previous]
        others = self._others
        if previous and any(one.id == car.id for one in others):
            # Zamiana miejsc: pozostałe auta z listy zostają tam, gdzie klient je widział.
            others = [previous if one.id == car.id else one for one in others]
        elif previous:
            others = [*others[: MAX_OTHERS - 1], previous]
        self._show_cards([*cards, car], others)
        self._added = car

    def _show_cards(self, cars: list[Car], others: list[Car]) -> None:
        """Bez nowych kart ekran się nie zmienia, więc lista też zostaje."""
        if not cars:
            return
        on_cards = {car.id: car for car in cars}
        self._cars |= on_cards
        self._visible = cars
        self._added = None
        self._others = [car for car in others if car.id not in on_cards]
        self._listed |= {car.id: car for car in self._others}
        self._on_cards(cars, self._others)
