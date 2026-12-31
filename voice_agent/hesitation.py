"""Rozpoznaje „yyy”, które usługa mowy zapisała jak słowo."""

import re
from collections.abc import AsyncIterable, AsyncIterator
from dataclasses import replace

from livekit.agents import stt

# Bez „mhm” i „yhm”, bo nimi klient się zgadza.
HESITATION = re.compile(r"(?:\W*(?<!\w)(?:[ye]+m*|e+hm+|hm+)(?!\w))+\W*", re.IGNORECASE)


def only_hesitates(text: str) -> bool:
    return HESITATION.fullmatch(text) is not None


async def without_hesitation(
    events: AsyncIterable[stt.SpeechEvent],
) -> AsyncIterator[stt.SpeechEvent]:
    """Pusty zapis nie jest wypowiedzią, więc agent po „yyy” kończy przerwane zdanie."""
    async for event in events:
        if event.alternatives and only_hesitates(event.alternatives[0].text):
            event = replace(event, alternatives=[replace(event.alternatives[0], text="")])
        yield event
