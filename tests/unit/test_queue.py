"""Publishing a task by name (src/marketlens/core/queue.py), without a broker."""

from typing import Any, ClassVar

import pytest

from marketlens.core import queue
from marketlens.core.config import Settings


class FakeCelery:
    instances: ClassVar[list["FakeCelery"]] = []

    def __init__(self, name: str, *, broker: str, set_as_current: bool) -> None:
        self.name, self.broker, self.set_as_current = name, broker, set_as_current
        self.sent: list[dict[str, Any]] = []
        self.closed = False
        FakeCelery.instances.append(self)

    def send_task(self, name: str, **kwargs: Any) -> None:
        self.sent.append({"name": name, **kwargs})

    def close(self) -> None:
        self.closed = True


def test_a_task_is_sent_by_name_to_the_io_queue_with_the_chosen_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(queue, "Celery", FakeCelery)
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="redis://localhost:6379/0",
    )

    queue.publish_task(settings, queue.TASK_INGEST_COMPANY_FACTS, [42], "task-id-1")

    (client,) = FakeCelery.instances
    assert client.broker == "redis://localhost:6379/0" and not client.set_as_current
    assert client.sent == [
        {
            "name": "marketlens.ingest_company_facts",
            "args": [42],
            "task_id": "task-id-1",
            "queue": "io",
        }
    ]
    assert client.closed
