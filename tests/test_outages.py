"""Rozmowy, w których model nie odpowiada. Klient ma zawsze coś usłyszeć."""

import asyncio
import json
from datetime import datetime

import pytest
from livekit.agents import (
    AgentSession,
    APIConnectionError,
    APIConnectOptions,
    APIStatusError,
    llm,
)
from livekit.agents.voice.agent_session import SessionConnectOptions

from app.calendar_rules import TIMEZONE, slot_start
from app.cars import Car
from probe.memory_drives import MemoryDrives
from voice_agent.agent import DealerAgent, to_said, with_wait, without_outages
from voice_agent.contact import MemoryContacts
from voice_agent.metrics import SessionRecorder
from voice_agent.prompt import FILLER, FIRST_OUTAGE, NEXT_OUTAGE, WAIT

NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
RETRIES = 2
DOWN = APIConnectionError("przerwa w usłudze")
REFUSED = APIStatusError("odmowa usługi", status_code=400, retryable=False)
CHECK = ("check_drive", {"car_id": 1, "day": "2027-01-04", "hour": 10})
PERSON = {"name": "Anna", "phone": "601234045"}
ASKS = "Jazda w poniedziałek o 10. Anna, 601 234 045"


class ScriptedLLM(llm.LLM):
    """Każda próba odpowiedzi zużywa jeden krok: listę tekstów, wywołań i błędów."""

    def __init__(self):
        super().__init__()
        self.steps, self.seen = [], []

    def chat(self, *, chat_ctx, tools=None, conn_options=None, **_):
        self.seen.append(chat_ctx)
        return ScriptedStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


class ScriptedStream(llm.LLMStream):
    async def _run(self):
        steps = self._llm.steps
        for part in steps.pop(0) if steps else ["Dobrze."]:
            if isinstance(part, float):
                await asyncio.sleep(part)
                continue
            if isinstance(part, Exception):
                raise part
            delta = llm.ChoiceDelta(role="assistant")
            if isinstance(part, str):
                delta.content = part
            else:
                name, arguments = part
                raw = json.dumps(arguments)
                call = llm.FunctionToolCall(name=name, arguments=raw, call_id=name)
                delta.tool_calls = [call]
            self._event_ch.send_nowait(llm.ChatChunk(id="1", delta=delta))


class Talk:
    def __init__(self, sample_cars, tmp_path):
        self.path = tmp_path / "metrics.jsonl"
        recorder = SessionRecorder(self.path)
        cars = [Car(**car) for car in sample_cars]
        self.model = ScriptedLLM()
        self.drives = MemoryDrives((), {car.id: car.name for car in cars})
        offer = type("Offer", (), {"get_car": lambda _, id: self.agent._cars.get(id)})()
        self.agent = DealerAgent(
            *(offer, self.drives, MemoryContacts()),
            *[lambda *_: None] * 4,
            clock=lambda: NOW,
            on_no_reply=recorder.on_no_reply,
        )
        self.agent._cars = {car.id: car for car in cars}
        self.recorder = recorder
        self.closed = []

    def run(self, *turns) -> list[str]:
        async def talk():
            replies = []
            options = APIConnectOptions(max_retry=RETRIES, retry_interval=0.0, timeout=1.0)
            limits = SessionConnectOptions(llm_conn_options=options)
            async with AgentSession(llm=self.model, conn_options=limits) as session:
                self.recorder.attach(session)
                session.on("close", lambda event: self.closed.append(event.reason.value))
                await session.start(self.agent, record=False)
                for says, *steps in turns:
                    self.model.steps = list(steps)
                    items = [event.item for event in (await session.run(user_input=says)).events]
                    texts = [i.text_content for i in items if getattr(i, "role", "") == "assistant"]
                    replies.append(" ".join(text for text in texts if text != FILLER).strip())
                self.closed_early = list(self.closed)
            return replies

        return asyncio.run(talk())

    @property
    def rows(self):
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def talk(sample_cars, tmp_path):
    return Talk(sample_cars, tmp_path)


FAILS = [[DOWN]] * (RETRIES + 1)


@pytest.mark.parametrize("failure", [FAILS, [[REFUSED]], [[]], [["  "]]])
def test_client_hears_a_sentence_instead_of_silence(talk, failure):
    replies = talk.run(
        ("Dzień dobry", *failure),
        ("Halo?", *failure),
        ("Halo?", ["Słucham, w czym pomóc?"]),
        ("Szukam auta", *failure),
    )

    assert replies == [FIRST_OUTAGE, NEXT_OUTAGE, "Słucham, w czym pomóc?", FIRST_OUTAGE]
    assert [row["type"] for row in talk.rows].count("no_reply") == 3


def test_successful_retry_needs_no_apology(talk):
    assert talk.run(("Dzień dobry", [DOWN], ["Słucham."])) == ["Słucham."]
    assert "no_reply" not in [row["type"] for row in talk.rows]


def test_every_failure_is_recorded_without_the_words_of_the_client(talk):
    talk.run((ASKS, *FAILS))

    errors = [row for row in talk.rows if row["type"] == "error"]
    assert errors == [{"type": "error", "source": "ScriptedLLM"}] * (RETRIES + 1)
    assert {"type": "no_reply"} in talk.rows
    # Zmierzony czas ma losowe cyfry, więc mógłby przypadkiem zawierać „601”.
    kept = [value for row in talk.rows for value in row.values() if not isinstance(value, float)]
    assert not any(word in str(kept) for word in ("601", "234", "045", "Anna", "Jazda"))


def test_five_failures_in_a_row_do_not_close_the_conversation(talk):
    replies = talk.run(*[("Halo?", *FAILS)] * 5, ("Halo?", ["Już działa."]))

    assert replies == [FIRST_OUTAGE, *[NEXT_OUTAGE] * 4, "Już działa."]
    assert talk.closed_early == []


def test_cut_sentence_is_not_repeated(talk):
    (reply,) = talk.run(("Dzień dobry", ["Chętnie pomogę. ", "Mamy ", REFUSED]))

    assert reply.count("Chętnie pomogę.") <= 1
    assert reply.endswith(FIRST_OUTAGE)


def test_long_silence_starts_with_one_short_word(talk, monkeypatch):
    monkeypatch.setattr("voice_agent.agent.WAIT_LIMIT_S", 0.05)

    replies = talk.run(
        ("Dzień dobry", [0.3, "Słucham."]),
        ("Halo?", [0.2, DOWN], [0.2, DOWN], [0.2, DOWN]),
        (ASKS, [0.2, (CHECK[0], {**CHECK[1], **PERSON})]),
        ("Tak", [0.2, DOWN], [("save_drive", {})]),
    )

    # Liczą się słowa, odstęp nie zmienia mowy ani napisu na stronie.
    replies = [" ".join(one.split()) for one in replies]
    assert replies[:2] == [f"{WAIT} Słucham.", f"{WAIT} {FIRST_OUTAGE}"]
    assert replies[2].startswith(f"{WAIT} Podsumowuję")
    assert replies[3].startswith(f"{WAIT} Jazda zapisana")
    assert len(talk.drives.drives) == 1
    assert not any(WAIT in (one.text_content or "") for one in talk.model.seen[-1].messages())


def test_quick_answer_has_no_short_word(talk, monkeypatch):
    monkeypatch.setattr("voice_agent.agent.WAIT_LIMIT_S", 0.2)

    # Przerwa w środku odpowiedzi to nie cisza na początku.
    (reply,) = talk.run(("Dzień dobry", ["Chętnie pomogę. ", 0.4, "Jakiego auta?"]))

    assert WAIT not in reply


def test_interrupted_answer_stops_the_model(monkeypatch):
    monkeypatch.setattr("voice_agent.agent.WAIT_LIMIT_S", 0.01)
    stopped = []

    async def reply():
        try:
            await asyncio.sleep(60)
            yield "Za późno."
        finally:
            stopped.append(True)

    async def listen():
        answer = with_wait(reply())
        assert await anext(answer) is None
        waiting = asyncio.create_task(anext(answer))
        await asyncio.sleep(0.01)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        # Jeszcze przed końcem pętli, bo ona sama zamyka porzucone zadania.
        assert stopped == [True]

    asyncio.run(listen())


def test_tool_call_alone_is_not_silence(talk):
    (reply,) = talk.run((ASKS, [(CHECK[0], {**CHECK[1], **PERSON})]))

    assert reply.startswith("Podsumowuję")
    assert "no_reply" not in [row["type"] for row in talk.rows]


@pytest.mark.parametrize("failures", [1, 2, 4])
def test_waiting_drive_can_be_confirmed_after_a_failure(talk, failures):
    replies = talk.run(
        (ASKS, [(CHECK[0], {**CHECK[1], **PERSON})]),
        *[("Tak", *FAILS)] * failures,
        ("Tak", [("save_drive", {})]),
    )

    assert replies[1] == FIRST_OUTAGE
    assert replies[-1].startswith("Jazda zapisana")
    assert [(one.car_id, one.starts_at) for one in talk.drives.drives] == [
        (1, slot_start(NOW.date().replace(day=4), 10))
    ]


def test_change_lost_in_a_failure_is_not_saved_with_the_old_term(talk):
    talk.run(
        (ASKS, [(CHECK[0], {**CHECK[1], **PERSON})]),
        ("Nie, jednak o jedenastej", *FAILS),
        ("Tak", [("save_drive", {})]),
    )

    assert talk.drives.drives == []


def test_proposed_hour_can_be_accepted_after_a_failure(talk):
    replies = talk.run(
        ("Jazda w niedzielę o 10", [("find_drive_times", {**CHECK[1], "day": "2027-01-03"})]),
        ("O jedenastej", *FAILS),
        ("O jedenastej", [("find_drive_times", {**CHECK[1], "day": "2027-01-05", "hour": 9})]),
    )

    assert replies[2].startswith("W poniedziałek 4 stycznia o 11:00 jest wolne.")


def test_model_does_not_see_the_sentences_about_the_failure(talk):
    talk.run(("Dzień dobry", *FAILS), ("Szukam kombi", ["Dobrze."]))

    texts = [message.text_content for message in talk.model.seen[-1].messages()]
    assert not any("problem" in text and "Przepraszam" in text for text in texts[1:])


@pytest.mark.parametrize(
    ("text", "left"),
    [
        (FIRST_OUTAGE, None),
        ("Nadal mam problem z odpow", None),
        (WAIT, None),
        (f"{WAIT} {FIRST_OUTAGE}", None),
        (f"{WAIT} Mamy trzy auta.", "Mamy trzy auta."),
        (f"Mamy trzy auta. {FIRST_OUTAGE}", "Mamy trzy auta."),
        ("Przepraszam, nie mamy takiego auta.", "Przepraszam, nie mamy takiego auta."),
    ],
)
def test_sentence_about_the_failure_is_left_out_of_the_conversation(text, left):
    chat_ctx = llm.ChatContext.empty()
    chat_ctx.add_message(role="assistant", content=text)

    assert [one.text for one in to_said(chat_ctx)] == ([left] if left else [])
    without_outages(chat_ctx)
    assert chat_ctx.messages()[0].text_content == text


def test_error_of_the_program_passes_through(talk):
    async def reply():
        yield "Mamy "
        raise ValueError("błąd programu")

    async def listen():
        heard = []
        with pytest.raises(ValueError):
            async for chunk in talk.agent._never_silent(reply()):
                heard.append(chunk)
        return heard

    assert asyncio.run(listen()) == ["Mamy "]


@pytest.mark.parametrize("starts", [["Mamy "], []])
def test_interruption_by_the_client_adds_no_sentence(talk, starts):
    heard = []

    async def reply():
        for text in starts:
            yield text
        await asyncio.sleep(60)

    async def listen():
        async for chunk in talk.agent._never_silent(reply()):
            heard.append(chunk)

    async def interrupt():
        listening = asyncio.create_task(listen())
        await asyncio.sleep(0.05)
        listening.cancel()
        with pytest.raises(asyncio.CancelledError):
            await listening

    asyncio.run(interrupt())
    assert heard == starts
    assert talk.agent._outages == 0
