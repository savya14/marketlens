from pathlib import Path

import pytest
from pydantic import ValidationError

from marketlens.core.config import Settings, get_settings

DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"
REDIS_URL = "redis://:secret@localhost:6379/0"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "DATABASE_URL",
        "REDIS_URL",
        "LOG_LEVEL",
        "UNIVERSE_FILE",
        "SEC_USER_AGENT",
        "SEC_MAX_RPS",
        "RAW_DATA_DIR",
        "ADMIN_TOKEN",
        "CONCEPT_MAP_FILE",
        "PUBLIC_RATE_LIMIT_PER_MINUTE",
        "TRUSTED_PROXY_IPS",
        "WEB_SERVER_IPS",
        "WEB_RATE_LIMIT_PER_MINUTE",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def required_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("REDIS_URL", REDIS_URL)


def test_reads_values_from_environment(required_env: None) -> None:
    settings = Settings(_env_file=None)

    assert str(settings.database_url) == DATABASE_URL
    assert str(settings.redis_url) == REDIS_URL


def test_defaults(required_env: None) -> None:
    settings = Settings(_env_file=None)

    assert settings.log_level == "INFO"
    assert settings.universe_file == Path("config/universe.yaml")
    assert settings.sec_user_agent is None
    assert settings.sec_max_rps == 8
    assert settings.raw_data_dir == Path("data/raw")


def test_missing_required_value_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", REDIS_URL)

    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


def test_log_level_is_case_insensitive(required_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "debug")

    assert Settings(_env_file=None).log_level == "DEBUG"


def test_invalid_log_level_fails(required_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "LOUD")

    with pytest.raises(ValidationError, match="log_level"):
        Settings(_env_file=None)


def test_invalid_database_url_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "not-a-url")
    monkeypatch.setenv("REDIS_URL", REDIS_URL)

    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("name", "value", "private"),
    [
        ("DATABASE_URL", "postgres//ml:private-word@localhost/x", "private-word"),
        ("REDIS_URL", "private-word", "private-word"),
        ("SEC_USER_AGENT", "MarketLens private.word at example.test", "private.word"),
        ("ADMIN_TOKEN", "private-word", "private-word"),
        ("ALERT_WEBHOOK_URL", "private-word", "private-word"),
        ("TRUSTED_PROXY_IPS", "private-word", "private-word"),
    ],
)
def test_an_error_names_the_setting_and_never_shows_its_value(
    required_env: None, monkeypatch: pytest.MonkeyPatch, name: str, value: str, private: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError) as raised:
        Settings(_env_file=None)

    assert name.lower() in str(raised.value)
    assert private not in str(raised.value)


def test_env_file_extras_are_ignored(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"DATABASE_URL={DATABASE_URL}\nREDIS_URL={REDIS_URL}\nPOSTGRES_USER=ml\nREDIS_PASSWORD=x\n"
    )

    settings = Settings(_env_file=env_file)

    assert str(settings.database_url) == DATABASE_URL


def test_get_settings_is_cached(required_env: None) -> None:
    get_settings.cache_clear()
    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()


def test_reads_sec_values_from_environment(
    required_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SEC_USER_AGENT", "MarketLens dev@marketlens.test")
    monkeypatch.setenv("SEC_MAX_RPS", "5")
    monkeypatch.setenv("RAW_DATA_DIR", "/data/raw")

    settings = Settings(_env_file=None)

    assert settings.sec_user_agent == "MarketLens dev@marketlens.test"
    assert settings.sec_max_rps == 5
    assert settings.raw_data_dir == Path("/data/raw")


def test_the_data_is_not_updated_unasked_unless_the_setting_says_so(
    required_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("UPDATE_ON_OPEN", raising=False)
    assert Settings(_env_file=None).update_on_open is False

    monkeypatch.setenv("UPDATE_ON_OPEN", "true")
    assert Settings(_env_file=None).update_on_open is True


def test_sec_user_agent_is_stripped(required_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEC_USER_AGENT", "  MarketLens a@b.co  ")

    assert Settings(_env_file=None).sec_user_agent == "MarketLens a@b.co"


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_sec_user_agent_counts_as_unset(
    required_env: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("SEC_USER_AGENT", value)

    assert Settings(_env_file=None).sec_user_agent is None


@pytest.mark.parametrize("value", ["MarketLens", "MarketLens a@b", "MarketLens @x.com"])
def test_sec_user_agent_without_email_fails(
    required_env: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("SEC_USER_AGENT", value)

    with pytest.raises(ValidationError, match="sec_user_agent"):
        Settings(_env_file=None)


@pytest.mark.parametrize("value", ["2.5", "10"])
def test_sec_max_rps_accepts_values_up_to_the_sec_limit(
    required_env: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("SEC_MAX_RPS", value)

    assert Settings(_env_file=None).sec_max_rps == float(value)


@pytest.mark.parametrize("value", ["0", "-1", "10.5", "abc"])
def test_invalid_sec_max_rps_fails(
    required_env: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("SEC_MAX_RPS", value)

    with pytest.raises(ValidationError, match="sec_max_rps"):
        Settings(_env_file=None)


def test_env_example_is_a_valid_configuration() -> None:
    env_example = Path(__file__).resolve().parents[2] / ".env.example"

    settings = Settings(_env_file=env_example)

    assert settings.sec_user_agent is not None
    assert settings.sec_max_rps == 8
    assert settings.raw_data_dir == Path("data/raw")


def test_the_admin_token_is_off_by_default_and_never_printed(required_env: None) -> None:
    settings = Settings(_env_file=None)
    assert settings.admin_token is None
    assert settings.concept_map_file == Path("config/concept_map.yaml")
    assert settings.splits_file == Path("config/splits.yaml")

    with_token = Settings(_env_file=None, admin_token="x" * 40)
    assert with_token.admin_token is not None
    assert with_token.admin_token.get_secret_value() == "x" * 40
    assert "x" * 40 not in repr(with_token)


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_blank_admin_token_means_none(required_env: None, blank: str) -> None:
    assert Settings(_env_file=None, admin_token=blank).admin_token is None


def test_a_short_admin_token_is_refused(required_env: None) -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(_env_file=None, admin_token="short")


def test_the_admin_token_comes_from_the_environment_and_is_trimmed(
    required_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADMIN_TOKEN", "  " + "y" * 32 + "\n")

    settings = Settings(_env_file=None)

    assert settings.admin_token is not None
    assert settings.admin_token.get_secret_value() == "y" * 32


@pytest.mark.parametrize("blank", ["", "  "])
def test_a_blank_alert_webhook_means_none(required_env: None, blank: str) -> None:
    """Compose passes an empty string when .env has no line for it."""
    assert Settings(_env_file=None).alert_webhook_url is None
    assert Settings(_env_file=None, alert_webhook_url=blank).alert_webhook_url is None


def test_the_alert_webhook_is_a_url_and_is_never_printed(required_env: None) -> None:
    settings = Settings(_env_file=None, alert_webhook_url=" https://discord.test/hook/s3cret\n")

    assert settings.alert_webhook_url is not None
    assert settings.alert_webhook_url.get_secret_value() == "https://discord.test/hook/s3cret"
    assert "s3cret" not in repr(settings)
    with pytest.raises(ValidationError, match="starts with https://"):
        Settings(_env_file=None, alert_webhook_url="discord.test/hook")


def test_the_public_rate_limit_is_120_unless_set_and_at_least_one(
    required_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Settings(_env_file=None).public_rate_limit_per_minute == 120

    monkeypatch.setenv("PUBLIC_RATE_LIMIT_PER_MINUTE", "0")

    with pytest.raises(ValidationError, match="public_rate_limit_per_minute"):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("", []), ("172.30.50.10", ["172.30.50.10"]), (" 10.0.0.1, ::1 ,", ["10.0.0.1", "::1"])],
)
@pytest.mark.parametrize("name", ["trusted_proxy_ips", "web_server_ips"])
def test_addresses_are_a_comma_separated_list(
    required_env: None, monkeypatch: pytest.MonkeyPatch, name: str, value: str, expected: list[str]
) -> None:
    assert getattr(Settings(_env_file=None), name) == ()

    monkeypatch.setenv(name.upper(), value)

    assert [str(ip) for ip in getattr(Settings(_env_file=None), name)] == expected


@pytest.mark.parametrize("value", ["172.30.50.0/24", "caddy", "*"])
@pytest.mark.parametrize("name", ["trusted_proxy_ips", "web_server_ips"])
def test_an_address_is_never_a_range_or_a_name(
    required_env: None, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name.upper(), value)

    with pytest.raises(ValidationError, match=name):
        Settings(_env_file=None)


def test_the_web_server_gets_1200_requests_a_minute_unless_set(required_env: None) -> None:
    assert Settings(_env_file=None).web_rate_limit_per_minute == 1200
    with pytest.raises(ValidationError, match="web_rate_limit_per_minute"):
        Settings(_env_file=None, web_rate_limit_per_minute=0)
