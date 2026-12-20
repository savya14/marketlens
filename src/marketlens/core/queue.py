"""Publishing a background task by name, for code that must not import the workers.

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


def publish_task(settings: Settings, name: str, args: list[Any], task_id: str) -> None:
    """Send task `name` to the `io` queue with `args` and the given id; no result is read."""
    client = Celery("marketlens-publisher", broker=str(settings.redis_url), set_as_current=False)
    try:
        client.send_task(name, args=args, task_id=task_id, queue=IO_QUEUE)
    finally:
        client.close()
