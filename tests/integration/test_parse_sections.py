"""The whole parse step (spec read-api.md 3.3 to 3.5): which filings, the run, the task, the CLI.

Real Postgres, real files on disk (the compressed parser fixtures, written out per test).
"""

import asyncio
import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from redis import Redis as SyncRedis
from sqlalchemy import text

from marketlens.core.config import Settings, get_settings
from marketlens.db.models import Company, Filing
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion import sections
from marketlens.ingestion.parsers.items import PARSER_VERSION
from marketlens.ingestion.sections import main, parse_sections, select_pending
from marketlens.workers import tasks
from tests.helpers import FilingDocuments

NEWEST = datetime(2024, 12, 1, tzinfo=UTC)
TEN_Q = "cost-10q-2024-12-19"  # 0.04 s to parse; both Items found
TEN_K = "rtx-10k-2019-02-07"  # 0.04 s; Items 1 and 1A found, the rest by reference


def accession(n: int) -> str:
    return f"0000000001-24-{n:06d}"


@pytest.fixture
def settings(migrated_database_url: str, redis_url: str, tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=migrated_database_url,
        redis_url=redis_url,
        raw_data_dir=tmp_path,
    )


@pytest.fixture
def seed(
    migrated_database_url: str, tmp_path: Path, filing_documents: FilingDocuments
) -> Callable[..., None]:
    """Insert filings, each a dict of column overrides, newest first; 10-K and 10-Q get a file."""

    async def insert(rows: tuple[dict[str, Any], ...]) -> None:
        engine = create_engine(migrated_database_url)
        async with create_session_factory(engine)() as session:
            company = Company(cik="0000000001", ticker="TEST", in_universe=True)
            session.add(company)
            await session.flush()
            for n, overrides in enumerate(rows, start=1):
                filed = NEWEST - timedelta(days=n)
                values: dict[str, Any] = {
                    "company_id": company.id,
                    "accession_no": accession(n),
                    "form_type": "10-Q",
                    "filing_date": filed.date(),
                    "filed_at": filed,
                    "primary_doc_url": "https://www.sec.gov/Archives/x.htm",
                    "raw_path": f"{n}.htm",
                    "status": "downloaded",
                }
                session.add(Filing(**{**values, **overrides}))
                source = TEN_K if overrides.get("form_type") == "10-K" else TEN_Q
                (tmp_path / f"{n}.htm").write_bytes(filing_documents.read(source))
            await session.commit()
        await engine.dispose()

    def run(*rows: dict[str, Any]) -> None:
        asyncio.run(insert(rows))

    return run


@pytest.fixture
def query(migrated_database_url: str) -> Callable[[str], list[tuple[Any, ...]]]:
    async def read(sql: str) -> list[tuple[Any, ...]]:
        engine = create_engine(migrated_database_url)
        try:
            async with engine.connect() as connection:
                return [tuple(row) for row in await connection.execute(text(sql))]
        finally:
            await engine.dispose()

    return lambda sql: asyncio.run(read(sql))


STATE = "select accession_no, status, parse_status from filings order by accession_no"
PARSED = {"status": "parsed", "parse_status": "ok", "item_statuses": {}}


# --------------------------------------------------------------------------------------
# Which filings count as pending
# --------------------------------------------------------------------------------------


def pending(settings: Settings, **options: Any) -> tuple[list[str], int]:
    async def read() -> tuple[list[str], int]:
        engine = create_engine(str(settings.database_url))
        try:
            async with create_session_factory(engine)() as session:
                rows, left = await select_pending(
                    session,
                    options.get("forms", ("10-K", "10-Q")),
                    options.get("limit"),
                    everything=options.get("everything", False),
                )
                return [row.accession_no for row in rows], left
        finally:
            await engine.dispose()

    return asyncio.run(read())


def test_new_then_stale_then_failed_filings_are_pending_and_current_ones_are_not(
    settings: Settings, seed: Callable[..., None]
) -> None:
    seed(
        {"status": "failed", "error": "OSError: x"},  # 1: failed after its download
        {**PARSED, "parser_version": PARSER_VERSION},  # 2: current
        {**PARSED, "parser_version": "0"},  # 3: another parser version
        {**PARSED, "parser_version": "0", "status": "indexed"},  # 4: stale and indexed
        {},  # 5: new
        {"form_type": "10-K"},  # 6: new, older
        {"status": "discovered", "raw_path": None},  # 7: not downloaded
        {"status": "failed", "error": "EdgarError: x", "raw_path": None},  # 8: failed to download
        {"form_type": "8-K"},  # 9: not a form the parser reads
    )

    assert pending(settings) == ([accession(n) for n in (5, 6, 3, 4, 1)], 0)
    assert pending(settings, limit=2) == ([accession(5), accession(6)], 3)
    assert pending(settings, forms=("10-K",)) == ([accession(6)], 0)
    assert pending(settings, everything=True) == ([accession(n) for n in (5, 6, 2, 3, 4, 1)], 0)


# --------------------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("workers", [1, 2])
def test_a_run_parses_what_is_pending_and_a_second_run_finds_nothing(
    settings: Settings,
    seed: Callable[..., None],
    query: Callable[[str], list[tuple[Any, ...]]],
    tmp_path: Path,
    workers: int,
) -> None:
    seed({}, {"form_type": "10-K"}, {})
    (tmp_path / "3.htm").unlink()  # the third document is gone from the disk

    first = asyncio.run(parse_sections(settings, workers=workers))
    second = asyncio.run(parse_sections(settings, limit=1, workers=workers))

    assert (first.selected, first.parsed, first.sections, first.remaining) == (3, 2, 4, 0)
    assert first.parse_status == {"ok": 1, "partial": 1} and first.failed == [accession(3)]
    assert query(STATE) == [
        (accession(1), "parsed", "ok"),
        (accession(2), "parsed", "partial"),
        (accession(3), "failed", None),
    ]
    ((error,),) = query("select error from filings where status = 'failed'")
    assert error.startswith("FileNotFoundError: ") and "3.htm" in error
    # Only the failed one is tried again.
    assert (second.selected, second.parsed, second.failed) == (1, 0, [accession(3)])
    assert query("select count(*) from filing_sections") == [(4,)]


def test_a_parser_bug_stops_the_run_and_keeps_what_was_finished(
    settings: Settings,
    seed: Callable[..., None],
    query: Callable[[str], list[tuple[Any, ...]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed({}, {}, {})
    real = sections.parse_file

    def broken(path: Path, form_type: str) -> Any:
        if path.name == "2.htm":
            raise RuntimeError("a bug")
        return real(path, form_type)

    monkeypatch.setattr(sections, "parse_file", broken)

    with pytest.raises(RuntimeError, match="a bug"):
        asyncio.run(parse_sections(settings))

    assert [status for _, status, _ in query(STATE)] == ["parsed", "downloaded", "downloaded"]


@pytest.mark.parametrize(
    "options", [{"limit": 0}, {"workers": 0}, {"forms": ()}, {"forms": ("8-K",)}]
)
def test_bad_arguments_are_refused(settings: Settings, options: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"at least 1|unknown forms"):
        asyncio.run(parse_sections(settings, **options))


# --------------------------------------------------------------------------------------
# The task and the command line
# --------------------------------------------------------------------------------------


@pytest.fixture
def environment(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str, redis_url: str, tmp_path: Path
) -> Iterator[None]:
    for name, value in {
        "DATABASE_URL": migrated_database_url,
        "REDIS_URL": redis_url,
        "RAW_DATA_DIR": str(tmp_path),
        "LOG_LEVEL": "ERROR",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sections, "default_workers", lambda: 1)
    get_settings.cache_clear()
    with SyncRedis.from_url(redis_url) as client:
        client.flushdb()
    yield
    get_settings.cache_clear()


def test_the_task_parses_records_its_run_and_returns_plain_json(
    environment: None, seed: Callable[..., None], query: Callable[[str], list[tuple[Any, ...]]]
) -> None:
    seed({}, {"form_type": "10-K"}, {})

    result = tasks.parse_sections_task.apply(kwargs={"forms": ["10-Q"], "limit": 1}).get()

    assert result == {
        "selected": 1,
        "parsed": 1,
        "sections": 2,
        "parse_status": {"ok": 1},
        "failed": [],
        "remaining": 1,
    }
    assert json.loads(json.dumps(result)) == result
    jobs = query("select job_type, status, stats ->> 'sections' from job_runs")
    assert jobs == [("marketlens.parse_sections", "succeeded", "2")]


def test_the_nightly_task_has_a_limit(environment: None, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    async def fake(settings: Settings, **kwargs: Any) -> sections.ParseSectionsResult:
        calls.append(kwargs)
        return sections.ParseSectionsResult(0, 0, 0, {}, [], 0)

    monkeypatch.setattr(tasks, "parse_sections", fake)

    tasks.parse_sections_task.apply().get()

    assert calls == [{"forms": ("10-K", "10-Q"), "limit": tasks.PARSE_LIMIT}]


def test_the_command_line_parses_prints_and_exits_by_outcome(
    environment: None,
    seed: Callable[..., None],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seed({}, {"form_type": "10-K"})

    assert main(["--forms", "10-K", "--limit", "5"]) == 0
    assert "ParseSectionsResult(selected=1, parsed=1" in capsys.readouterr().out

    assert main([]) == 0
    assert "selected=1" in capsys.readouterr().out  # only the 10-Q was left

    (tmp_path / "1.htm").unlink()
    assert main(["--all"]) == 1
    captured = capsys.readouterr()
    assert "selected=2, parsed=1" in captured.out
    assert f"error: 1 filings failed: {accession(1)}" in captured.err


@pytest.mark.parametrize(
    "argv", [["--limit", "0"], ["--limit", "x"], ["--forms", "8-K"], ["--forms", ""], ["--what"]]
)
def test_bad_options_exit_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        main(argv)

    assert raised.value.code == 2


def test_the_pool_leaves_two_cores_and_never_goes_below_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for cores, workers in ((10, 8), (2, 1), (None, 1)):
        monkeypatch.setattr(sections.os, "cpu_count", lambda cores=cores: cores)
        assert sections.default_workers() == workers
