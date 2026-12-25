import json

import pytest

from probe.summarize import Usage, cost, load_sessions, read_usage, report

USAGE_ROW = {
    "type": "usage",
    "models": [
        {"type": "stt_usage", "audio_duration": 120.0},
        {"type": "llm_usage", "input_tokens": 20_000, "output_tokens": 400},
        {"type": "tts_usage", "characters_count": 1_000, "audio_duration": 60.0},
    ],
}


def reply(latency):
    return {"type": "message", "role": "assistant", "interrupted": False, "e2e_latency": latency}


def test_usage_is_summed_over_sessions():
    assert read_usage([USAGE_ROW, reply(1.0), USAGE_ROW]) == Usage(4.0, 40_000, 800, 2_000)


def test_cost_matches_manual_calculation():
    # Minuta: 0.0048 mowa + (10 000 * 0.33 + 200 * 2.75) / 1 mln + 500 znaków * 30 / 1 mln.
    result = cost(Usage(2.0, 20_000, 400, 1_000), "nova")

    assert result.per_minute == pytest.approx(0.0048 + 0.00385 + 0.015)
    assert result.monthly_list == pytest.approx(11.825)
    # 250 000 znaków mieści się w darmowym limicie.
    assert result.monthly_after_free == pytest.approx(4.325)


def test_characters_above_free_limit_are_paid():
    # 3000 znaków na minutę to 1,5 mln miesięcznie, z czego płatne jest 0,5 mln.
    result = cost(Usage(1.0, 0, 0, 3_000), "flux")

    assert result.monthly_after_free == pytest.approx(500 * 0.0078 + 15)


def test_no_talk_has_no_cost():
    assert cost(Usage(), "nova") is None


def test_sessions_are_grouped_by_variant(tmp_path):
    for name in ("20261225-200000-nova", "20261225-210000-nova", "20261225-220000-flux"):
        (tmp_path / f"{name}.jsonl").write_text(json.dumps(reply(1.0)) + "\n", encoding="utf-8")

    sessions = load_sessions(tmp_path)

    assert {variant: len(rows) for variant, rows in sessions.items()} == {"nova": 2, "flux": 1}


@pytest.mark.parametrize(("count", "enough"), [(39, False), (40, True)])
def test_report_requires_forty_measured_replies(count, enough, capsys):
    greeting = {"type": "message", "role": "assistant", "interrupted": True}

    assert report("nova", [greeting, *[reply(1.0)] * count]) is enough
    assert f"{count} odpowiedzi" in capsys.readouterr().out
