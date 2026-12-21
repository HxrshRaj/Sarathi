"""The single-process free deploy: no Redis, jobs inline, the public demo, headers."""

from __future__ import annotations

import asyncio
import json
import threading
import uuid
from datetime import UTC, datetime

import pytest

from app.config import get_settings
from app.services import memory_bus
from tests.conftest import requires_db


@pytest.fixture()
def no_redis(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "redis_url", "")
    monkeypatch.setattr(s, "queue_backend", "inline")
    memory_bus.reset()
    yield s
    memory_bus.reset()


# ── memory bus ────────────────────────────────────────────────────────────────
async def test_memory_bus_replays_and_streams_across_threads(no_redis):
    from app.schemas.events import RunEvent
    from app.services import events

    run_id = str(uuid.uuid4())

    def event(n: int) -> str:
        return json.dumps(
            {
                "id": f"{n:013d}-0001",
                "run_id": run_id,
                "task_id": run_id,
                "type": "step.started",
                "at": datetime.now(UTC).isoformat(),
                "agent": "planner",
                "step_seq": n,
                "data": {},
            }
        )

    memory_bus.publish(run_id, event(1))
    assert [e.step_seq for e in await events.history(run_id)] == [1]
    assert [e.step_seq for e in await events.history(run_id, after_id=f"{1:013d}-0001")] == []

    received: list[RunEvent] = []

    async def consume() -> None:
        async for ev in events.subscribe(run_id):
            received.append(ev)
            if len(received) == 2:
                return

    consumer = asyncio.create_task(consume())
    await asyncio.sleep(0.05)
    # The worker publishes from another thread, as the inline job runner does.
    t = threading.Thread(target=lambda: [memory_bus.publish(run_id, event(n)) for n in (2, 3)])
    t.start()
    t.join()
    await asyncio.wait_for(consumer, timeout=2)
    assert [e.step_seq for e in received] == [2, 3]


def test_worker_emitter_and_cancel_flag_use_memory_bus(no_redis):
    from worker.runtime.events import EventEmitter

    run_id = str(uuid.uuid4())
    em = EventEmitter(run_id, run_id)
    em.emit("run.started", {"x": 1})
    assert json.loads(memory_bus.history(run_id)[0])["type"] == "run.started"
    assert em.cancelled() is False
    memory_bus.set_flag(f"run:{run_id}:cancel", 60)
    assert em.cancelled() is True


async def test_rate_limit_works_without_redis(no_redis):
    from app.errors import RateLimited
    from app.ratelimit import LIMITS, enforce

    capacity, _ = LIMITS["evaluation_run"]
    for _ in range(capacity):
        await enforce("evaluation_run", "user-1")
    with pytest.raises(RateLimited):
        await enforce("evaluation_run", "user-1")
    await enforce("evaluation_run", "user-2")  # buckets are per identity


def test_inline_dispatch_runs_the_task_in_a_background_thread(no_redis, monkeypatch):
    import worker.tasks  # noqa: F401
    from worker.celery_app import celery

    from app.services import queue

    seen: dict = {}
    done = threading.Event()

    @celery.task(name="tests.echo", bind=True)
    def echo(self, value: str) -> str:  # noqa: ANN001, ARG001
        seen["value"] = value
        seen["thread"] = threading.current_thread().name
        done.set()
        return value

    job_id = queue.dispatch("tests.echo", value="hello")
    assert done.wait(5)
    assert seen["value"] == "hello"
    assert seen["thread"].startswith("sarathi-job")
    assert uuid.UUID(job_id)


def test_production_requires_redis_only_for_celery(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "env", "production")
    monkeypatch.setattr(s, "redis_url", "")
    monkeypatch.setattr(s, "queue_backend", "celery")
    assert "REDIS_URL is required when QUEUE_BACKEND=celery" in s.require_for_production()
    monkeypatch.setattr(s, "queue_backend", "inline")
    assert "REDIS_URL is required when QUEUE_BACKEND=celery" not in s.require_for_production()


# ── health / headers ──────────────────────────────────────────────────────────
@requires_db
async def test_ready_without_redis_is_ok(client, no_redis):
    body = (await client.get("/api/health/ready")).json()
    assert body["status"] == "ok"
    assert body["checks"]["redis"].startswith("not used")
    assert body["checks"]["queue"] == "inline"


async def test_security_headers(client, monkeypatch):
    r = await client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "strict-transport-security" not in r.headers
    monkeypatch.setattr(get_settings(), "env", "production")
    r = await client.get("/api/health")
    assert r.headers["strict-transport-security"].startswith("max-age=")


# ── interrupted runs ──────────────────────────────────────────────────────────
@requires_db
async def test_restart_marks_interrupted_runs_failed(no_redis):
    from app.db import SyncSessionLocal
    from app.models.enums import AutonomyLevel, RunStatus, TaskStatus
    from app.models.repository import Repository
    from app.models.run import AgentRun
    from app.models.task import Task
    from app.models.user import User
    from app.services.queue import fail_interrupted_runs

    with SyncSessionLocal() as db:
        user = User(github_user_id=4242, login="restart")
        db.add(user)
        db.flush()
        repo = Repository(
            user_id=user.id,
            github_repo_id=4242,
            full_name="o/r",
            default_branch="main",
            private=False,
            clone_url="https://example.invalid/o/r.git",
        )
        db.add(repo)
        db.flush()
        task = Task(
            user_id=user.id,
            repository_id=repo.id,
            branch="main",
            title="t",
            description="d",
            autonomy=AutonomyLevel.SUPERVISED,
            model="m",
            status=TaskStatus.RUNNING,
        )
        db.add(task)
        db.flush()
        run = AgentRun(
            task_id=task.id,
            autonomy=task.autonomy,
            model="m",
            correlation_id="c",
            status=RunStatus.RUNNING,
        )
        db.add(run)
        db.commit()
        run_id, task_id = run.id, task.id

    assert await fail_interrupted_runs() == 1
    with SyncSessionLocal() as db:
        assert db.get(AgentRun, run_id).status == RunStatus.FAILED
        assert "restarted" in db.get(AgentRun, run_id).error_message
        assert db.get(Task, task_id).status == TaskStatus.FAILED
    assert await fail_interrupted_runs() == 0


# ── public demo ───────────────────────────────────────────────────────────────
def _bundle() -> dict:
    run_id = str(uuid.uuid4())
    return {
        "source": "recorded",
        "recorded_at": "2026-12-21T10:00:00Z",
        "recorded_with": {
            "llm_provider": "gemini",
            "model": "gemini-3.5-flash",
            "embedding_provider": "hash",
            "sandbox": "docker",
            "sarathi_version": "0.1.0",
        },
        "benchmark_id": "fix-discount-total",
        "task": {
            "title": "fix-discount-total",
            "description": "Fix the discount bug",
            "branch": "main",
            "autonomy": "supervised",
            "repository": "benchmarks/fix-discount-total",
        },
        "repo_files": {"app/pricing.py": "x = 1\n"},
        "run": {
            "id": run_id,
            "task_id": run_id,
            "status": "succeeded",
            "model": "gemini-3.5-flash",
            "autonomy": "supervised",
            "correlation_id": "c",
            "confidence": "high",
            "summary": "fixed",
            "error_category": None,
            "error_message": None,
            "total_input_tokens": 1,
            "total_output_tokens": 1,
            "total_cost_usd": 0.0,
            "started_at": None,
            "finished_at": None,
        },
        "files": [],
        "total_added": 0,
        "total_removed": 0,
    }


async def test_demo_serves_the_recorded_bundle_without_login(client, tmp_path, monkeypatch):
    path = tmp_path / "run.json"
    path.write_text(json.dumps(_bundle()), "utf-8")
    monkeypatch.setattr(get_settings(), "demo_run_path", str(path))
    r = await client.get("/api/demo")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "recorded"
    assert body["recorded_with"]["sandbox"] == "docker"
    assert "max-age" in r.headers["cache-control"]


async def test_demo_without_a_recording_is_a_clear_404(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_run_path", str(tmp_path / "missing.json"))
    r = await client.get("/api/demo")
    assert r.status_code == 404
    assert r.json()["error"]["category"] == "not_found"


async def test_demo_has_no_write_endpoints(client):
    r = await client.post("/api/demo", json={})
    assert r.status_code == 405


async def test_shipped_demo_bundle_if_present_is_valid():
    """Whatever bundle ships in the repo must parse and must claim a real recording."""
    from app.routers.demo import bundle_path
    from app.schemas.demo import DemoBundle

    path = bundle_path()
    if not path.exists():
        pytest.skip("no recorded demo run committed yet")
    bundle = DemoBundle.model_validate_json(path.read_text("utf-8"))
    assert bundle.source == "recorded"
    assert bundle.recorded_with.llm_provider != "fake"


def test_database_urls_accept_a_pasted_neon_string(monkeypatch):
    """Neon gives postgresql://...?sslmode=require&channel_binding=require; asyncpg
    rejects those options, so they are translated, and the sync URL is derived."""
    from app.config import Settings

    neon = "postgresql://u:p@ep-x-pooler.aws.neon.tech/db?sslmode=require&channel_binding=require"
    monkeypatch.setenv("DATABASE_URL", neon)
    monkeypatch.delenv("DATABASE_URL_SYNC", raising=False)
    s = Settings(_env_file=None)
    assert s.database_url == "postgresql+asyncpg://u:p@ep-x-pooler.aws.neon.tech/db?ssl=require"
    assert s.database_url_sync == (
        "postgresql+psycopg://u:p@ep-x-pooler.aws.neon.tech/db?sslmode=require&channel_binding=require"
    )
    # Already driver-qualified URLs are left as they are.
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://a:b@h:5432/d")
    monkeypatch.setenv("DATABASE_URL_SYNC", "postgresql+psycopg://a:b@h:5432/d")
    s = Settings(_env_file=None)
    assert (s.database_url, s.database_url_sync) == (
        "postgresql+asyncpg://a:b@h:5432/d",
        "postgresql+psycopg://a:b@h:5432/d",
    )
