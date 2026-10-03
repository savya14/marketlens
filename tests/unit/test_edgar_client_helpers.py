"""The pure helpers behind EdgarClient (docs/specs/edgar-client.md).

The integration tests in tests/integration/test_edgar_client.py cover the client end to end; these
cover the small functions it is built from, including the edge cases the integration tests
cannot reach cheaply (odd Retry-After values, a failed cache write, NUL in a file name).
"""

from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any

import pytest
from redis.asyncio import Redis

from marketlens.ingestion import edgar_client as ec

# --------------------------------------------------------------------------------------
# Retry-After
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("header", "seconds"),
    [("7", 7.0), (" 7 ", 7.0), ("0", 0.0), ("600", 600.0), ("007", 7.0)],
)
def test_retry_after_in_whole_seconds_is_parsed(header: str, seconds: float) -> None:
    assert ec._parse_retry_after(header) == seconds


@pytest.mark.parametrize(
    "header",
    [
        None,
        "",
        "   ",
        "soon",
        "-5",
        "7.5",
        "1e3",
        "Wed, 21 Oct 2026 07:28:00 GMT",
        chr(0x0667),
    ],  # ARABIC-INDIC DIGIT SEVEN: str.isdigit() is true for it
)
def test_retry_after_that_is_not_whole_seconds_is_ignored(header: str | None) -> None:
    assert ec._parse_retry_after(header) is None


def wait_state(attempt: int, retry_after: float | None = None, failed: bool = True) -> Any:
    """Just enough of tenacity's RetryCallState for `_wait`."""
    error = ec._Transient("failed", retry_after=retry_after)
    outcome = SimpleNamespace(exception=lambda: error) if failed else None
    return SimpleNamespace(attempt_number=attempt, outcome=outcome)


def test_backoff_grows_but_never_exceeds_the_cap() -> None:
    waits = [ec._wait(wait_state(attempt)) for attempt in range(1, 40) for _ in range(20)]

    assert all(ec.MIN_BACKOFF_SECONDS <= wait <= ec.MAX_WAIT_SECONDS for wait in waits)


def test_first_backoff_is_at_most_one_second() -> None:
    assert all(ec._wait(wait_state(1)) <= 1.0 for _ in range(50))


def test_retry_after_is_a_floor_for_the_backoff() -> None:
    assert all(ec._wait(wait_state(1, retry_after=7)) >= 7 for _ in range(50))


def test_retry_after_does_not_shorten_a_longer_backoff() -> None:
    # By the 10th attempt the backoff ceiling is 60 s; a Retry-After of 1 s must not cap it.
    assert any(ec._wait(wait_state(10, retry_after=1)) > 1 for _ in range(50))


def test_backoff_without_an_outcome_still_works() -> None:
    assert ec._wait(wait_state(1, failed=False)) > 0


# --------------------------------------------------------------------------------------
# Request builders: one description per endpoint, validated before any I/O
# --------------------------------------------------------------------------------------


def test_ticker_map_request() -> None:
    request = ec._ticker_map_request()

    assert request.url == "https://www.sec.gov/files/company_tickers.json"
    assert request.cache_path == PurePosixPath("_json/ticker_map.json")
    assert request.ttl == 24 * 60 * 60
    assert request.is_json


@pytest.mark.parametrize("cik", [320193, "320193", "0000320193"])
def test_submissions_request_pads_the_cik_to_ten_digits(cik: int | str) -> None:
    request = ec._submissions_request(cik)

    assert request.url == "https://data.sec.gov/submissions/CIK0000320193.json"
    assert request.cache_path == PurePosixPath("_json/submissions/CIK0000320193.json")
    assert request.ttl == 10 * 60
    assert request.read_timeout == ec.READ_TIMEOUT


def test_page_request_uses_the_name_the_sec_gave() -> None:
    request = ec._page_request(19617, "CIK0000019617-submissions-001.json")

    assert request.url == "https://data.sec.gov/submissions/CIK0000019617-submissions-001.json"
    assert request.cache_path == PurePosixPath(
        "_json/submissions/CIK0000019617-submissions-001.json"
    )
    assert request.ttl == 10 * 60


def test_company_facts_request_has_a_longer_timeout_and_one_hour_ttl() -> None:
    request = ec._facts_request(320193)

    assert request.url == "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"
    assert request.cache_path == PurePosixPath("_json/companyfacts/CIK0000320193.json")
    assert request.ttl == 60 * 60
    assert request.read_timeout == ec.LARGE_READ_TIMEOUT > ec.READ_TIMEOUT


def test_document_request_uses_the_unpadded_cik_and_undashed_accession_in_the_url() -> None:
    request = ec._document_request(320193, "0000320193-24-000123", "aapl-20240928.htm")

    assert request.url == (
        "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm"
    )
    # The cache keeps the dashed accession (the database key) and the padded CIK.
    assert request.cache_path == PurePosixPath("0000320193/0000320193-24-000123/aapl-20240928.htm")
    assert request.ttl is None  # filings never change once filed
    assert request.read_timeout == ec.LARGE_READ_TIMEOUT
    assert not request.is_json


@pytest.mark.parametrize(
    "name", ["", "..", "../x", "a/b", "a\\b", "a..b", "a\0b.htm", "/etc/passwd", "x/../../y"]
)
def test_names_that_could_escape_the_cache_are_rejected(name: str) -> None:
    with pytest.raises(ValueError, match="invalid file name"):
        ec._validate_name(name)


@pytest.mark.parametrize(
    "name", ["a.htm", "CIK0000019617-submissions-001.json", ".hidden", "a-b_c.txt"]
)
def test_ordinary_names_are_accepted(name: str) -> None:
    assert ec._validate_name(name) == name


@pytest.mark.parametrize(
    "accession",
    [
        "000032019324000123",
        "0000320193-24-00012",
        "0000320193-2-000123",
        "abc",
        "",
        " ",
        "0000320193-24-000123\n",
    ],
)
def test_malformed_accession_numbers_are_rejected(accession: str) -> None:
    with pytest.raises(ValueError, match="invalid accession"):
        ec._validate_accession(accession)


def test_dashed_accession_number_is_accepted() -> None:
    assert ec._validate_accession("0000320193-24-000123") == "0000320193-24-000123"


@pytest.mark.parametrize("cik", [True, False])
def test_a_bool_is_not_a_cik(cik: bool) -> None:
    # bool is a subclass of int, so without an explicit check True would pass as CIK 1.
    with pytest.raises(ValueError, match="invalid CIK"):
        ec._normalise_cik(cik)


@pytest.mark.parametrize(("cik", "expected"), [(0, 0), (320193, 320193), ("0000320193", 320193)])
def test_valid_ciks_become_ints(cik: int | str, expected: int) -> None:
    assert ec._normalise_cik(cik) == expected


def text(*code_points: int) -> str:
    """A string built from code points, so the source file holds only plain ASCII."""
    return "".join(chr(code_point) for code_point in code_points)


# str.isdigit() is true for digits in other scripts and for superscripts, so it alone is not
# enough: a CIK is ASCII digits only.
NON_ASCII_DIGITS = [
    pytest.param(text(0x0661, 0x0662, 0x0663), id="arabic-indic"),
    pytest.param(text(0xFF11, 0xFF12, 0xFF13), id="full-width"),
    pytest.param(text(0x00B2), id="superscript-two"),
    pytest.param(text(0x0967, 0x0968, 0x0969), id="devanagari"),
    pytest.param("123" + text(0x0664), id="ascii-then-arabic-indic"),
]


@pytest.mark.parametrize("cik", NON_ASCII_DIGITS)
def test_non_ascii_digits_are_not_a_cik(cik: str) -> None:
    assert cik.isdigit()  # the reason a plain isdigit() check is not enough
    with pytest.raises(ValueError, match="invalid CIK"):
        ec._normalise_cik(cik)


@pytest.mark.parametrize("cik", NON_ASCII_DIGITS)
def test_request_builders_reject_non_ascii_digits_before_any_io(cik: str) -> None:
    for build in (
        lambda: ec._submissions_request(cik),
        lambda: ec._facts_request(cik),
        lambda: ec._page_request(cik, "CIK0000019617-submissions-001.json"),
        lambda: ec._document_request(cik, "0000320193-24-000123", "a.htm"),
    ):
        with pytest.raises(ValueError, match="invalid CIK"):
            build()


def test_builders_reject_bad_input_before_doing_anything() -> None:
    with pytest.raises(ValueError):
        ec._submissions_request(-1)
    with pytest.raises(ValueError):
        ec._page_request("abc", "x.json")
    with pytest.raises(ValueError):
        ec._document_request(1, "bad", "x.htm")


# --------------------------------------------------------------------------------------
# Reading and writing the cache
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "ok"),
    [(b'{"cik": 1}', True), (b"[1, 2]", False), (b'"text"', False), (b"null", False)],
)
def test_json_body_must_be_an_object(body: bytes, ok: bool) -> None:
    if ok:
        assert ec._parse_json_object(body, "https://x/") == {"cik": 1}
    else:
        with pytest.raises(ec.EdgarError, match="expected a JSON object"):
            ec._parse_json_object(body, "https://x/")


@pytest.mark.parametrize("body", [b"", b"<html>error</html>", b"\xff\xfe\x00", b'{"half": '])
def test_unparsable_json_is_an_edgar_error_not_a_value_error(body: bytes) -> None:
    with pytest.raises(ec.EdgarError, match="invalid JSON") as raised:
        ec._parse_json_object(body, "https://x/")

    assert isinstance(raised.value.__cause__, ValueError)


def test_write_atomic_creates_parent_directories_and_the_exact_bytes(tmp_path: Path) -> None:
    target = tmp_path / "a" / "b" / "doc.htm"

    ec._write_atomic(target, b"caf\xe9")  # not valid UTF-8, and must stay untouched

    assert target.read_bytes() == b"caf\xe9"
    assert [p.name for p in target.parent.iterdir()] == ["doc.htm"]


def test_write_atomic_replaces_an_existing_entry(tmp_path: Path) -> None:
    target = tmp_path / "doc.htm"
    target.write_bytes(b"old")

    ec._write_atomic(target, b"new")

    assert target.read_bytes() == b"new"


def test_a_failed_write_leaves_no_temporary_file_and_no_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(ec.os, "replace", fail)
    target = tmp_path / "doc.htm"

    with pytest.raises(OSError, match="disk full"):
        ec._write_atomic(target, b"half a document")

    assert list(tmp_path.iterdir()) == []


def test_a_failed_write_keeps_the_previous_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "doc.htm"
    target.write_bytes(b"previous")
    monkeypatch.setattr(ec.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("boom")))

    with pytest.raises(OSError):
        ec._write_atomic(target, b"new")

    assert target.read_bytes() == b"previous"
    assert [p.name for p in tmp_path.iterdir()] == ["doc.htm"]


def test_modified_time_of_a_missing_file_is_none(tmp_path: Path) -> None:
    assert ec._modified_time(tmp_path / "missing") is None


def test_modified_time_of_an_existing_file_is_its_mtime(tmp_path: Path) -> None:
    path = tmp_path / "f"
    path.write_bytes(b"x")

    assert ec._modified_time(path) == path.stat().st_mtime


# --------------------------------------------------------------------------------------
# The token bucket's arguments (no Redis traffic: the script is only registered here)
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("rate", [float("nan"), float("inf"), float("-inf"), 0, -3])
def test_bucket_rejects_rates_that_are_not_positive_numbers(rate: float) -> None:
    with pytest.raises(ValueError, match="rate_per_second"):
        ec.RedisTokenBucket(Redis(), "k", rate_per_second=rate)


@pytest.mark.parametrize(
    ("rate", "interval_us"), [(8, 125_000), (10, 100_000), (1000, 1000), (0.5, 2_000_000)]
)
def test_bucket_spaces_grants_one_interval_apart(rate: float, interval_us: int) -> None:
    bucket = ec.RedisTokenBucket(Redis(), "k", rate_per_second=rate)

    assert bucket._interval_us == interval_us
    # The state must outlive the wait for the next grant, then expire.
    assert bucket._ttl_ms > interval_us / 1000


def test_bucket_interval_is_never_zero_even_at_absurd_rates() -> None:
    assert ec.RedisTokenBucket(Redis(), "k", rate_per_second=10**9)._interval_us == 1
