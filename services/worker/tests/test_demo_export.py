"""The demo bundle is exported straight from a run's rows, and the recorder refuses to
record anything that would overstate what happened."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa

_SYNC_URL = os.getenv(
    "DATABASE_URL_SYNC", "postgresql+psycopg://sarathi:sarathi@localhost:5433/sarathi"
)


def _db_ready() -> bool:
    try:
        eng = sa.create_engine(_SYNC_URL, connect_args={"connect_timeout": 3})
        with eng.connect() as c:
            c.execute(sa.text("select 1 from agent_runs limit 0"))
        eng.dispose()
        return True
    except Exception:  # noqa: BLE001
        return False


requires_db = pytest.mark.skipif(not _db_ready(), reason="Postgres unreachable or not migrated")


def test_recorder_refuses_the_fake_model(monkeypatch, capsys):
    from app.config import get_settings

    from worker.demo.__main__ import main

    monkeypatch.setattr(get_settings(), "llm_provider", "fake")
    assert main(["--out", "unused.json"]) == 2
    assert "Refusing" in capsys.readouterr().err


def test_recorder_refuses_without_a_sandbox(monkeypatch, capsys):
    from app.config import get_settings

    from worker.demo.__main__ import main

    monkeypatch.setattr(get_settings(), "llm_provider", "gemini")
    monkeypatch.setattr(get_settings(), "sandbox_disabled", True)
    assert main(["--out", "unused.json"]) == 2
    assert "sandbox" in capsys.readouterr().err


def test_long_text_is_clipped():
    from worker.demo.export import MAX_TEXT, _clip

    out = _clip({"a": ["x" * (MAX_TEXT + 50)]})
    assert out["a"][0].startswith("x" * 10)
    assert "50 more characters not shown" in out["a"][0]


@requires_db
def test_bundle_is_built_from_the_runs_rows(tmp_path: Path):
    from app.db import SyncSessionLocal
    from app.models.enums import (
        AgentName,
        AutonomyLevel,
        ChangeType,
        RunStatus,
        StepStatus,
        TaskStatus,
    )
    from app.models.repository import Repository
    from app.models.run import AgentRun, AgentStep, FileChange, Review, TestRun, ToolCall
    from app.models.task import Task
    from app.models.telemetry import ModelUsage
    from app.models.user import User
    from app.schemas.demo import DemoBundle

    from worker.demo.export import build_bundle

    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "pricing.py").write_text("PRICE = 1\n", "utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: x\n", "utf-8")

    gh_id = 900_000 + uuid.uuid4().int % 99_999
    with SyncSessionLocal() as db:
        user = User(github_user_id=gh_id, login=f"demo-{gh_id}")
        db.add(user)
        db.flush()
        repo = Repository(
            user_id=user.id,
            github_repo_id=gh_id,
            full_name="benchmarks/fix-discount-total",
            default_branch="main",
            private=True,
            clone_url="/tmp/origin",
        )
        db.add(repo)
        db.flush()
        task = Task(
            user_id=user.id,
            repository_id=repo.id,
            branch="main",
            title="[eval] fix-discount-total",
            description="Fix the discount",
            autonomy=AutonomyLevel.SUPERVISED,
            model="gemini-3.5-flash",
            status=TaskStatus.AWAITING_APPROVAL,
        )
        db.add(task)
        db.flush()
        run = AgentRun(
            task_id=task.id,
            autonomy=task.autonomy,
            model="gemini-3.5-flash",
            correlation_id="eval-x",
            status=RunStatus.SUCCEEDED,
            total_input_tokens=1200,
            total_output_tokens=300,
        )
        db.add(run)
        db.flush()
        step = AgentStep(
            agent_run_id=run.id,
            seq=1,
            agent=AgentName.PLANNER,
            status=StepStatus.SUCCEEDED,
            input_json={},
            output_json={"objective": "Take the percentage off"},
        )
        db.add(step)
        db.flush()
        db.add(
            ToolCall(
                agent_step_id=step.id, seq=1, tool="read_file", args_json={"path": "app/pricing.py"}
            )
        )
        db.add(
            FileChange(
                agent_run_id=run.id,
                path="app/pricing.py",
                change_type=ChangeType.MODIFY,
                diff="-a\n+b\n",
                lines_added=1,
                lines_removed=1,
            )
        )
        db.add(
            TestRun(
                agent_run_id=run.id, phase="post_change", command="pytest -q", passed=5, stdout="ok"
            )
        )
        db.add(Review(agent_run_id=run.id, overall_score=88, production_ready=True))
        db.add(
            ModelUsage(
                agent_run_id=run.id, provider="gemini", model="gemini-3.5-flash", input_tokens=1200
            )
        )
        db.commit()
        run_id = run.id

        grade = {
            "passed": True,
            "build_ok": True,
            "lint_ok": True,
            "tests_ok": True,
            "security_ok": True,
            "regression": False,
            "repair_iterations": 0,
            "judge_score": 90,
            "detail": {"run_id": str(run_id)},
        }
        bundle = build_bundle(
            db,
            run_id,
            benchmark_id="fix-discount-total",
            source_dir=tmp_path,
            sandbox="docker",
            grade=grade,
        )

        try:
            assert bundle.source == "recorded"
            assert bundle.recorded_with.llm_provider == "gemini"
            assert bundle.recorded_with.sandbox == "docker"
            assert bundle.task.title == "fix-discount-total"
            assert bundle.repo_files == {"app/pricing.py": "PRICE = 1\n"}  # .git skipped
            assert [s.agent for s in bundle.run.steps] == [AgentName.PLANNER]
            assert bundle.run.steps[0].tool_calls[0].tool == "read_file"
            assert bundle.run.test_runs[0].passed == 5
            assert bundle.run.review.overall_score == 88
            assert (bundle.total_added, bundle.total_removed) == (1, 1)
            assert bundle.grade.judge_score == 90
            # round-trips through JSON as the API will serve it
            DemoBundle.model_validate_json(bundle.model_dump_json())
        finally:
            db.delete(db.get(User, user.id))
            db.commit()
