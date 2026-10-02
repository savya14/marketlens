from pathlib import Path

import pytest
from pydantic import ValidationError

from marketlens.core.config import Settings, get_settings

DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"
REDIS_URL = "redis://:secret@localhost:6379/0"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DATABASE_URL", "REDIS_URL", "LOG_LEVEL", "UNIVERSE_FILE"):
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
