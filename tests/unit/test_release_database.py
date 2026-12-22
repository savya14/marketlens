"""scripts/release_database.py: what it finds in a dump, and what it refuses."""

from pathlib import Path
from typing import Any

import pytest

from marketlens.core.config import Settings
from marketlens.ingestion.parsers.items import PARSER_VERSION
from tests.helpers import load_script

script = load_script("release_database")

ADDRESS = "someone@marketlens.test"
TABLES = {"alembic_version", "companies", "filings", "job_runs"}


def settings_with(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": "postgresql+asyncpg://u:pg%2Fsecret@localhost:5432/d",
        "redis_url": "redis://:redis-secret@localhost:6379/0",
        "sec_user_agent": f"MarketLens {ADDRESS}",
        **overrides,
    }
    return Settings(_env_file=None, **values)


def filing(
    form: str = "10-K",
    day: str = "2026-01-02",
    path: str = "0000000001/x.htm",
    status: str = "parsed",
    version: str = PARSER_VERSION,
) -> str:
    return "\t".join(["1", form, day, path, status, version])


def dump(*filings: str, companies: tuple[str, ...] = ("1\tAAPL",), extra: str = "") -> list[bytes]:
    """The SQL text of a small dump, as pg_restore writes it."""
    text = "\n".join(
        [
            "SET client_encoding = 'UTF8';",
            "COPY _timescaledb_catalog.metadata (key, value) FROM stdin;",
            "a\tb",
            "\\.",
            "COPY public.alembic_version (version_num) FROM stdin;",
            "0007",
            "\\.",
            'COPY public.companies (id, "ticker") FROM stdin;',
            *companies,
            "\\.",
            "COPY public.filings (id, form_type, filing_date, raw_path, status, parser_version) "
            "FROM stdin;",
            *(filings or (filing(),)),
            "\\.",
            extra,
            "",
        ]
    )
    return text.encode().splitlines(keepends=True)


def read(lines: list[bytes], private: dict[str, str] | None = None) -> Any:
    return script.read_contents(lines, private or {})


def test_the_rows_of_our_tables_are_counted_in_the_dump_itself() -> None:
    contents = read(dump(filing(), filing(day="2026-03-04"), filing(day="2025-01-01")))

    assert contents.rows == {"alembic_version": 1, "companies": 1, "filings": 3}
    assert contents.revision == "0007"
    assert contents.newest_filing == "2026-03-04"
    assert script.problems(contents, TABLES, "0007") == []


@pytest.mark.parametrize("block_bytes", [1, 8_000_000])
@pytest.mark.parametrize(
    "lines",
    [
        dump(companies=(f"1\tcalled by {ADDRESS.upper()}",)),
        dump(extra=f"COMMENT ON TABLE public.companies IS '{ADDRESS}';"),
    ],
    ids=["in a row, in capitals", "outside the data"],
)
def test_a_private_string_is_found_anywhere_and_only_its_name_is_told(
    lines: list[bytes], block_bytes: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(script, "BLOCK_BYTES", block_bytes)

    contents = read(lines, {"the address": ADDRESS, "the token": "not-there"})

    assert contents.private == {"the address"}
    assert script.problems(contents, TABLES, "0007") == ["the address is in it"]


def test_a_backslash_in_a_password_is_found_as_the_dump_writes_it() -> None:
    lines = dump(companies=("1\ta\\\\b",))

    assert read(lines, {"the password": "a\\b"}).private == {"the password"}


def test_what_is_looked_for_comes_from_the_settings_and_the_computer() -> None:
    settings = settings_with(
        admin_token="t" * 32, alert_webhook_url="https://hooks.marketlens.test/1"
    )

    assert script.private_strings(settings, {"the home folder": "/home/x", "Git's name": ""}) == {
        "the contact address for the SEC": ADDRESS,
        "the database password": "pg/secret",
        "the Redis password": "redis-secret",
        "the admin token": "t" * 32,
        "the webhook for alerts": "https://hooks.marketlens.test/1",
        "the home folder": "/home/x",
    }


def test_an_address_in_brackets_is_looked_for_without_them() -> None:
    settings = settings_with(sec_user_agent=f"MarketLens (<{ADDRESS}>)")

    assert script.private_strings(settings, {})["the contact address for the SEC"] == ADDRESS


def test_this_computer_names_its_user() -> None:
    assert script.machine_strings()["the home folder"] == str(Path.home())


@pytest.mark.parametrize(
    ("row", "unparsed"),
    [
        (filing(), 0),
        (filing(status="downloaded", version="\\N"), 1),
        (filing(status="failed", version="\\N"), 1),
        (filing(version="0"), 1),
        # Not downloaded yet: a user's own app can do both.
        (filing(path="\\N", status="discovered", version="\\N"), 0),
        # Never parsed, by design.
        (filing(form="8-K", status="downloaded", version="\\N"), 0),
    ],
)
def test_a_downloaded_filing_must_be_parsed_by_this_parser(row: str, unparsed: int) -> None:
    contents = read(dump(row))

    assert contents.unparsed == unparsed
    assert len(script.problems(contents, TABLES, "0007")) == unparsed


def test_every_other_reason_to_refuse_is_told() -> None:
    lines = [
        *dump(companies=()),
        b"COPY public.job_runs (id) FROM stdin;\n",
        b"1\n",
        b"\\.\n",
        b"COPY public.stray (id) FROM stdin;\n",
        b"\\.\n",
    ]

    assert script.problems(read(lines), TABLES, "0008") == [
        "the table stray is not one of ours",
        "the job history is in it: 1 rows",
        "the table companies is empty",
        "the database is at revision 0007, not at 0008: run `make migrate`",
    ]


def test_without_an_address_nothing_is_made_and_an_old_file_is_gone(tmp_path: Path) -> None:
    old = tmp_path / "marketlens-db.dump"
    old.write_bytes(b"from an earlier run")

    with pytest.raises(script.Refused, match="SEC_USER_AGENT"):
        script.make(tmp_path, settings_with(sec_user_agent=None), {}, postgres=("false",))

    assert list(tmp_path.iterdir()) == []


def test_a_failed_dump_leaves_no_file(tmp_path: Path) -> None:
    with pytest.raises(script.Refused, match="pg_dump failed"):
        script.make(tmp_path, settings_with(), {}, postgres=("false",))

    assert list(tmp_path.iterdir()) == []
