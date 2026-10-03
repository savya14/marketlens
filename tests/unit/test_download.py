"""The pure parts of the download step and its command line. No database, Redis or network."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import structlog

from marketlens.core.config import Settings, get_settings
from marketlens.core.errors import MarketLensError
from marketlens.ingestion import download
from marketlens.ingestion.download import (
    DEFAULT_FORMS,
    DownloadResult,
    filename_of,
    main,
    parse_forms,
    validate_forms,
)
from marketlens.ingestion.edgar_client import EdgarBlocked

DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"
REDIS_URL = "redis://:secret@localhost:6379/0"
USER_AGENT = "MarketLens tests@marketlens.test"


# --------------------------------------------------------------------------------------
# Forms and file names
# --------------------------------------------------------------------------------------


def test_the_defaults_are_10k_and_10q_and_never_8k() -> None:
    assert DEFAULT_FORMS == ("10-K", "10-Q")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10-K", ("10-K",)),
        ("10-K,10-Q", ("10-K", "10-Q")),
        (" 10-Q , 8-K ", ("10-Q", "8-K")),
        ("10-K,10-K,10-Q,10-K", ("10-K", "10-Q")),
        ("8-K,10-K", ("8-K", "10-K")),
    ],
)
def test_forms_are_read_trimmed_and_without_repeats(text: str, expected: tuple[str, ...]) -> None:
    assert parse_forms(text) == expected


@pytest.mark.parametrize("text", ["", " ", ",", "10-K,,10-Q", "10-K,", "10-K/A", "10-k", "424B2"])
def test_other_forms_and_empty_items_are_rejected(text: str) -> None:
    with pytest.raises(ValueError, match="form"):
        parse_forms(text)


def test_the_error_names_the_unknown_form_and_the_choices() -> None:
    with pytest.raises(ValueError, match=r"'10-K/A'.*10-K, 10-Q, 8-K"):
        validate_forms(["10-K", "10-K/A"])


def test_an_empty_list_of_forms_is_rejected() -> None:
    with pytest.raises(ValueError, match="no forms"):
        validate_forms([])


def test_the_file_name_is_the_last_segment_of_the_url() -> None:
    url = "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm"

    assert filename_of(url) == "aapl-20240928.htm"


def test_a_url_ending_in_a_slash_has_an_empty_file_name() -> None:
    # EdgarClient refuses an empty name, so the filing is recorded as failed, not fetched.
    assert filename_of("https://www.sec.gov/Archives/edgar/data/1/000000000124000001/") == ""


# --------------------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------------------


def result(downloaded: int = 20, failed: list[str] | None = None) -> DownloadResult:
    return DownloadResult(
        selected=downloaded + len(failed or []),
        downloaded=downloaded,
        bytes_downloaded=downloaded * 3_000_000,
        failed=failed or [],
        remaining=1521,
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


def patch_download(
    monkeypatch: pytest.MonkeyPatch, outcome: DownloadResult | Exception
) -> list[dict[str, Any]]:
    """Replace download_filings; return the keyword arguments each call received."""
    calls: list[dict[str, Any]] = []

    async def fake(settings: Settings, **kwargs: Any) -> DownloadResult:
        calls.append({"settings": settings, **kwargs})
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(download, "download_filings", fake)
    return calls


def test_prints_the_result_and_exits_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    patch_download(monkeypatch, result())

    assert main([]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "DownloadResult(selected=20, downloaded=20, bytes_downloaded=60000000, failed=[], "
        "remaining=1521)\n"
    )
    assert captured.err == ""


def test_without_options_it_downloads_10k_and_10q_with_no_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = patch_download(monkeypatch, result())

    main([])

    (call,) = calls
    assert (call["forms"], call["limit"]) == (("10-K", "10-Q"), None)
    assert call["settings"].sec_user_agent == USER_AGENT


def test_the_options_are_passed_on(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = patch_download(monkeypatch, result())

    main(["--forms", "10-K, 8-K", "--limit", "5"])

    (call,) = calls
    assert (call["forms"], call["limit"]) == (("10-K", "8-K"), 5)


def test_failures_are_printed_after_the_result_and_exit_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    patch_download(monkeypatch, result(failed=["0000000001-24-000002", "0000000001-24-000003"]))

    assert main([]) == 1

    captured = capsys.readouterr()
    assert captured.out.startswith("DownloadResult(selected=22")
    assert captured.err == (
        "error: 2 downloads failed (see filings.error): "
        "0000000001-24-000002, 0000000001-24-000003\n"
    )


def test_only_the_first_ten_failures_are_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = [f"0000000001-24-{n:06d}" for n in range(1, 14)]
    patch_download(monkeypatch, result(failed=failed))

    assert main([]) == 1

    err = capsys.readouterr().err
    assert err.startswith("error: 13 downloads failed (see filings.error): 0000000001-24-000001,")
    assert "0000000001-24-000010" in err
    assert "0000000001-24-000011" not in err
    assert err.endswith(" and 3 more\n")


def test_a_domain_error_exits_one_with_a_single_line_on_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    error: MarketLensError = EdgarBlocked("SEC refused the request", status_code=403)
    patch_download(monkeypatch, error)

    assert main([]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: EdgarBlocked: {error}\n"


def test_an_unexpected_error_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_download(monkeypatch, RuntimeError("a bug, not a domain error"))

    with pytest.raises(RuntimeError):
        main([])


@pytest.mark.parametrize(
    "argv",
    [
        ["--forms", "10-K/A"],
        ["--forms", ""],
        ["--forms", "10-K,,10-Q"],
        ["--limit", "0"],
        ["--limit", "-3"],
        ["--limit", "many"],
        ["--no-such-option"],
    ],
)
def test_bad_options_exit_two_before_anything_runs(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = patch_download(monkeypatch, result())

    with pytest.raises(SystemExit) as raised:
        main(argv)

    assert raised.value.code == 2
    assert calls == []
    assert "usage:" in capsys.readouterr().err


def test_help_needs_no_environment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.delenv("REDIS_URL")

    with pytest.raises(SystemExit) as raised:
        main(["--help"])

    assert raised.value.code == 0
    assert "--forms" in capsys.readouterr().out


def test_python_dash_m_runs_the_module_and_reports_a_missing_user_agent(tmp_path: Path) -> None:
    # A real subprocess proves the `-m` wiring. It runs in an empty directory, so no .env is read,
    # and without SEC_USER_AGENT the client refuses before any connection is made.
    env = {"PATH": os.environ["PATH"], "DATABASE_URL": DATABASE_URL, "REDIS_URL": REDIS_URL}

    done = subprocess.run(
        [sys.executable, "-m", "marketlens.ingestion.download", "--limit", "1"],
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
