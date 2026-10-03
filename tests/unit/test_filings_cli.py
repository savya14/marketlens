"""The command line entry point of filing discovery. No database, Redis or network."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import structlog

from marketlens.core.config import Settings, get_settings
from marketlens.core.errors import MarketLensError
from marketlens.ingestion import filings
from marketlens.ingestion.edgar_client import EdgarBlocked
from marketlens.ingestion.filings import DiscoverResult, NoCompaniesError, main

DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"
REDIS_URL = "redis://:secret@localhost:6379/0"
USER_AGENT = "MarketLens tests@marketlens.test"


def result(
    failed: list[str] | None = None, no_annual_report: list[str] | None = None
) -> DiscoverResult:
    return DiscoverResult(
        companies=48,
        inserted=3120,
        already_known=0,
        amendments_skipped=41,
        pages_fetched=96,
        pages_skipped=12,
        failed=failed or [],
        no_annual_report=no_annual_report or [],
    )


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
    async def fake_discover(settings: Settings) -> DiscoverResult:
        return result()

    monkeypatch.setattr(filings, "discover_filings", fake_discover)

    assert main() == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "DiscoverResult(companies=48, inserted=3120, already_known=0, amendments_skipped=41, "
        "pages_fetched=96, pages_skipped=12, failed=[], no_annual_report=[])\n"
    )
    assert captured.err == ""


def test_runs_discovery_with_settings_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: list[Settings] = []

    async def fake_discover(settings: Settings) -> DiscoverResult:
        received.append(settings)
        return result()

    monkeypatch.setattr(filings, "discover_filings", fake_discover)

    main()

    (settings,) = received
    assert settings.sec_user_agent == USER_AGENT


def test_failed_companies_print_the_result_first_then_exit_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_discover(settings: Settings) -> DiscoverResult:
        return result(failed=["BRK-B", "PLTR"])

    monkeypatch.setattr(filings, "discover_filings", fake_discover)

    assert main() == 1

    captured = capsys.readouterr()
    assert captured.out.startswith("DiscoverResult(companies=48")
    assert captured.out.endswith("failed=['BRK-B', 'PLTR'], no_annual_report=[])\n")
    assert captured.err == "error: discovery failed for BRK-B, PLTR (see the log)\n"


NO_ANNUAL_REPORT_LINE = (
    "error: no 10-K since 2019-01-01 for XOM; check that the ticker's CIK is the company's own "
    "filer (a reorganization can leave the history under a predecessor)\n"
)


def test_a_company_without_a_10k_prints_the_result_first_then_exits_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_discover(settings: Settings) -> DiscoverResult:
        return result(no_annual_report=["XOM"])

    monkeypatch.setattr(filings, "discover_filings", fake_discover)

    assert main() == 1

    captured = capsys.readouterr()
    assert captured.out.startswith("DiscoverResult(companies=48")
    assert captured.out.endswith("failed=[], no_annual_report=['XOM'])\n")
    assert captured.err == NO_ANNUAL_REPORT_LINE


def test_both_problems_are_reported_and_exit_is_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_discover(settings: Settings) -> DiscoverResult:
        return result(failed=["PLTR"], no_annual_report=["XOM"])

    monkeypatch.setattr(filings, "discover_filings", fake_discover)

    assert main() == 1

    assert capsys.readouterr().err == (
        "error: discovery failed for PLTR (see the log)\n" + NO_ANNUAL_REPORT_LINE
    )


@pytest.mark.parametrize(
    "error",
    [
        NoCompaniesError("no companies with in_universe = true; run `make sync-companies` first"),
        EdgarBlocked("SEC refused the request", status_code=403),
    ],
    ids=["filings-error", "edgar-error"],
)
def test_a_domain_error_exits_one_with_a_single_line_on_stderr(
    error: MarketLensError,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def failing_discover(settings: Settings) -> DiscoverResult:
        raise error

    monkeypatch.setattr(filings, "discover_filings", failing_discover)

    assert main() == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: {type(error).__name__}: {error}\n"


def test_an_unexpected_error_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken_discover(settings: Settings) -> DiscoverResult:
        raise RuntimeError("a bug, not a domain error")

    monkeypatch.setattr(filings, "discover_filings", broken_discover)

    with pytest.raises(RuntimeError):
        main()


def test_python_dash_m_runs_the_module_and_reports_a_missing_user_agent(tmp_path: Path) -> None:
    # A real subprocess proves the `-m` wiring. It runs in an empty directory, so no .env is read,
    # and without SEC_USER_AGENT the client refuses before any connection is made.
    env = {
        "PATH": os.environ["PATH"],
        "DATABASE_URL": DATABASE_URL,
        "REDIS_URL": REDIS_URL,
    }

    done = subprocess.run(
        [sys.executable, "-m", "marketlens.ingestion.filings"],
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
