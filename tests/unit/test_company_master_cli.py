"""The command line entry point of the company master sync. No database, Redis or network."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import structlog

from marketlens.core.config import Settings, get_settings
from marketlens.core.errors import MarketLensError
from marketlens.ingestion import company_master
from marketlens.ingestion.company_master import SyncResult, UnknownTickerError, main
from marketlens.ingestion.edgar_client import EdgarBlocked
from tests.conftest import ROOT

DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"
REDIS_URL = "redis://:secret@localhost:6379/0"
USER_AGENT = "MarketLens tests@marketlens.test"
UNIVERSE_FILE = ROOT / "config" / "universe.yaml"


@pytest.fixture(autouse=True)
def environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    for name in ("LOG_LEVEL", "UNIVERSE_FILE", "SEC_USER_AGENT", "SEC_MAX_RPS", "RAW_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("REDIS_URL", REDIS_URL)
    monkeypatch.setenv("SEC_USER_AGENT", USER_AGENT)
    monkeypatch.chdir(tmp_path)  # Settings reads ./.env; an empty directory keeps tests hermetic
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    structlog.contextvars.clear_contextvars()
    structlog.reset_defaults()


def test_prints_the_result_and_exits_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_sync(settings: Settings) -> SyncResult:
        return SyncResult(inserted=50, updated=0, unchanged=0, deactivated=0)

    monkeypatch.setattr(company_master, "sync_company_master", fake_sync)

    assert main() == 0

    captured = capsys.readouterr()
    assert captured.out == "SyncResult(inserted=50, updated=0, unchanged=0, deactivated=0)\n"
    assert captured.err == ""


def test_runs_the_sync_with_settings_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: list[Settings] = []

    async def fake_sync(settings: Settings) -> SyncResult:
        received.append(settings)
        return SyncResult(0, 0, 0, 0)

    monkeypatch.setattr(company_master, "sync_company_master", fake_sync)

    main()

    (settings,) = received
    assert settings.sec_user_agent == USER_AGENT
    assert str(settings.redis_url) == REDIS_URL


@pytest.mark.parametrize(
    "error",
    [
        UnknownTickerError("not in the SEC ticker map: ['ZZZZ']"),
        EdgarBlocked("SEC refused the request", status_code=403),
    ],
    ids=["company-master-error", "edgar-error"],
)
def test_a_domain_error_exits_one_with_a_single_line_on_stderr(
    error: MarketLensError,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def failing_sync(settings: Settings) -> SyncResult:
        raise error

    monkeypatch.setattr(company_master, "sync_company_master", failing_sync)

    assert main() == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: {type(error).__name__}: {error}\n"


def test_an_unexpected_error_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken_sync(settings: Settings) -> SyncResult:
        raise RuntimeError("a bug, not a domain error")

    monkeypatch.setattr(company_master, "sync_company_master", broken_sync)

    with pytest.raises(RuntimeError):
        main()


def test_python_dash_m_runs_the_module_and_reports_a_missing_user_agent(tmp_path: Path) -> None:
    # A real subprocess proves the `-m` wiring. It runs in an empty directory, so no .env is read,
    # and without SEC_USER_AGENT the client refuses before any connection is made.
    env = {
        "PATH": os.environ["PATH"],
        "DATABASE_URL": DATABASE_URL,
        "REDIS_URL": REDIS_URL,
        "UNIVERSE_FILE": str(UNIVERSE_FILE),
    }

    done = subprocess.run(
        [sys.executable, "-m", "marketlens.ingestion.company_master"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert done.returncode == 1
    assert done.stdout == ""
    assert done.stderr == (
        "error: EdgarConfigError: SEC_USER_AGENT must be set and include a contact email\n"
    )
