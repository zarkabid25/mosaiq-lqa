"""
DB retry utility for long-running async Celery tasks.

During AI processing tasks, database connections go stale because:
1. The TCP/SSL connection is idle while LLM API calls are in flight.
2. sync_to_async reuses thread pool worker threads from previous asyncio.run()
   calls. Those threads hold Django connections that the PostgreSQL server
   closes server-side (idle timeout, SSL drop). Django's close_old_connections()
   must run *inside* the worker thread (connections are thread-local),
   not in the asyncio event loop thread.

Usage:
    from apps.lqa.utils.db_utils import db_retry

    # Pass the raw sync callable — db_retry wraps it internally:
    job = await db_retry(
        Job.objects.select_related("ai1_provider").get,
        id=job_id, is_deleted=False
    )

    # Lambdas also work:
    job = await db_retry(
        lambda: Job.objects.select_related("ai1_provider", "ai2_provider")
                           .get(id=job_id, is_deleted=False)
    )
"""
import asyncio
import logging

logger = logging.getLogger(__name__)


def _is_db_connection_error(exc: Exception) -> bool:
    """Return True if the exception is a recoverable DB connection error."""
    s = str(exc).lower()
    return any(token in s for token in [
        "connection already closed",
        "server closed the connection unexpectedly",
        "ssl syscall error",
        "eof detected",
        "interfaceerror",
        "operationalerror",
        "connection refused",
        "broken pipe",
    ])


async def db_retry(sync_func, *args, max_attempts: int = 3, base_delay: float = 1.0, **kwargs):
    """
    Call sync_func(*args, **kwargs) inside a thread via sync_to_async, with
    automatic retry on DB connection errors.

    close_old_connections() runs INSIDE the worker thread on every attempt so
    that stale thread-local connections are closed before the ORM call — this
    is the correct fix for 'connection already closed' errors that occur when
    sync_to_async reuses threads from a previous asyncio.run() call.

    Args:
        sync_func:    A plain synchronous callable (NOT already wrapped with
                      sync_to_async). db_retry wraps it internally.
        *args:        Positional args forwarded to sync_func
        max_attempts: Max retry attempts (default 3)
        base_delay:   Base backoff delay in seconds (default 1.0)
        **kwargs:     Keyword args forwarded to sync_func
    """
    from django.db import close_old_connections, connections
    from asgiref.sync import sync_to_async

    def _with_fresh_connection(*a, **kw):
        # Runs inside the worker thread — closes THIS thread's stale connections
        # before attempting the ORM call.
        close_old_connections()
        return sync_func(*a, **kw)

    coro_func = sync_to_async(_with_fresh_connection)
    last_exc = None

    for attempt in range(max_attempts):
        try:
            return await coro_func(*args, **kwargs)
        except Exception as exc:
            last_exc = exc
            if _is_db_connection_error(exc) and attempt < max_attempts - 1:
                delay = base_delay * (2 ** attempt)
                logger.warning(
                    "DB connection error (attempt %d/%d), retrying in %.1fs: %s",
                    attempt + 1, max_attempts, delay, exc,
                )
                await asyncio.sleep(delay)
            else:
                raise

    raise last_exc  # should never reach here, but satisfies type checkers


async def fresh_db_call(sync_func, *args, **kwargs):
    """
    Single-shot sync_to_async call that closes stale thread-local connections
    before executing. Use this for one-off DB operations that don't need retry.

    Example:
        await fresh_db_call(job.save, update_fields=["ai_processing_status"])
        await fresh_db_call(lambda: MyModel.objects.filter(job=job).count())
    """
    from django.db import close_old_connections
    from asgiref.sync import sync_to_async

    def _run(*a, **kw):
        close_old_connections()
        return sync_func(*a, **kw)

    return await sync_to_async(_run)(*args, **kwargs)
