import json
from collections.abc import Iterator
from typing import Any

import pytest
import structlog

from marketlens.core.logging import configure_logging


@pytest.fixture(autouse=True)
def reset_structlog() -> Iterator[None]:
    yield
    structlog.contextvars.clear_contextvars()
    structlog.reset_defaults()


def read_events(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines()]


def test_emits_one_json_object_per_line(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    structlog.get_logger().info("filing_downloaded", ticker="AAPL")

    (event,) = read_events(capsys)
    assert event["event"] == "filing_downloaded"
    assert event["level"] == "info"
    assert event["ticker"] == "AAPL"
    assert event["timestamp"].endswith("Z")


def test_filters_events_below_the_level(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("WARNING")
    log = structlog.get_logger()

    log.info("dropped")
    log.warning("kept")

    assert [e["event"] for e in read_events(capsys)] == ["kept"]


def test_debug_level_lets_debug_events_through(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("DEBUG")

    structlog.get_logger().debug("visible")

    assert [e["event"] for e in read_events(capsys)] == ["visible"]


def test_bound_context_is_merged_into_events(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    structlog.contextvars.bind_contextvars(request_id="req-1", accession_no="0000320193-25-000079")

    structlog.get_logger().info("parsed")

    (event,) = read_events(capsys)
    assert event["request_id"] == "req-1"
    assert event["accession_no"] == "0000320193-25-000079"


def test_exceptions_are_rendered_into_the_event(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")

    try:
        raise ValueError("boom")
    except ValueError:
        structlog.get_logger().exception("task_failed")

    (event,) = read_events(capsys)
    assert event["level"] == "error"
    assert "ValueError: boom" in event["exception"]


def test_unknown_level_is_rejected() -> None:
    with pytest.raises(KeyError):
        configure_logging("LOUD")
