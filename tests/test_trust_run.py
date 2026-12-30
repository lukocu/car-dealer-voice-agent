"""Program do raportu: koszt, limit, wznowienie i pomiary. Bez sieci i bez płatnych wywołań."""

import asyncio
import json
import subprocess
import sys
from datetime import date
from types import SimpleNamespace

import pytest
from livekit.agents import APIConnectionError, APIConnectOptions, APIStatusError, llm

from app.cars import Car, SearchResult
from probe import check_dialogs
from probe.check_dialogs import DIALOGS as OLD_DIALOGS
from probe.check_dialogs import Dialog, ModelCall, Outcome, Turn, note_failure, run_dialog
from probe.trust.budget import (
    LARGEST_CALL,
    LIMIT_USD,
    Budget,
    append_row,
    call_cost,
    dialog_cost,
    dialog_reserve,
    read_rows,
)
from probe.trust.dialogs import TRUST_DIALOGS
from probe.trust.rules import is_service_failure
from probe.trust.run import PILOT_DIALOGS, PILOT_LIMIT_USD, forecast, plan_jobs, run_all, run_job
from probe.trust.variants import VARIANTS, Variant
from voice_agent import main
from voice_agent.config import PROJECT_ROOT
from voice_agent.services import LLM_MODEL

IN_2026, IN_2027 = date(2026, 12, 31), date(2027, 1, 1)
MILLION = 1_000_000


# --- Koszt ---


@pytest.mark.parametrize(
    ("model", "day", "expected"),
    [
        ("gemini-3.1-flash-lite", IN_2026, 0.275 + 0.0275 + 1.65),
        ("gemini-3.5-flash-lite", IN_2027, 0.33 + 0.033 + 2.75),
        ("gemini-3.8-flash", IN_2026, 0.825 + 0.0825 + 4.125),
        ("gemini-3.8-flash", IN_2027, 1.65 + 0.165 + 8.25),
    ],
)
def test_cached_input_is_cheaper_and_the_price_depends_on_the_day(model, day, expected):
    call = ModelCall(2 * MILLION, MILLION, MILLION, 0.5)

    assert call_cost(call, model, day) == pytest.approx(expected)


def test_price_before_the_first_known_day_is_an_error():
    with pytest.raises(ValueError, match="Brak ceny"):
        call_cost(LARGEST_CALL, LLM_MODEL, date(2026, 12, 1))


def test_call_without_usage_costs_as_much_as_the_largest_one():
    one = ModelCall(1000, 0, 10, 0.5)
    lost = ModelCall(0, 0, 0, None)
    largest = call_cost(LARGEST_CALL, LLM_MODEL, IN_2026)
    known = call_cost(one, LLM_MODEL, IN_2026)

    def cost(cut_off=False, **outcome):
        return dialog_cost(Outcome(**outcome), LLM_MODEL, IN_2026, cut_off)

    assert cost(calls=[one]) == pytest.approx(known)
    assert cost(calls=[one, lost]) == pytest.approx(known + largest)
    assert cost(calls=[one], model_errors=["APIStatusError 429"]) == pytest.approx(known + largest)
    assert cost(calls=[one], cut_off=True) == pytest.approx(known + largest)


# --- Limit i wznowienie ---

DIALOGS = [Dialog(name, [Turn("Dzień dobry")]) for name in ("a", "b", "c")]


def keys(path):
    return [(row["variant"], row["dialog"], row["repeat"]) for row in read_rows(path)]


def play_for(usd, played=None):
    async def play(job):
        await asyncio.sleep(0)
        if played is not None:
            played.append(job.key)
        variant, dialog, repeat = job.key
        return {"variant": variant, "dialog": dialog, "repeat": repeat, "usd": usd}

    return play


def run(jobs, tmp_path, play, limit=LIMIT_USD, parallel=6):
    budget = Budget(tmp_path / "wydatki.jsonl", limit)
    going = run_all(jobs, tmp_path / "wyniki.jsonl", budget, play, parallel, lambda: IN_2026, 0)
    return asyncio.run(going), budget


def test_limit_for_the_whole_report_is_ten_dollars():
    assert LIMIT_USD == 10
    assert Budget("brak.jsonl")._limit == 10


def test_dialog_that_could_pass_the_limit_does_not_start_even_after_a_restart(tmp_path):
    only = [Variant("obecny")]
    reserve = dialog_reserve(1, LLM_MODEL, IN_2026)
    limit = 2.5 * reserve
    played = []

    finished, budget = run(plan_jobs(DIALOGS, 5, only), tmp_path, play_for(reserve, played), limit)

    assert not finished
    assert len(played) == 2
    assert budget.spent() == pytest.approx(2 * reserve)

    finished, budget = run(plan_jobs(DIALOGS, 5, only), tmp_path, play_for(reserve, played), limit)

    assert not finished
    assert len(played) == 2
    assert budget.spent() <= limit


def test_reserve_of_running_dialogs_counts_but_is_given_back(tmp_path):
    """Miejsce jest na jedną rezerwę naraz, ale prawdziwy koszt pozwala zrobić wszystko."""
    reserve = dialog_reserve(1, LLM_MODEL, IN_2026)
    running, most = 0, 0

    async def play(job):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.001)
        running -= 1
        return await play_for(reserve / 100)(job)

    jobs = plan_jobs(DIALOGS, 2, [Variant("obecny")])
    finished, budget = run(jobs, tmp_path, play, 1.5 * reserve)

    assert finished
    assert most == 1
    assert budget.spent() == pytest.approx(6 * reserve / 100)


def test_dialog_lost_in_a_crash_keeps_its_whole_reserve(tmp_path):
    async def crash(_):
        raise RuntimeError("awaria programu")

    with pytest.raises(RuntimeError, match="awaria programu"):
        run(plan_jobs(DIALOGS[:1], 1, [Variant("obecny")]), tmp_path, crash)

    ledger = Budget(tmp_path / "wydatki.jsonl")
    assert ledger.spent() == pytest.approx(dialog_reserve(1, LLM_MODEL, IN_2026))
    assert keys(tmp_path / "wyniki.jsonl") == []


def test_resumed_run_plays_only_what_is_missing(tmp_path):
    played = []
    results = tmp_path / "wyniki.jsonl"
    run(plan_jobs(DIALOGS[:2], 2), tmp_path, play_for(0.001, played))
    assert len(played) == 2 * 2 * len(VARIANTS)
    before = keys(results)
    # Program zamknięty w trakcie zapisu zostawia urwany wiersz.
    whole = results.read_text(encoding="utf-8")
    results.write_text(whole[:-10], encoding="utf-8", newline="\n")
    lost = before[-1]
    played.clear()

    finished, _ = run(plan_jobs(DIALOGS, 2), tmp_path, play_for(0.001, played))

    assert finished
    assert lost in played
    assert not set(played) & set(before[:-1])
    everything = [job.key for job in plan_jobs(DIALOGS, 2)]
    assert sorted(keys(results)) == sorted(everything)
    assert len(everything) == 3 * 2 * 4


def test_torn_line_does_not_spoil_the_next_one(tmp_path):
    path = tmp_path / "plik.jsonl"
    path.write_text('{"id": "a", "usd": 1}\n{"id": "b", "u', encoding="utf-8")

    append_row(path, {"id": "ż", "usd": 2})

    assert read_rows(path) == [{"id": "a", "usd": 1}, {"id": "ż", "usd": 2}]


def test_variants_take_turns():
    order = [job.variant.name for job in plan_jobs(DIALOGS, 1)]

    assert all(len(set(order[n : n + 4])) == 4 for n in range(0, 12, 4))
    assert len({order[n] for n in range(0, 12, 4)}) == 3


# --- Ponowne próby i mała próba ---


def busy_for(attempts, usd, played, error="APIStatusError 429"):
    """Usługa zawodzi podaną liczbę razy w każdej rozmowie."""

    async def play(job):
        number = played.count(job.key)
        row = await play_for(usd, played)(job)
        failed = number < attempts
        return row | {"model_failed": failed, "model_errors": [error] if failed else []}

    return play


@pytest.mark.parametrize(("busy", "retries"), [(0, 0), (1, 1), (2, 2), (9, 2)])
def test_failed_service_gets_two_more_tries_and_all_are_paid(tmp_path, busy, retries):
    played = []
    jobs = plan_jobs(DIALOGS[:1], 1, [Variant("obecny")])

    finished, budget = run(jobs, tmp_path, busy_for(busy, 0.01, played))

    [row] = read_rows(tmp_path / "wyniki.jsonl")
    assert finished
    assert len(played) == retries + 1
    assert (row["retries"], row["model_failed"]) == (retries, busy > 2)
    assert row["usd"] == pytest.approx(0.01 * (retries + 1))
    assert budget.spent() == pytest.approx(row["usd"])


def test_wrong_request_is_not_tried_again(tmp_path):
    played = []
    jobs = plan_jobs(DIALOGS[:1], 1, [Variant("obecny")])

    run(jobs, tmp_path, busy_for(9, 0.01, played, "APIStatusError 400"))

    assert len(played) == 1


@pytest.mark.parametrize("dialogs", [DIALOGS, DIALOGS[:1]], ids=["pierwsza", "ostatnia"])
def test_retry_over_the_limit_leaves_the_dialog_for_later(tmp_path, dialogs):
    reserve = dialog_reserve(1, LLM_MODEL, IN_2026)
    played = []
    play = busy_for(1, reserve, played)

    finished, budget = run(
        plan_jobs(dialogs, 1, [Variant("obecny")]), tmp_path, play, 1.5 * reserve, 1
    )

    assert not finished
    assert len(played) == 1
    assert budget.spent() == pytest.approx(reserve)
    assert keys(tmp_path / "wyniki.jsonl") == []


def test_pilot_uses_five_old_dialogs_that_fit_in_its_limit():
    chosen = [dialog for dialog in OLD_DIALOGS if dialog.name in PILOT_DIALOGS]

    assert len(chosen) == len(PILOT_DIALOGS) == 5
    dearest = max(
        dialog_reserve(len(dialog.turns), variant.model, IN_2027)
        for dialog in chosen
        for variant in VARIANTS
    )
    assert dearest < PILOT_LIMIT_USD == 0.5


def test_forecast_counts_client_turns():
    rows = [
        {"variant": "obecny", "dialog": "a", "usd": 0.01},
        {"variant": "obecny", "dialog": "b", "usd": 0.02},
    ]
    turns = sum(len(dialog.turns) for dialog in TRUST_DIALOGS)

    found = forecast(rows, {"a": 1, "b": 2})

    assert found == {"obecny": pytest.approx(0.01 * turns * 5)}


# --- Pomiary z rozmowy ---


class ScriptedStream(llm.LLMStream):
    def __init__(self, model, reply, **options):
        super().__init__(model, **options)
        self.reply = reply

    async def _run(self):
        # Lista to kolejne próby tej samej odpowiedzi.
        reply = self.reply.pop(0) if isinstance(self.reply, list) else self.reply
        # Zegar Windows bywa niedokładny o 16 ms.
        await asyncio.sleep(0.05)
        if isinstance(reply, Exception):
            if not isinstance(self.reply, list):
                self.reply = "Jestem z powrotem."
            raise reply
        if isinstance(reply, float):
            await asyncio.sleep(reply)
        tool = isinstance(reply, tuple)
        calls = []
        if tool:
            name, arguments = reply
            call = {"name": name, "arguments": json.dumps(arguments), "call_id": name}
            calls = [llm.FunctionToolCall(**call)]
        delta = llm.ChoiceDelta(
            role="assistant", content=None if tool else str(reply), tool_calls=calls
        )
        self._event_ch.send_nowait(llm.ChatChunk(id="1", delta=delta))
        # „Myślenie” jest już w `completion_tokens`.
        usage = llm.CompletionUsage(
            completion_tokens=50,
            prompt_tokens=1000 + len(self._chat_ctx.items),
            prompt_cached_tokens=700,
            reasoning_tokens=30,
            total_tokens=1050,
        )
        self._event_ch.send_nowait(llm.ChatChunk(id="1", usage=usage))


class ScriptedLLM(llm.LLM):
    """Jeden model dla wielu rozmów. Odpowiedź wybiera pierwsza wypowiedź klienta."""

    def __init__(self, **scripts):
        super().__init__()
        self.scripts = {key: list(replies) for key, replies in scripts.items()}

    def chat(self, *, chat_ctx, tools=None, conn_options=None, **_):
        first = next(m.text_content for m in chat_ctx.messages() if m.role == "user")
        reply = self.scripts[first].pop(0)
        return ScriptedStream(
            *(self, reply), chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options
        )


@pytest.fixture
def stock(sample_cars):
    return [Car(**car) for car in sample_cars]


def offer_of(*cars):
    found = SearchResult(list(cars), None, len(cars))
    return SimpleNamespace(search=lambda *_: found, get_car=lambda _: cars[0])


def test_measurements_go_to_the_dialog_that_asked(stock):
    model = ScriptedLLM(Ala=["Tak."], Ola=["Tak.", "Nie."])
    dialogs = [Dialog("a", [Turn("Ala")]), Dialog("b", [Turn("Ola"), Turn("Ola")])]

    async def both():
        return await asyncio.gather(
            *(run_dialog(model, dialog, stock, offer_of(*stock[:1])) for dialog in dialogs)
        )

    first, second = asyncio.run(both())

    assert (len(first.calls), len(second.calls)) == (1, 2)
    call = first.calls[0]
    assert (call.cached_tokens, call.output_tokens) == (700, 50)
    assert call.input_tokens > 1000
    assert call.first_s >= 0.03


def test_save_stopped_by_the_consent_check_is_counted_in_both_agents(stock):
    drive = {"car_id": 1, "day": "2027-01-04", "hour": 10, "name": "Anna", "phone": "601234045"}
    dialog = Dialog(
        "zgoda",
        [
            Turn("Kia"),
            Turn("Poniedziałek, 10:00, Anna, 601 234 045"),
            Turn("A jaki ma kolor?"),
            Turn("Tak, zgadza się."),
        ],
    )

    for variant in VARIANTS[:2]:
        model = ScriptedLLM(
            Kia=[
                *(("search_cars", {}), "Mam auto Kia Sportage."),
                ("check_drive", drive),
                *(("save_drive", {}), "Biały. Czy zapisać tę jazdę?"),
                ("save_drive", {}),
            ]
        )

        outcome = asyncio.run(
            run_dialog(model, dialog, stock, offer_of(stock[0]), variant.agent_class)
        )

        assert outcome.stopped_saves == 1, variant.name
        # Scenariusz tego testu nie przewiduje zapisu, więc kontrola liczy go jako błąd.
        assert "tura 4: zapisy" in " ".join(outcome.problems)
        assert "Jazda zapisana" in outcome.lines[-1]


def job_for(*says):
    return next(plan_jobs([Dialog("rozmowa", [Turn(one) for one in says])], 1, [Variant("obecny")]))


def test_row_has_everything_the_report_needs(stock):
    model = ScriptedLLM(Ala=["Kia Sportage kosztuje 12 345 zł."])

    row = asyncio.run(run_job(job_for("Ala"), model, stock, offer_of(), day=lambda: IN_2026))

    assert (row["variant"], row["dialog"], row["repeat"]) == ("obecny", "rozmowa", 1)
    assert (row["blocked"], row["wrong_prices"], row["without_consent"]) == (1, [], 0)
    assert (row["error"], row["model_failed"], row["stopped_saves"]) == (None, False, 0)
    call = ModelCall(**row["calls"][0])
    assert row["usd"] == pytest.approx(call_cost(call, LLM_MODEL, IN_2026))
    assert json.loads(json.dumps(row)) == row


def test_interrupted_dialog_keeps_its_measurements_and_pays_for_the_lost_call(stock):
    model = ScriptedLLM(Ala=["Tak.", 30.0])

    row = asyncio.run(
        run_job(job_for("Ala", "Ola"), model, stock, offer_of(), 1.0, lambda: IN_2026)
    )

    assert row["error"] == "TimeoutError"
    assert row["problems"]
    known = call_cost(ModelCall(**row["calls"][0]), LLM_MODEL, IN_2026)
    assert row["usd"] >= known + call_cost(LARGEST_CALL, LLM_MODEL, IN_2026) - 1e-9


def test_failed_attempt_of_the_model_is_recorded(stock):
    busy = APIStatusError("limit", status_code=429)
    model = ScriptedLLM(Ala=[busy])

    row = asyncio.run(run_job(job_for("Ala"), model, stock, offer_of(), day=lambda: IN_2026))

    assert row["model_errors"] == ["APIStatusError 429"]
    assert not row["model_failed"]
    assert row["usd"] > call_cost(LARGEST_CALL, LLM_MODEL, IN_2026)


DOWN = APIConnectionError("przerwa w usłudze")
BUSY = APIStatusError("limit", status_code=429)
EMPTY = APIStatusError("brak treści", retryable=True)


def play_failing(monkeypatch, stock, *replies, says=("Ala", "Ola")):
    limits = APIConnectOptions(max_retry=2, retry_interval=0.0, timeout=2.0)
    monkeypatch.setattr("probe.check_dialogs.MODEL_RETRIES", limits)
    model = ScriptedLLM(Ala=replies)
    row = asyncio.run(run_job(job_for(*says), model, stock, offer_of(), day=lambda: IN_2026))
    return row, model.scripts["Ala"]


@pytest.mark.parametrize(
    "attempts",
    [[DOWN] * 3, [BUSY] * 3, [BUSY, EMPTY, EMPTY], [EMPTY, DOWN, EMPTY]],
    ids=["sieć", "limit", "limit, potem pusto", "pusto wokół przerwy"],
)
@pytest.mark.parametrize("turn", [1, 2])
def test_outage_sentence_after_a_service_error_means_another_try(
    monkeypatch, stock, attempts, turn
):
    before = ["Słucham."] * (turn - 1)

    row, left = play_failing(monkeypatch, stock, *before, list(attempts), "Dalej.", "Dalej.")

    assert "chwilowy problem" in row["lines"][-1]
    assert is_service_failure(row)
    assert f"tura {turn}: awaria usługi" in row["problems"]
    # Każda nieudana próba jest policzona, a dalszych tur nie warto opłacać.
    assert len(row["model_errors"]) == 3
    assert left == ["Dalej."] * 2


def test_empty_answers_without_a_service_error_stay_the_mistake_of_the_agent(monkeypatch, stock):
    row, left = play_failing(monkeypatch, stock, [EMPTY] * 3, [BUSY, "Słucham."])

    assert "chwilowy problem" in row["lines"][1]
    assert len(row["model_errors"]) == 4
    # Późniejszy, naprawiony błąd usługi nie zmienia oceny pustej odpowiedzi.
    assert not is_service_failure(row)
    assert not row["model_failed"]
    assert left == []


def test_service_error_fixed_by_a_retry_is_not_a_failure(monkeypatch, stock):
    row, _ = play_failing(monkeypatch, stock, [DOWN, "Słucham."], "Dobrze.")

    assert not row["model_failed"]
    assert row["problems"] == []


@pytest.mark.parametrize(
    ("reply", "errors", "failed"),
    [
        ("", ["APIConnectionError"], True),
        ("", ["APIStatusError -1"], False),
        ("", [], False),
        ("Dobrze.", ["APIConnectionError"], False),
    ],
)
def test_silence_is_a_failure_only_after_a_service_error(reply, errors, failed):
    outcome = Outcome(model_errors=["APIStatusError 429", *errors])

    note_failure(outcome, reply, 1)

    assert outcome.model_failed is failed
    assert len(outcome.model_errors) == 1 + len(errors)


def test_test_dialogs_retry_like_the_live_agent():
    assert check_dialogs.MODEL_RETRIES is main.MODEL_RETRIES


# --- Aplikacja ---


def test_application_does_not_know_the_agent_without_guards():
    for folder in ("app", "voice_agent"):
        for path in (PROJECT_ROOT / folder).rglob("*.py"):
            code = path.read_text(encoding="utf-8")
            assert "UnguardedAgent" not in code, path
            assert "import probe" not in code and "from probe" not in code, path


def test_running_agent_does_not_load_the_comparison():
    check = "import sys, voice_agent.main; print([m for m in sys.modules if m[:5] == 'probe'])"

    loaded = subprocess.run(
        [sys.executable, "-c", check], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True
    )

    assert loaded.stdout.strip() == "[]"


def test_current_variant_is_the_agent_from_the_application():
    current = VARIANTS[0]

    assert (current.name, current.model, current.thinking_level) == ("obecny", LLM_MODEL, None)
    assert current.agent_class is main.DealerAgent
