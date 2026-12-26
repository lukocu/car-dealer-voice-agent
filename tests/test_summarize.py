import json

import pytest

from probe.summarize import (
    Usage,
    cost,
    count_corrections,
    load_sessions,
    print_booking,
    print_sessions,
    read_usage,
    report,
)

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
    result = cost(Usage(2.0, 20_000, 400, 1_000))

    assert result.per_minute == pytest.approx(0.0048 + 0.00385 + 0.015)
    assert result.monthly_list == pytest.approx(11.825)
    # 250 000 znaków mieści się w darmowym limicie.
    assert result.monthly_after_free == pytest.approx(4.325)


def test_characters_above_free_limit_are_paid():
    # 3000 znaków na minutę to 1,5 mln miesięcznie, z czego płatne jest 0,5 mln.
    result = cost(Usage(1.0, 0, 0, 3_000))

    assert result.monthly_after_free == pytest.approx(500 * 0.0048 + 15)


def test_no_talk_has_no_cost():
    assert cost(Usage()) is None


QUESTION = {"type": "message", "role": "user", "interrupted": False}


def save(folder, name, *rows):
    text = "".join(json.dumps(row) + "\n" for row in rows)
    (folder / f"{name}.jsonl").write_text(text, encoding="utf-8")


def test_only_sessions_since_the_given_time_are_read(tmp_path):
    for name in ("20261225-200000-nova", "20261226-145959", "20261226-150000"):
        save(tmp_path, name, QUESTION, reply(1.0))

    assert len(load_sessions(tmp_path)) == 3
    assert load_sessions(tmp_path, "20261226-1500") == {"20261226-150000": [QUESTION, reply(1.0)]}


def test_session_without_a_question_does_not_shift_the_numbers(tmp_path, capsys):
    save(tmp_path, "20261226-150000", reply(1.0), USAGE_ROW)
    save(tmp_path, "20261226-151000", QUESTION, reply(1.4), QUESTION, {"type": "error"}, USAGE_ROW)

    print_sessions(load_sessions(tmp_path))

    lines = capsys.readouterr().out.splitlines()
    assert lines[1].split() == ["1", "20261226-151000", "2.0", "2", "0", "1", "1.40", "s"]


@pytest.mark.parametrize(("count", "enough"), [(39, False), (40, True)])
def test_report_requires_forty_measured_replies(count, enough, capsys):
    greeting = {"type": "message", "role": "assistant", "interrupted": True}

    assert report([greeting, *[reply(1.0)] * count]) is enough
    assert f"{count} odpowiedzi" in capsys.readouterr().out


def test_reply_after_search_is_reported_separately(capsys):
    rows = [reply(1.0), reply(1.2) | {"filler": True}, reply(2.0) | {"search": True}]

    report([*rows, {"type": "price_blocked"}])

    printed = capsys.readouterr().out
    assert "2 odpowiedzi" in printed
    assert "po sprawdzeniu oferty: 1 odpowiedzi, mediana 2.00 s" in printed
    assert "„Już sprawdzam” po 1.20 s" in printed
    assert "blokadę cen: 1" in printed


def checked(phone="601234045", day="2026-12-29", hour=10):
    details = {"car_id": 1, "day": day, "hour": hour, "name": "Anna", "phone": phone}
    call = {"name": "check_drive", "arguments": json.dumps(details)}
    return {"type": "tools", "calls": [call]}


def test_corrections_of_phone_and_term_are_counted():
    rows = [checked(), checked("601 234 045"), checked("601234046"), checked("601234046", hour=11)]

    assert count_corrections(rows) == (1, 1)
    # Bez zapisu treści nie wiadomo, czy były poprawki.
    assert count_corrections([QUESTION, reply(1.0)]) is None


def test_next_conversation_is_not_a_correction(capsys):
    print_booking([[checked()], [checked("512007386", hour=12)]])

    assert "poprawki numeru: 0, poprawki terminu: 0" in capsys.readouterr().out


def test_booking_summary_has_no_client_data(capsys):
    booked = reply(1.8) | {"booking": True, "text": "Anna, 601 234 045, we wtorek o 10:00"}
    session = [checked(), booked, checked("601234046"), {"type": "term_blocked"}]

    print_sessions({"20261229-150000": session})
    report(session)
    print_booking([session])

    printed = capsys.readouterr().out
    assert "przy umawianiu jazdy: 1 odpowiedzi, mediana 1.80 s, 95% do 1.80 s" in printed
    assert "blokadę terminów: 1" in printed
    assert "poprawki numeru: 1, poprawki terminu: 0" in printed
    assert not any(value in printed for value in ("Anna", "601", "045", "wtorek", "10:00"))


@pytest.mark.parametrize(("count", "enough"), [(39, False), (40, True)])
def test_booking_replies_count_towards_the_required_number(count, enough, capsys):
    booked = [reply(2.0) | {"booking": True}] * (count - 10)
    searched = [reply(9.0) | {"search": True}] * 5

    assert print_booking([[*[reply(1.0)] * 10, *booked, *searched]]) is enough
    printed = capsys.readouterr().out
    assert f"razem ze zwykłymi: {count} odpowiedzi (potrzeba 40), mediana 2.00 s" in printed
