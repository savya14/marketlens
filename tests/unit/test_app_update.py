"""When an update is due (spec launch.md 5.3), without a database."""

from datetime import UTC, datetime, timedelta

import pytest

from marketlens.ingestion.updates import DataUpdates
from marketlens.ingestion.xbrl import RECENT_FILING_DAYS
from marketlens.workers.app_update import FULL_REFRESH_EVERY, NextUpdate, decide

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)


def state(
    updated: timedelta | None = None,
    refreshed_fully: timedelta | None = None,
    *,
    step_running: bool = False,
    job_running: bool = False,
    failed: bool = False,
) -> DataUpdates:
    """The state in which these things happened so long ago; None means never."""
    return DataUpdates(
        last_update=None if updated is None else NOW - updated,
        last_full_refresh=None if refreshed_fully is None else NOW - refreshed_fully,
        step_running=step_running,
        job_running=job_running,
        failed=failed,
    )


def test_a_new_install_updates_at_once_with_the_figures_of_every_company() -> None:
    assert decide(state(), NOW) == NextUpdate(start=True, full=True)


@pytest.mark.parametrize(
    ("hours", "start"), [(1, False), (19, False), (20, True), (23.9, True), (24 * 60, True)]
)
def test_an_update_is_due_after_20_hours(hours: float, start: bool) -> None:
    age = timedelta(hours=hours)

    assert decide(state(age, age), NOW).start is start


@pytest.mark.parametrize(("days", "full"), [(1, False), (7, False), (7.01, True), (40, True)])
def test_the_figures_of_every_company_are_refreshed_once_a_week(days: float, full: bool) -> None:
    decision = decide(state(timedelta(days=1), timedelta(days=days)), NOW)

    assert decision == NextUpdate(start=True, full=full)


def test_no_filing_falls_between_two_full_refreshes() -> None:
    # The refresh in between looks back this many days, so it must reach the last full one.
    assert timedelta(days=RECENT_FILING_DAYS) >= FULL_REFRESH_EVERY


def test_nothing_starts_while_an_update_is_running() -> None:
    decision = decide(state(step_running=True, job_running=True), NOW)

    assert (decision.start, decision.reason) == (False, "an update is running")


def test_figures_left_over_from_a_closed_app_do_not_hold_the_update_up() -> None:
    assert decide(state(job_running=True), NOW).start


def test_a_failed_update_is_tried_again_at_the_next_check() -> None:
    assert decide(state(timedelta(days=2), timedelta(days=2), failed=True), NOW).start
