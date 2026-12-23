"""Publishing a background task by name, for code that must not import the workers, and the names
that such code shares with them.

The API and the workers are independent layers (import-linter), so the API cannot import the
Celery tasks it wants to start. It publishes them by name to the `io` queue instead, with a task id
it chose, which is how `job_runs.celery_task_id` is known before the task runs.
"""

from typing import Any

from celery import Celery

from marketlens.core.config import Settings

IO_QUEUE = "io"  # TRD section 4: network-bound work
CPU_QUEUE = "cpu"  # TRD section 4: parsing now; chunking and models later
TASK_INGEST_COMPANY_FACTS = "marketlens.ingest_company_facts"
# The tasks an update of the data consists of, in their order (spec launch.md 5.3).
TASK_DISCOVER_FILINGS = "marketlens.discover_filings"
TASK_DOWNLOAD_FILINGS = "marketlens.download_filings"
TASK_PARSE_SECTIONS = "marketlens.parse_sections"
TASK_REFRESH_COMPANY_FACTS = "marketlens.refresh_company_facts"
UPDATE_TASKS = (
    TASK_DISCOVER_FILINGS,
    TASK_DOWNLOAD_FILINGS,
    TASK_PARSE_SECTIONS,
    TASK_REFRESH_COMPANY_FACTS,
)

# A task's lock is the Redis key with this prefix and the lock's name (workers/tasks.py).
LOCK_PREFIX = "marketlens:lock:"


def queue_of(name: str) -> str:
    """The queue whose worker runs the job type, or holds the lock, called `name`."""
    return CPU_QUEUE if name == TASK_PARSE_SECTIONS else IO_QUEUE


def publish_task(settings: Settings, name: str, args: list[Any], task_id: str) -> None:
    """Send task `name` to the `io` queue with `args` and the given id; no result is read."""
    client = Celery("marketlens-publisher", broker=str(settings.redis_url), set_as_current=False)
    try:
        client.send_task(name, args=args, task_id=task_id, queue=IO_QUEUE)
    finally:
        client.close()
