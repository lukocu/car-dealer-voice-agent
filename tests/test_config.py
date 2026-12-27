from pathlib import Path

import pytest

from voice_agent.config import (
    ConfigError,
    calendar_enabled,
    load_allowed_origins,
    load_calendar_settings,
    load_settings,
    ratings_enabled,
)


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    credentials = tmp_path / "account.json"
    credentials.write_text("{}")
    return {
        "DEEPGRAM_API_KEY": "tajny-klucz",
        "GOOGLE_APPLICATION_CREDENTIALS": str(credentials),
        "GOOGLE_CLOUD_PROJECT": "projekt",
        "GOOGLE_CLOUD_LOCATION": "eu",
    }


def test_loads_complete_settings(env):
    settings = load_settings(env)

    assert settings.deepgram_api_key == "tajny-klucz"
    assert settings.google_credentials_file.is_file()
    assert settings.google_cloud_project == "projekt"
    assert settings.google_cloud_location == "eu"


@pytest.mark.parametrize("value", [None, "", "  "])
@pytest.mark.parametrize(
    "name",
    [
        "DEEPGRAM_API_KEY",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GOOGLE_CLOUD_PROJECT",
        "GOOGLE_CLOUD_LOCATION",
    ],
)
def test_missing_field_is_named(env, name, value):
    env[name] = value

    with pytest.raises(ConfigError) as error:
        load_settings(env)

    assert str(error.value) == f"Uzupełnij w pliku .env: {name}"


def test_missing_credentials_file_does_not_reveal_value(env):
    env["GOOGLE_APPLICATION_CREDENTIALS"] = "wklejona-tajna-wartosc"

    with pytest.raises(ConfigError, match="GOOGLE_APPLICATION_CREDENTIALS") as error:
        load_settings(env)

    assert "wklejona-tajna-wartosc" not in str(error.value)


def test_settings_repr_hides_key(env):
    assert "tajny-klucz" not in repr(load_settings(env))


def test_any_other_value_turns_ratings_off():
    for value in (" 0 ", "nie", "false", "off"):
        assert not ratings_enabled({"RATE_CONVERSATIONS": value})
    assert ratings_enabled({"RATE_CONVERSATIONS": "1"})
    assert ratings_enabled({"RATE_CONVERSATIONS": ""})
    assert ratings_enabled({})


def test_own_page_addresses_are_added_to_local_ones():
    local = load_allowed_origins({})

    assert "http://127.0.0.1:8000" in local
    assert "*" not in local
    added = load_allowed_origins({"ALLOWED_ORIGINS": "https://a.test, https://b.test,"}) - local
    assert added == {"https://a.test", "https://b.test"}


def test_empty_or_zero_calendar_is_off():
    for env in ({}, {"GOOGLE_CALENDAR_ID": " "}, {"GOOGLE_CALENDAR_ID": " 0 "}):
        assert not calendar_enabled(env)
    assert calendar_enabled({"GOOGLE_CALENDAR_ID": "jazdy@test"})


def test_tests_never_use_the_real_calendar():
    assert not calendar_enabled()


def test_calendar_needs_only_its_own_fields_and_hides_the_address(env):
    names = ("DEEPGRAM_API_KEY", "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION")
    env = {name: value for name, value in env.items() if name not in names}

    settings = load_calendar_settings(env | {"GOOGLE_CALENDAR_ID": "jazdy@test"})

    assert settings.calendar_id == "jazdy@test"
    assert "jazdy@test" not in repr(settings)
    with pytest.raises(ConfigError, match="GOOGLE_CALENDAR_ID"):
        load_calendar_settings(env)
