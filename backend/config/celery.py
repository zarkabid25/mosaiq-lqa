import os

from celery import Celery
from celery.signals import setup_logging, task_postrun, task_prerun
from kombu import Exchange, Queue

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
app = Celery("mosaiq")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


# ---------------------------------------------------------------------------
# Apply Django's LOGGING dict to Celery workers.
#
# By default Celery installs its own root logger and ALSO calls dictConfig
# on its own minimal config — which wipes the handlers Django attached to
# named loggers like ``apps.translation_memory.report``. Without this hook,
# logs/tm_suppression.log silently stays empty even when the report logger
# is invoked from inside a Celery task.
#
# Two-layer defense:
#   1. ``worker_hijack_root_logger = False`` (set via Celery config below) —
#      prevents Celery from overwriting Django's root logger setup.
#   2. ``setup_logging`` signal — connecting any handler to this signal is
#      Celery's documented way of saying "I'll configure logging myself";
#      we re-apply Django's LOGGING dict so all named loggers (including
#      our file-only report logger) get their handlers attached.
# ---------------------------------------------------------------------------

app.conf.worker_hijack_root_logger = False


@setup_logging.connect
def configure_logging(*args, **kwargs):
    import logging
    import logging.config
    import django

    # Make sure Django is fully set up before we read settings.LOGGING —
    # the worker may invoke this signal before django.setup() has run.
    if not django.apps.apps.ready:
        django.setup()

    from django.conf import settings as dj_settings
    if dj_settings.configured and getattr(dj_settings, "LOGGING", None):
        logging.config.dictConfig(dj_settings.LOGGING)
        logging.getLogger(__name__).info(
            "Celery: applied Django LOGGING config (named loggers like "
            "'apps.translation_memory.report' will now hit their file handlers)."
        )

# Two queues:
#   ai      — AI processing tasks (long-running, async-heavy)
#   default — everything else (emails, TB matching, header extraction)
app.conf.task_queues = (
    Queue("ai",      Exchange("ai"),      routing_key="ai",      queue_arguments={"x-max-priority": 10}),
    Queue("default", Exchange("default"), routing_key="default", queue_arguments={"x-max-priority": 5}),
)
app.conf.task_default_queue = "default"
app.conf.task_default_exchange = "default"
app.conf.task_default_routing_key = "default"


# ---------------------------------------------------------------------------
# DB connection hygiene for the threads pool
#
# With solo pool: 1 thread → connections die with the process after 10 tasks.
# With threads pool: threads are REUSED. A stale connection from task 1 leaks
# into task 2 in the same thread unless we explicitly close it.
#
# task_prerun  → close_old_connections() before each task starts
# task_postrun → connections.close_all() after each task ends (including AI tasks
#                that ran asyncio.run() internally and may have left open
#                sync_to_async worker-thread connections)
# ---------------------------------------------------------------------------

@task_prerun.connect
def task_prerun_handler(task_id, task, *args, **kwargs):
    from django.db import close_old_connections
    close_old_connections()


@task_postrun.connect
def task_postrun_handler(task_id, task, *args, **kwargs):
    from django.db import close_old_connections, connections
    connections.close_all()
    close_old_connections()


# Worker start command (run both queues in one worker for dev; split for prod):
# celery -A config.celery worker --pool=threads --concurrency=4 -Q ai,default --loglevel=info
