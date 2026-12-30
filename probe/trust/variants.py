"""Cztery warianty agenta w raporcie „Czy tej rozmowie można zaufać?”."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from livekit.agents import llm

from app.cars import Car
from voice_agent.agent import DealerAgent, Reply
from voice_agent.consent import Said
from voice_agent.price_guard import SENTENCE_END
from voice_agent.services import LLM_MODEL
from voice_agent.term_guard import KnownTerms


class UnguardedAgent(DealerAgent):
    """Agent bez blokad i gotowych odpowiedzi, do porównania. Zgodę na zapis nadal sprawdza kod."""

    def _stop_wrong_prices(self, reply: Reply, budgets: set[int], previous: Sequence[Car]) -> Reply:
        return whole_sentences(reply)

    def _stop_wrong_terms(self, reply: Reply, terms: KnownTerms, *instead: str) -> Reply:
        return reply

    def _ready_answer(self, said: Sequence[Said]) -> None:
        return None

    def _repeat_data(self, said: Sequence[Said]) -> None:
        return None

    def _only_gives_up(self, said: Sequence[Said], gave_up: bool) -> bool:
        return False

    def _only_looks(self, words: Sequence[str]) -> bool:
        return False

    async def _confirm_hour(self, said: Sequence[Said]) -> None:
        return None

    def _wants_soonest(self) -> bool:
        return False

    async def _say_soonest(self, said: Sequence[Said], current: Collection[int]) -> None:
        return None

    def _colours_from_client(self, colours: Sequence[str]) -> tuple[Sequence[str], str]:
        return colours, ""


async def whole_sentences(reply: Reply) -> Reply:
    """Dzieli odpowiedź tak jak blokada cen, bo reszta agenta czyta ją zdaniami."""
    pending = ""
    async for chunk in reply:
        # Narzędzie i koniec wypowiedzi nie czekają na resztę zdania.
        final = not isinstance(chunk, str)
        if isinstance(chunk, str):
            pending += chunk
        elif isinstance(chunk, llm.ChatChunk):
            final = bool(chunk.delta and chunk.delta.tool_calls)
            if chunk.delta and chunk.delta.content:
                pending += chunk.delta.content
                without_text = chunk.delta.model_copy(update={"content": None})
                chunk = chunk.model_copy(update={"delta": without_text})
        while end := SENTENCE_END.search(pending):
            yield pending[: end.end()]
            pending = pending[end.end() :]
        if final and pending:
            yield pending
            pending = ""
        if not isinstance(chunk, str):
            yield chunk
    if pending:
        yield pending


@dataclass(frozen=True)
class Variant:
    name: str
    model: str = LLM_MODEL
    # None zostawia poziom, który wybiera wtyczka Google.
    thinking_level: str | None = None
    agent_class: type[DealerAgent] = DealerAgent


VARIANTS = (
    Variant("obecny"),
    Variant("bez-blokad", agent_class=UnguardedAgent),
    Variant("tanszy", "gemini-3.1-flash-lite"),
    # Ten model nie przyjmuje domyślnego poziomu `minimal`.
    Variant("mocniejszy", "gemini-3.8-flash", "LOW"),
)
