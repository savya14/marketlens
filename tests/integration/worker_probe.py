"""A task that exists only for test_worker_logging: it writes one structlog line at each level.

Not a test module (the name does not match `test_*`). The test starts a real `celery worker` with
`-I tests.integration.worker_probe`, so the task is registered in that worker and nowhere else. Its
name starts with `marketlens.`, so it is routed to the `io` queue like the real tasks.
"""

import structlog
from celery import shared_task

log = structlog.get_logger()


@shared_task(name="marketlens.test_probe")
def probe() -> str:
    log.info("probe_info", marker=1)
    log.warning("probe_warning", marker=2)
    log.error("probe_error", marker=3)
    return "done"
