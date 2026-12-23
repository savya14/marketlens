"""The Celery app: its configuration, the beat schedule and the worker's startup check.

Importing this module needs no environment (as with the API): the broker and the result backend
are taken from Settings when the app first configures, which happens in a worker or beat process
that has one. `make_celery_app(settings)` builds the same app with explicit settings, for tests.

All times are UTC. The schedule is the TRD's section 4: the weekly company sync, and the daily
sweep, which discovers new filings, downloads their documents and parses them.
"""

from typing import Any

from celery import Celery, bootsteps
from celery.schedules import crontab

from marketlens.core.config import Settings, get_settings
from marketlens.core.errors import MarketLensError
from marketlens.core.logging import configure_logging
from marketlens.core.queue import (
    CPU_QUEUE,
    IO_QUEUE,
    TASK_PARSE_SECTIONS,
    TASK_REFRESH_COMPANY_FACTS,
)
from marketlens.workers.app_update import CHECK_EVERY_SECONDS, clear_interrupted

# TRD section 4: `io` is for network-bound work and `cpu` for parsing. Nothing consumes `default`
# yet, so every task is routed explicitly; a task without a route would wait unseen in a queue
# nobody reads.

TASK_SYNC_COMPANY_MASTER = "marketlens.sync_company_master"
TASK_DAILY_FILINGS = "marketlens.daily_filings"
TASK_UPDATE_IF_DUE = "marketlens.update_if_due"
TASK_ALERT_JOBS = "marketlens.alert_jobs"
TASK_ALERT_STALE_FILERS = "marketlens.alert_stale_filers"

RESULT_TTL_SECONDS = 24 * 3600  # how long `celery result` can still show a finished task

# A scheduled message that no worker picks up within `expires` is dropped, so a worker outage does
# not leave a backlog of stale runs to fire all at once when it returns.
BEAT_SCHEDULE: dict[str, dict[str, Any]] = {
    "sync-company-master": {
        "task": TASK_SYNC_COMPANY_MASTER,
        "schedule": crontab(minute=0, hour=2, day_of_week="sunday"),
        "options": {"expires": 24 * 3600},
    },
    # Discover, download, parse: one task that publishes the chain (tasks.daily_filings_task).
    "daily-filings": {
        "task": TASK_DAILY_FILINGS,
        "schedule": crontab(minute=0, hour=3),
        "options": {"expires": 12 * 3600},
    },
    # Facts: after the 03:00 chain has downloaded the day's filings (TRD section 4, spec 4.4). The
    # daily run takes the companies with a filing in the last 7 days; the Sunday run takes all of
    # them, because amendments (10-K/A) are not discovered.
    "refresh-company-facts": {
        "task": TASK_REFRESH_COMPANY_FACTS,
        "schedule": crontab(minute=0, hour=4),
        "options": {"expires": 12 * 3600},
    },
    "refresh-company-facts-weekly": {
        "task": TASK_REFRESH_COMPANY_FACTS,
        "schedule": crontab(minute=30, hour=4, day_of_week="sunday"),
        "kwargs": {"full": True},
        "options": {"expires": 24 * 3600},
    },
    # Alerts to the operator (spec launch.md 6). A run that no worker takes within the hour is
    # dropped: the next one finds the same jobs.
    "alert-jobs": {
        "task": TASK_ALERT_JOBS,
        "schedule": crontab(minute=20),
        "options": {"expires": 3600},
    },
    # After the 03:00 chain, so that a filing found this morning counts.
    "alert-stale-filers": {
        "task": TASK_ALERT_STALE_FILERS,
        "schedule": crontab(minute=30, hour=6),
        "options": {"expires": 12 * 3600},
    },
}


class WorkerConfigError(MarketLensError):
    """The worker cannot run with this configuration."""


def check_worker_settings(settings: Settings) -> None:
    """Refuse to run without a contact address for the SEC.

    The SEC may block a client that does not identify itself, and EdgarClient refuses to build
    without one, so every task would fail. Better that the worker does not start at all.
    """
    if settings.sec_user_agent is None:
        raise WorkerConfigError(
            "SEC_USER_AGENT must be set (for example 'MarketLens you@yourdomain.com' in .env): "
            "the SEC requires a contact address, and the worker refuses to start without one"
        )


def _static_config() -> dict[str, Any]:
    return {
        "task_default_queue": "default",
        # An exact name wins over a pattern, so only the parsing leaves the `io` queue.
        "task_routes": {
            TASK_PARSE_SECTIONS: {"queue": CPU_QUEUE},
            "marketlens.*": {"queue": IO_QUEUE},
        },
        "task_serializer": "json",
        "result_serializer": "json",
        "accept_content": ["json"],
        "timezone": "UTC",
        "enable_utc": True,
        # TRD section 4: a crashed worker's task is redelivered; every task is safe to run twice.
        "task_acks_late": True,
        # Tasks run for minutes to hours, so a worker takes one at a time.
        "worker_prefetch_multiplier": 1,
        "broker_connection_retry_on_startup": True,
        # Our logs are JSON lines on stdout with their own `level`. By default Celery captures the
        # worker's stdout and re-logs every line at WARNING (shown as WARNING/ForkPoolWorker-1),
        # which hides the real level. Celery's own logging is not affected.
        "worker_redirect_stdouts": False,
        "result_expires": RESULT_TTL_SECONDS,
        "beat_schedule": BEAT_SCHEDULE,
    }


def _redis_config(settings: Settings) -> dict[str, Any]:
    url = str(settings.redis_url)
    return {"broker_url": url, "result_backend": url}


class CheckSettingsStep(bootsteps.Step):  # type: ignore[misc]
    """A worker bootstep that refuses to build the worker with unusable settings.

    It is a bootstep and not a `worker_init` signal handler because Celery logs and swallows an
    exception raised by a signal handler, so the worker would start anyway. An exception here stops
    the worker before it connects to the broker, and it only applies to workers: beat, `inspect`
    and `call` build no worker, so the health check and `make run-task` do not run it.

    Only a worker that consumes the `io` queue calls the SEC, so only that one needs the contact
    address; `worker-cpu` starts without it. Celery has selected the queues (`-Q`) by now.
    """

    def __init__(self, parent: Any, **kwargs: Any) -> None:
        super().__init__(parent, **kwargs)
        settings = get_settings()
        configure_logging(settings.log_level)
        if IO_QUEUE in parent.app.amqp.queues.consume_from:
            check_worker_settings(settings)


class ClearInterruptedStep(bootsteps.Step):  # type: ignore[misc]
    """A worker bootstep that clears what the last run of this worker left behind.

    It runs while the worker is built, so before the first message is taken. `requires` puts it
    after the check: a worker that refuses to start changes nothing.
    """

    requires = (CheckSettingsStep,)

    def create(self, parent: Any) -> None:
        clear_interrupted(get_settings(), parent.app.amqp.queues.consume_from)


class UpdateOnOpenStep(bootsteps.StartStopStep):  # type: ignore[misc]
    """Sends `update_if_due` when the worker is ready, and every hour after that.

    A step of the consumer, so it starts after the connection to the broker, and starts again after
    a lost one; `stop` keeps that from adding a second timer. The worker does it itself, because
    the scheduler is one more process for one message an hour, and does nothing at its start.
    """

    requires = ("celery.worker.consumer.tasks:Tasks",)

    def __init__(self, parent: Any, **kwargs: Any) -> None:
        super().__init__(parent, **kwargs)
        self.timer: Any = None

    def include_if(self, parent: Any) -> bool:
        return get_settings().update_on_open and IO_QUEUE in parent.app.amqp.queues.consume_from

    def start(self, parent: Any) -> None:
        self._send(parent.app)
        self.timer = parent.timer.call_repeatedly(CHECK_EVERY_SECONDS, self._send, (parent.app,))

    def stop(self, parent: Any) -> None:
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    @staticmethod
    def _send(app: Celery) -> None:
        # `expires`: one check waiting behind long tasks is enough.
        app.send_task(TASK_UPDATE_IF_DUE, expires=CHECK_EVERY_SECONDS)


def make_celery_app(settings: Settings | None = None, *, set_as_current: bool = True) -> Celery:
    """The app, configured from `settings`, or from Settings when it first configures if None.

    `set_as_current=False` builds an app without making it the one `shared_task` and `current_app`
    resolve to, which tests that build extra apps need.
    """
    app = Celery("marketlens", include=["marketlens.workers.tasks"], set_as_current=set_as_current)
    config = _static_config()
    if settings is not None:
        config.update(_redis_config(settings))
    else:

        def use_settings_from_environment(sender: Celery, **_: object) -> None:
            sender.conf.update(_redis_config(get_settings()))

        # `weak=False` keeps the function alive; nothing else holds a reference to it.
        app.on_after_configure.connect(use_settings_from_environment, weak=False)
    app.config_from_object(config)  # lazy: nothing is read until the app first configures
    app.steps["worker"].update((CheckSettingsStep, ClearInterruptedStep))
    app.steps["consumer"].add(UpdateOnOpenStep)
    return app


app = make_celery_app()
