"""Thin producer side of the job queue.

The API never imports the worker package; it dispatches tasks by name so the two
deployables stay decoupled. If Celery isn't installed (pure-API image) or the
broker is down, callers get a clear infra error.

With QUEUE_BACKEND=inline (the single-process free deploy) the worker package is
imported lazily and each job runs in one background thread, one job at a time. A
restart loses jobs in flight; the run row stays "running" until the stale-run sweep
marks it failed.
"""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.config import get_settings
from app.errors import AppError, ErrorCategory
from app.logging import get_logger

log = get_logger("queue")

TASK_RUN = "worker.run_agent_task"
TASK_INDEX = "worker.index_repository_version"
TASK_EVALUATION = "worker.run_evaluation"

_app: Any = None
_executor: ThreadPoolExecutor | None = None
_executor_lock = threading.Lock()


def _inline_executor() -> ThreadPoolExecutor:
    global _executor
    with _executor_lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sarathi-job")
        return _executor


def _run_inline(name: str, kwargs: dict[str, Any], job_id: str) -> None:
    try:
        import worker.tasks  # noqa: F401  (registers the task functions)
        from worker.celery_app import celery

        celery.tasks[name].apply(kwargs=kwargs, task_id=job_id, throw=True)
        log.info("inline_job_done", task=name, job_id=job_id)
    except Exception as exc:  # noqa: BLE001 - the run's own rows record the failure
        log.error("inline_job_failed", task=name, job_id=job_id, error=str(exc))


def pending_inline_jobs() -> int:
    ex = _executor
    return ex._work_queue.qsize() if ex is not None else 0  # noqa: SLF001


def _celery() -> Any:
    global _app
    if _app is None:
        try:
            from celery import Celery
        except ImportError as exc:  # pragma: no cover
            raise AppError(ErrorCategory.INFRA, "Job queue unavailable in this deployment") from exc
        url = get_settings().redis_url
        _app = Celery("sarathi-producer", broker=url, backend=url)
    return _app


def dispatch(name: str, **kwargs: Any) -> str:
    if get_settings().queue_backend == "inline":
        if pending_inline_jobs() >= 5:
            raise AppError(
                ErrorCategory.INFRA,
                "The job queue is full. Try again in a few minutes",
                retryable=True,
            )
        job_id = str(uuid.uuid4())
        _inline_executor().submit(_run_inline, name, kwargs, job_id)
        log.info("dispatched_inline", task=name, job_id=job_id)
        return job_id
    try:
        result = _celery().send_task(name, kwargs=kwargs)
    except Exception as exc:  # noqa: BLE001
        log.error("dispatch_failed", task=name, error=str(exc))
        raise AppError(
            ErrorCategory.INFRA, "Could not enqueue background job", retryable=True
        ) from exc
    log.info("dispatched", task=name, job_id=result.id)
    return result.id


async def fail_interrupted_runs() -> int:
    """Inline mode only: jobs live in this process, so after a restart any run still
    marked running was killed mid-way. Mark those runs (and their tasks) failed so the UI
    doesn't wait forever. Returns how many runs were swept."""
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.db import AsyncSessionLocal
    from app.models.enums import RunStatus, TaskStatus
    from app.models.run import AgentRun
    from app.models.task import Task

    async with AsyncSessionLocal() as db:
        runs = (
            await db.scalars(select(AgentRun).where(AgentRun.status == RunStatus.RUNNING))
        ).all()
        for run in runs:
            run.status = RunStatus.FAILED
            run.error_category = ErrorCategory.INFRA.value
            run.error_message = "The server restarted while this run was in progress. Run it again."
            run.finished_at = datetime.now(UTC)
            task = await db.get(Task, run.task_id)
            if task is not None and task.status in (TaskStatus.QUEUED, TaskStatus.RUNNING):
                task.status = TaskStatus.FAILED
        await db.commit()
    if runs:
        log.warning("interrupted_runs_failed", count=len(runs))
    return len(runs)
