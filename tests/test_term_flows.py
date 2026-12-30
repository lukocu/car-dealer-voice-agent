"""Całe rozmowy o terminie z podstawionym modelem, który celowo podaje zły dzień lub godzinę."""

import asyncio
import json
from datetime import date, datetime, timedelta

import pytest
from livekit.agents import Agent, AgentSession, llm

from app.calendar_rules import TIMEZONE, TakenSlot, free_hours, slot_start
from app.cars import Car
from app.drives import Drive
from probe.memory_drives import MemoryDrives
from voice_agent.agent import DealerAgent
from voice_agent.booking import Booking
from voice_agent.calendar_text import fold, term_text
from voice_agent.consent import Said
from voice_agent.contact import MemoryContacts
from voice_agent.metrics import SessionRecorder
from voice_agent.prompt import FILLER
from voice_agent.term_gate import ASKS_FOR_DRIVE, Reason, check_term

# Sobota. Klienci mówią o dniach od poniedziałku 4 stycznia.
NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
CAR, OTHER_CAR = 1, 2
DATA = "Anna, 601 234 045"
PERSON = {"name": "Anna", "phone": "601234045"}


def january(day: int) -> date:
    return date(2027, 1, day)


# Zdanie klienta, dzień i godzina, o które mu chodzi, oraz początek odpowiedzi programu.
SITUATIONS = {
    "wolna godzina": (
        "w poniedziałek o 10",
        4,
        10,
        "W poniedziałek 4 stycznia o 10:00 jest",
    ),
    "zajęta": ("we wtorek o 10", 5, 10, "O 10:00 termin jest już zajęty."),
    "święto": ("w środę szóstego stycznia o 10", 6, 10, "W środę 6 stycznia jest święto"),
    "niedziela": ("w niedzielę dziesiątego o 10", 10, 10, "W niedzielę 10 stycznia salon"),
    "za daleko": ("trzydziestego stycznia o 10", 30, 10, "Jazdę można umówić najdalej"),
    "dziś": ("dziś o 15", 2, 15, "Jazdę można umówić najwcześniej"),
    "poza godzinami": ("w poniedziałek o 19", 4, 19, "O 19:00 salon nie prowadzi jazd."),
}


def wrong_day(day, hour):
    return day + timedelta(days=1), hour


def wrong_hour(day, hour):
    return day, 13 if hour is None else hour + 1


def lost_hour(day, _):
    return day, None


def right(day, hour):
    return day, hour


MISTAKES = [wrong_day, wrong_hour, lost_hour, right]


class SilentLLM(llm.LLM):
    """Sesja wymaga modelu, ale odpowiedzi podstawia test."""

    def chat(self, **_):
        raise NotImplementedError


class Model:
    """Model z testu: każdy krok to tekst albo wywołanie narzędzia."""

    def __init__(self, monkeypatch, cars: list[Car], taken=()):
        self.steps, self.asked, self.reasons = [], [], []
        self.drives = MemoryDrives(taken, {car.id: car.name for car in cars})
        offer = type("Offer", (), {"get_car": lambda _, id: self.cars.get(id)})()
        self.cars = {car.id: car for car in cars}
        self.agent = DealerAgent(
            *(offer, self.drives, MemoryContacts()),
            *[lambda *_: None] * 4,
            clock=lambda: NOW,
            on_term_stopped=self.reasons.append,
        )
        self.agent._cars = dict(self.cars)
        for name in ("find_times", "check"):
            self._watch(monkeypatch, name)
        monkeypatch.setattr(Agent.default, "llm_node", self._reply)

    def _watch(self, monkeypatch, name):
        real = getattr(Booking, name)

        def watched(booking, car, day, hour, *rest):
            self.asked.append((name, car.id, day, hour))
            return real(booking, car, day, hour, *rest)

        monkeypatch.setattr(Booking, name, watched)

    async def _reply(self, *_):
        yield self.steps.pop(0) if self.steps else "Dobrze."

    def talk(self, *turns) -> list[str]:
        """Prawdziwa sesja LiveKit. Każda kolejka to słowa klienta i kroki modelu."""

        async def run():
            replies = []
            async with AgentSession(llm=SilentLLM()) as session:
                await session.start(self.agent, record=False)
                for says, *steps in turns:
                    self.steps = steps
                    items = [event.item for event in (await session.run(user_input=says)).events]
                    texts = [i.text_content for i in items if getattr(i, "role", "") == "assistant"]
                    replies.append(" ".join(text for text in texts if text != FILLER))
            return replies

        return asyncio.run(run())

    @property
    def saved(self) -> list[tuple[int, datetime]]:
        return [
            (drive.car_id, drive.starts_at)
            for drive in self.drives.drives
            if drive.phone == PERSON["phone"]
        ]


def call(tool, **arguments):
    tool_call = llm.FunctionToolCall(name=tool, arguments=json.dumps(arguments), call_id="1")
    delta = llm.ChoiceDelta(role="assistant", tool_calls=[tool_call])
    return llm.ChatChunk(id="1", delta=delta)


@pytest.fixture
def cars(sample_cars) -> list[Car]:
    return [Car(**car) for car in sample_cars]


TAKEN = [Drive(1, CAR, "Auto", slot_start(january(5), 10), "Jan", "700000001")]


def find(car_id, day, hour):
    return call("find_drive_times", car_id=car_id, day=str(day), hour=hour)


def check(car_id, day, hour):
    # Ten argument jest wymagany, więc model bez godziny ją zmyśla.
    return call("check_drive", car_id=car_id, day=str(day), hour=hour or 13, **PERSON)


# Zdanie, a potem auto, dzień i godzina po zmianie. None znaczy „tak jak przed zmianą”.
CHANGES = {
    "dzień": ("A w piątek?", CAR, 8, None),
    "godzina": ("A o jedenastej?", CAR, None, 11),
    "auto": ("Wolę Nissana Qashqaia, ten sam termin.", OTHER_CAR, None, None),
    "żadna": None,
}
# Po takiej odpowiedzi sama godzina dotyczy dnia, który zaproponował program.
PROPOSED_DAY = {"święto": 7, "niedziela": 11, "za daleko": 16, "dziś": 4}


def _proposed(day: date) -> date:
    situation = next((name for name, one in SITUATIONS.items() if january(one[1]) == day), "")
    return january(PROPOSED_DAY.get(situation, day.day))


@pytest.mark.parametrize("mistake", MISTAKES)
@pytest.mark.parametrize("change", CHANGES)
@pytest.mark.parametrize("situation", SITUATIONS)
def test_program_checks_the_term_of_the_client(monkeypatch, cars, situation, change, mistake):
    model = Model(monkeypatch, cars, TAKEN)
    says, day, hour, answer = SITUATIONS[situation]
    turns = [(f"Umówmy jazdę {says}.", find(CAR, *mistake(january(day), hour)))]
    expected = [(CAR, january(day), hour)]
    if CHANGES[change]:
        words, car, new_day, new_hour = CHANGES[change]
        if new_day is None:
            new_day = PROPOSED_DAY.get(situation, day) if new_hour else day
        expected.append((car, january(new_day), new_hour or hour))
        turns.append((words, find(car, *mistake(*expected[-1][1:]))))
    car, wanted, hour = expected[-1]
    is_free = hour in free_hours(wanted, car, [TakenSlot(CAR, TAKEN[0].starts_at)], NOW)
    turns.append((DATA, check(car, *mistake(wanted, hour))))
    if is_free:
        expected.append(expected[-1])
    else:
        # Klient nie wybrał godziny z propozycji, więc program jeszcze raz o nią pyta.
        expected.append((car, _proposed(wanted), None))
    turns.append(("Tak", call("save_drive")))

    replies = model.talk(*turns)

    assert [(car, date.fromisoformat(d), h) for _, car, d, h in model.asked] == expected
    assert replies[0].startswith(answer)
    assert model.saved == ([(car, slot_start(wanted, hour))] if is_free else [])
    assert ("Podsumowuję" in replies[-2]) == is_free
    if is_free:
        assert term_text(wanted, hour) in replies[-2]
    assert mistake is right or model.reasons


def test_client_gets_a_full_drive_despite_every_mistake_of_the_model(monkeypatch, cars):
    model = Model(monkeypatch, cars, TAKEN)

    replies = model.talk(
        ("Chcę umówić jazdę we wtorek.", find(CAR, january(6), 12)),
        ("O dziesiątej", find(CAR, january(5), 11)),
        ("Ta druga", find(CAR, january(5), 9)),
        (DATA, check(CAR, january(12), 9)),
        ("Tak", call("save_drive")),
    )

    assert replies[0].startswith("We wtorek 5 stycznia jest wolne na przykład o ")
    assert replies[1].startswith("O 10:00 termin jest już zajęty.")
    assert replies[2].startswith("We wtorek 5 stycznia o 11:00 jest wolne.")
    assert model.saved == [(CAR, slot_start(january(5), 11))]
    assert model.reasons == [
        *(Reason.WRONG_DAY, Reason.ADDED_HOUR, Reason.WRONG_HOUR),
        *(Reason.WRONG_HOUR, Reason.WRONG_DAY, Reason.WRONG_HOUR),
    ]


@pytest.mark.parametrize(
    ("says", "question"),
    [
        ("Umówmy jazdę w poniedziłek", "Czy chodzi o wtorek 5 stycznia?"),
        ("Umówmy jazdę w przyszłym tygodniu", "Czy chodzi o wtorek 5 stycznia?"),
        ("Umówmy jazdę po niedzieli", "Czy chodzi o wtorek 5 stycznia?"),
        ("Umówmy jazdę", "Który dzień Państwu pasuje?"),
        ("Umówmy jazdę w poniedziałek lub wtorek", "Który z tych dni Państwu bardziej pasuje?"),
    ],
)
@pytest.mark.parametrize("tool", [find, check])
def test_unread_day_waits_for_the_answer_of_the_client(monkeypatch, cars, says, question, tool):
    model = Model(monkeypatch, cars)

    (reply,) = model.talk((says, tool(CAR, january(5), 10)))

    assert (reply, model.asked) == (question, [])
    assert len(model.reasons) == 1


def test_confirmed_day_is_checked_and_an_invented_hour_is_not(monkeypatch, cars):
    model = Model(monkeypatch, cars)

    replies = model.talk(
        ("Umówmy jazdę po niedzieli", find(CAR, january(5), 10)),
        ("Tak", find(CAR, january(5), 10)),
    )

    assert replies[1].startswith("We wtorek 5 stycznia jest wolne na przykład")
    assert model.asked == [("find_times", CAR, "2027-01-05", None)]


def test_refused_day_is_asked_about_again(monkeypatch, cars):
    model = Model(monkeypatch, cars)

    replies = model.talk(
        ("Umówmy jazdę po niedzieli", find(CAR, january(5), None)),
        ("Nie", find(CAR, january(5), None)),
        ("Nie, w czwartek", find(CAR, january(5), None)),
    )

    assert replies[1] == "Który dzień Państwu pasuje?"
    assert model.asked == [("find_times", CAR, "2027-01-07", None)]


def test_same_question_about_the_hour_is_not_repeated(monkeypatch, cars):
    model = Model(monkeypatch, cars)

    replies = model.talk(
        ("Umówmy jazdę w poniedziałek około dziesiątej", find(CAR, january(4), 10)),
        ("No około dziesiątej", find(CAR, january(4), 10)),
    )

    assert replies[0] == "O której dokładnie godzinie ma być jazda?"
    assert replies[1].startswith("W poniedziałek 4 stycznia jest wolne na przykład o ")


def test_question_about_the_term_drops_the_old_summary(monkeypatch, cars):
    model = Model(monkeypatch, cars)

    replies = model.talk(
        (f"Jazda w poniedziałek o 10, {DATA}", check(CAR, january(4), 10)),
        ("A może w przyszłym tygodniu?", find(CAR, january(12), 10)),
        ("Tak", call("save_drive")),
    )

    assert replies[0].startswith("Podsumowuję")
    assert replies[1] == "Czy chodzi o wtorek 12 stycznia o 10:00?"
    assert model.saved == []


# Rozmowa przed ostatnim zdaniem, to zdanie, termin od modelu i termin, który ma być sprawdzony.
OFFER = "Najbliższe wolne godziny są we wtorek 5 stycznia o 11:00 i 12:00. Czy któraś pasuje?"
ONE_HOUR = "Najbliższa wolna godzina jest we wtorek 5 stycznia o 11:00. Czy pasuje?"
CLOSED = (
    "W niedzielę 10 stycznia salon jest zamknięty. Najbliższe wolne godziny są "
    "w poniedziałek 11 stycznia o 9:00 i 13:00. Czy któraś pasuje?"
)
LATE = (
    "O 12:00 termin jest już zajęty. Najbliższe wolne godziny są "
    "w czwartek 14 stycznia o 10:00, 11:00 i 13:00. Czy któraś pasuje?"
)
MANY = "W piątek 15 stycznia jest wolne na przykład o 9:00, 13:00 i 16:00. Która pasuje?"
FREE = "W poniedziałek 4 stycznia o 10:00 jest wolne. Na jakie imię i jaki numer zapisać?"


@pytest.mark.parametrize(
    ("before", "heard", "says", "asked", "right"),
    [
        # Zgoda i wybór jednej z propozycji.
        ("w środę o 10", ONE_HOUR, "Tak, może być", (5, 11), (5, 11)),
        ("w środę o 10", ONE_HOUR, "Pasuje", (6, 10), (5, 11)),
        ("w środę o 10", OFFER, "Ta druga", (5, 12), (5, 12)),
        ("w środę o 10", OFFER, "Ta pierwsza", (5, 12), (5, 11)),
        ("w środę o 10", OFFER, "Może być ta późniejsza", (6, 10), (5, 12)),
        ("w środę o 10", OFFER, "Obojętnie", (6, 10), (5, 11)),
        ("w środę o 10", OFFER, "Dwunasta", (6, 12), (5, 12)),
        ("w środę o 10", OFFER, "O trzynastej", (5, 13), (5, 13)),
        ("w środę o 10", OFFER, "Tak", (5, 11), (5, None)),
        ("w środę o 10", OFFER, "Nie, wolę w czwartek", (5, 11), (7, 10)),
        # Zmiana jednej rzeczy zachowuje drugą.
        ("w poniedziałek o 10", FREE, "A dwunasta też wchodzi w grę?", (4, 10), (4, 12)),
        ("w poniedziałek o 10", FREE, "To jednak w piątek", (8, None), (8, 10)),
        ("w poniedziałek o 10", FREE, "A dzień później?", (4, 10), (5, 10)),
        ("w poniedziałek o 10", FREE, "A tydzień później?", (4, 10), (11, 10)),
        ("w poniedziałek o 10", FREE, "A godzinę później?", (4, 10), (4, 11)),
        ("w poniedziałek o 10", FREE, "Jakie godziny są jeszcze wolne?", (4, 9), (4, None)),
        ("w poniedziałek o 10", FREE, DATA, (5, 9), (4, 10)),
        ("w poniedziałek o 10", FREE, "A siedemnasta nie wchodzi w grę?", (4, 10), (4, 17)),
        # Dzień, który już padł, i „dzień później”, które ma dwa znaczenia.
        ("w niedzielę 10 stycznia o 11", CLOSED, "Proszę wpisać tę niedzielę", (3, 11), (10, 11)),
        ("w niedzielę 10 stycznia o 11", CLOSED, "To dzień później, o 9", (11, 9), (11, 9)),
        ("w niedzielę 10 stycznia o 11", CLOSED, "A dzień później?", (12, 11), (12, 11)),
        ("w niedzielę 10 stycznia o 11", CLOSED, "To dzień później, o 9", (12, 9), (11, 9)),
        # „Wcześniej” od propozycji byłoby znowu dniem, który odpadł.
        ("w niedzielę 10 stycznia o 11", CLOSED, "A dzień wcześniej?", (9, 11), (9, 11)),
        ("w niedzielę 10 stycznia o 11", CLOSED, "To dzień wcześniej, o 9", (9, 9), (9, 9)),
        ("w niedzielę 10 stycznia o 11", CLOSED, "To dzień wcześniej, o 9", (11, 9), (9, 9)),
        ("w niedzielę 10 stycznia o 11", CLOSED, "To dwa dni wcześniej, o 9", (8, 9), (8, 9)),
        # Sam dzień tygodnia dotyczy tygodnia, o którym właśnie mowa.
        ("w czwartek 14 stycznia o 12", LATE, "To w piątek o dwunastej", (8, 12), (15, 12)),
        ("w czwartek 14 stycznia o 12", LATE, "To w piątek o 12:00", (8, 12), (15, 12)),
        ("w czwartek 14 stycznia o 12", LATE, "Nie w czwartek, tylko w piątek", (8, 12), (15, 12)),
        ("w czwartek 14 stycznia o 12", LATE, "Wolę w poniedziałek", (4, 12), (11, 12)),
        # Liczba po dniu tygodnia jest ważniejsza niż tydzień, także przed przecinkiem.
        (
            "w czwartek 7 stycznia o 10",
            FREE,
            "Nie w czwartek, tylko w poniedziałek jedenastego.",
            (4, 10),
            (11, 10),
        ),
        ("w czwartek 7 stycznia o 10", FREE, "To w piątek piętnastego.", (8, 10), (15, 10)),
        # Data bez miesiąca przy „tej samej godzinie”.
        ("w czwartek 14 stycznia o 12", LATE, "To ósmego, ta sama godzina", (14, 12), (8, 12)),
        ("w czwartek 14 stycznia o 12", LATE, "Ósmego o jedenastej", (14, 11), (8, 11)),
        # „Najwcześniejsza” to nie „pierwsza”, czyli trzynasta, ani najbliższy dzień.
        ("w piątek 15 stycznia", MANY, "Najwcześniejsza", (4, 9), (15, 9)),
        ("w piątek 15 stycznia", MANY, "Ta pierwsza", (4, 9), (15, 9)),
        ("w piątek 15 stycznia", MANY, "Środkowa", (13, 9), (15, None)),
        # Klient o terminie nic nie powiedział, więc obowiązuje ostatnia propozycja.
        ("w niedzielę 10 stycznia o 11", CLOSED, "Chwileczkę", (13, 11), (11, 11)),
        # O najbliższy termin pytamy kalendarz.
        ("jak najszybciej", "Dobrze.", "Kiedy jest najbliższy termin?", (7, 9), (4, None)),
        # Dzień i godzina w dwóch wypowiedziach.
        ("w poniedziałek", "O której godzinie?", "O dziesiątej", (5, 11), (4, 10)),
    ],
)
def test_answers_are_read_without_an_extra_question(before, heard, says, asked, right):
    said = [Said(True, f"Umówmy jazdę {before}"), Said(False, heard), Said(True, says)]

    verdict = check_term(said, str(january(asked[0])), asked[1], NOW)

    assert (verdict.question, verdict.day, verdict.hour) == (None, str(january(right[0])), right[1])


@pytest.mark.parametrize(
    ("says", "right"),
    [
        ("Albo tydzień później, o tej samej godzinie?", (15, 13)),
        ("Dzień wcześniej i o godzinę później.", (7, 14)),
        ("Ten sam dzień, ale dwie godziny wcześniej.", (8, 11)),
        ("Lepiej czternasta tego samego dnia.", (8, 14)),
        ("W środę trzynastego nie pracuję, przyjadę o dziewiątej.", (13, 9)),
        ("Zmieńmy piątek na czwartek, godzina zostaje.", (7, 13)),
        ("Godziny nie zmieniajmy, ale dzień na czwartek.", (7, 13)),
        ("W piątek mam już zajęte, może w czwartek o dziesiątej?", (7, 10)),
        ("Wypadło mi coś w piątek, przełóżmy na poniedziałek jedenastego o dziewiątej.", (11, 9)),
        ("Dziesiąta wydaje się w porządku.", (8, 10)),
        ("Dziesiąta by mi odpowiadała.", (8, 10)),
    ],
)
def test_client_changes_the_term_and_the_old_one_never_stays(says, right):
    free = "W piątek 8 stycznia o 13:00 jest wolne. Na jakie imię zapisać jazdę?"
    first = [Said(True, "Jazda Golfem w piątek ósmego o trzynastej."), Said(False, free)]
    said = [*first, Said(True, says)]

    # Model raz podaje dobry termin, a raz zostaje przy starym.
    for asked in (right, (8, 13)):
        verdict = check_term(said, str(january(asked[0])), asked[1], NOW)
        assert verdict.question is None
        assert (verdict.day, verdict.hour) == (str(january(right[0])), right[1])


@pytest.mark.parametrize("says", ["przejażdżka", "chcę pojeździć", "zróbmy rundkę", "wypróbuję"])
def test_other_words_for_a_test_drive_are_known(says):
    assert ASKS_FOR_DRIVE.search(fold(says))


def test_refused_day_is_not_taken_as_the_term():
    free = "W piątek 8 stycznia o 13:00 jest wolne. Na jakie imię zapisać jazdę?"
    first = [Said(True, "Jazda Golfem w piątek ósmego o trzynastej."), Said(False, free)]
    said = [*first, Said(True, "W piątek nie dojadę, pasuje mi sobota o dziesiątej.")]

    assert check_term(said, str(january(8)), 13, NOW).question


@pytest.mark.parametrize(
    "says",
    [
        "Chcę pojeździć Golfem w piątek ósmego o trzynastej.",
        "Zróbmy rundkę Golfem w piątek ósmego o trzynastej.",
        "Wypróbuję Golfa w piątek ósmego o trzynastej.",
        "W piątek ósmego nie pracuję, przejadę się Golfem o trzynastej.",
    ],
)
def test_other_words_for_a_test_drive_keep_the_term(says):
    verdict = check_term([Said(True, says)], str(january(9)), 10, NOW)

    assert (verdict.day, verdict.hour) == (str(january(8)), 13)


def test_day_with_two_meanings_is_asked_about():
    said = [
        *(Said(True, "Umówmy jazdę w niedzielę 10 stycznia o 11"), Said(False, CLOSED)),
        Said(True, "A dzień później?"),
    ]

    assert check_term(said, "2027-01-20", 11, NOW).question.startswith("Czy chodzi o poniedziałek")
    said[-1] = Said(True, "A po niedzieli?")
    question = "Czy chodzi o czwartek 14 stycznia o 11:00?"
    assert check_term(said, str(january(14)), 11, NOW).question == question
    # W sobotę „w sobotę” to nie dziś, bo na dziś jazdy nie da się umówić.
    said = [Said(True, "Umówmy jazdę w sobotę o 10")]
    question = "Czy chodzi o sobotę 9 stycznia o 10:00?"
    assert check_term(said, str(january(4)), 10, NOW).question == question


@pytest.mark.parametrize(
    "says",
    [
        "Kiedy auto miało przegląd, w grudniu?",
        "Do której jest czynne w piątek?",
        "Czy ma hak?",
        "Dziękuję, a ile pali?",
    ],
)
def test_other_topics_do_not_change_the_term(says):
    said = [
        *(Said(True, "Umówmy jazdę w poniedziałek o 10"), Said(False, FREE)),
        *(Said(True, says), Said(False, "Już odpowiadam."), Said(True, DATA)),
    ]

    assert check_term(said, str(january(4)), 10, NOW).reasons == ()
    wrong = check_term(said, str(january(5)), 11, NOW)
    assert (wrong.day, wrong.hour) == (str(january(4)), 10)


def test_trace_has_only_the_gate_and_the_reason(tmp_path):
    path = tmp_path / "metrics.jsonl"
    recorder = SessionRecorder(path)

    for reason in Reason:
        recorder.on_term_stopped(reason)

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows == [
        {"type": "gate_stopped", "gate": "client_term", "reason": reason.value} for reason in Reason
    ]
