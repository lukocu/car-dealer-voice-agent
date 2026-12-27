import asyncio

from livekit import rtc

from voice_agent.time_limit import TIMES, Times, limit_time

# Zapasy są duże, żeby chwilowe obciążenie komputera nie zmieniało kolejności kroków.
SHORT = Times(
    *(0.1, 0.9, 1.3),
    silence_limit=0.6,
    silence=0.02,
    sound_delay=0.01,
    page_limit=0.2,
)


class FakeSession(rtc.EventEmitter):
    """Sesja, która może się nie zamknąć, gdy zawiesi się głos."""

    def __init__(self, log, user_state="listening", closes=True):
        super().__init__()
        self.log = log
        self.user_state = user_state
        self.agent_state = "listening"
        self.closes = closes

    def shutdown(self, *, drain=True):
        self.log("zamknięcie z czekaniem" if drain else "zamknięcie")
        if self.closes:
            self.emit("close", None)


class Conversation:
    """Zapisuje, co i kiedy zrobił zegar. `broken` to krok, który zwraca błąd, a `hung` wisi."""

    def __init__(self, hung=(), broken=(), **session):
        self.hung, self.broken = hung, broken
        self.steps: list[tuple[str, float]] = []
        self.session = FakeSession(self.log, **session)

    def log(self, name):
        self.steps.append((name, asyncio.get_running_loop().time() - self.start))

    async def step(self, name):
        self.log(name)
        if name in self.broken:
            raise RuntimeError(name)
        if name in self.hung:
            await asyncio.Event().wait()

    def warn_about_end(self, must_be_heard):
        self.log("zapowiedź mimo głosu" if must_be_heard else "zapowiedź")
        if "zapowiedź" in self.broken:
            raise RuntimeError

    async def say_goodbye(self):
        await self.step("pożegnanie")

    def run(self, during=None):
        async def run():
            self.start = asyncio.get_running_loop().time()
            clock = limit_time(
                *(self.session, self, lambda: self.step("strona")),
                *(lambda: self.step("wymuszony koniec"), SHORT),
            )
            if during:
                await during(self.session)
            await asyncio.wait([clock], timeout=5)
            assert clock.done()

        asyncio.run(run())
        return [name for name, _ in self.steps]

    def when(self, name):
        return dict(self.steps)[name]


ALL = ["zapowiedź", "pożegnanie", "strona", "zamknięcie"]


def test_conversation_lasts_15_minutes():
    assert (TIMES.warning, TIMES.end, TIMES.last) == (840, 900, 930)
    assert TIMES.silence_limit == 20


def test_client_is_warned_then_hears_goodbye_and_the_page_learns_why():
    talk = Conversation()

    assert talk.run() == ALL
    assert talk.when("zapowiedź") >= 0.09
    assert talk.when("pożegnanie") >= 0.89


def test_warning_waits_for_silence():
    async def finish_talking(session):
        await asyncio.sleep(0.13)
        session.user_state = "listening"

    talk = Conversation(user_state="speaking")

    assert talk.run(finish_talking) == ALL
    assert talk.when("zapowiedź") >= 0.145


def test_warning_waits_until_the_agent_answers():
    async def answer(session):
        session.agent_state = "thinking"
        await asyncio.sleep(0.13)
        session.agent_state = "listening"

    talk = Conversation()

    assert talk.run(answer) == ALL
    assert talk.when("zapowiedź") >= 0.145


def test_client_who_never_stops_talking_is_warned_anyway():
    talk = Conversation(user_state="speaking")

    assert talk.run() == ["zapowiedź mimo głosu", *ALL[1:]]
    assert talk.when("zapowiedź mimo głosu") >= 0.69


def test_hung_voice_does_not_extend_the_conversation():
    talk = Conversation(hung=["pożegnanie"], closes=False)

    assert talk.run() == [*ALL, "wymuszony koniec"]
    # Zapas na obciążony komputer. Bez limitu rozmowa trwałaby bez końca.
    assert 1.29 <= talk.when("wymuszony koniec") < 3


def test_page_without_an_answer_does_not_extend_the_conversation():
    talk = Conversation(hung=["pożegnanie", "strona"], closes=False)

    assert talk.run() == [*ALL, "wymuszony koniec"]
    assert talk.when("wymuszony koniec") < 3


def test_errors_do_not_stop_the_clock():
    assert Conversation(broken=ALL).run() == ALL


def test_earlier_end_turns_the_clock_off():
    async def leave(session):
        await asyncio.sleep(0.05)
        session.emit("close", None)

    assert Conversation().run(leave) == []
