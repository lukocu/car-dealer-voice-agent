import logging

import pytest
from livekit.agents import APIError, APIStatusError

from voice_agent.private_logs import HIDDEN, LOGGERS, hide_client_data, hide_private_fields

SENTENCE = "Imię Anna, numer 601234045"


@pytest.fixture
def private_logs(caplog):
    hide_client_data()
    caplog.set_level(logging.DEBUG)
    yield caplog
    for name in LOGGERS:
        logging.getLogger(name).removeFilter(hide_private_fields)


@pytest.mark.parametrize("plugin", ["deepgram", "elevenlabs", "google"])
def test_speech_plugins_hide_client_data(private_logs, plugin):
    __import__(f"livekit.plugins.{plugin}")

    logging.getLogger(f"livekit.plugins.{plugin}").warning("błąd", extra={"lk.pii.data": SENTENCE})

    (record,) = private_logs.records
    assert vars(record)["lk.pii.data"] == HIDDEN


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (APIError(f"no audio for text: {SENTENCE}"), "brak"),
        (APIStatusError(SENTENCE, status_code=401), "401"),
    ],
)
def test_failed_voice_does_not_log_the_sentence(private_logs, error, code):
    try:
        raise error from ValueError(SENTENCE)
    except APIError:
        logging.getLogger("livekit.agents").exception("TTS failed")

    assert "Anna" not in private_logs.text
    assert f"{type(error).__name__}, kod {code}" in private_logs.text


def test_our_mistakes_keep_their_message(private_logs):
    try:
        raise ValueError(f"zła liczba {3 + 4}")
    except ValueError:
        logging.getLogger("livekit.agents").exception("błąd")

    assert "zła liczba 7" in private_logs.text
