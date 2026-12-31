import asyncio

import pytest
from livekit.agents import Agent, stt

from voice_agent.agent import DealerAgent
from voice_agent.hesitation import only_hesitates


@pytest.mark.parametrize(
    "text", ["Yy.", "Yyy...", "Eee...", "yy, yy", "Hmm...", "Hm.", "Ehm", "Yym,", "Eem"]
)
def test_sounds_of_thinking_are_not_words(text):
    assert only_hesitates(text)


@pytest.mark.parametrize(
    "text", ["Mhm.", "Mm.", "Yhm.", "Tak.", "Nie", "", "...", "Yy, szukam Opla", "3", "Ej", "He"]
)
def test_answers_are_kept(text):
    assert not only_hesitates(text)


def test_agent_hears_nothing_when_client_only_hesitates(monkeypatch):
    kinds = stt.SpeechEventType
    heard = [
        stt.SpeechEvent(type=kinds.START_OF_SPEECH),
        *(
            stt.SpeechEvent(type=kind, alternatives=[stt.SpeechData(language="pl", text=text)])
            for kind, text in [
                (kinds.INTERIM_TRANSCRIPT, "Yy"),
                (kinds.FINAL_TRANSCRIPT, "Yy."),
                (kinds.FINAL_TRANSCRIPT, "Mhm."),
                (kinds.FINAL_TRANSCRIPT, "Yy, szukam Opla."),
            ]
        ),
    ]

    async def listen(*_):
        for event in heard:
            yield event

    monkeypatch.setattr(Agent.default, "stt_node", listen)
    agent = object.__new__(DealerAgent)

    async def collect():
        return [event async for event in agent.stt_node(None, None)]

    events = asyncio.run(collect())

    assert [event.type for event in events] == [event.type for event in heard]
    texts = [event.alternatives[0].text for event in events[1:]]
    assert texts == ["", "", "Mhm.", "Yy, szukam Opla."]
