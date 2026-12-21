"""Export one persisted agent run as a DemoBundle (JSON).

Everything comes from the rows the run wrote. Long text (test output, file contents) is
truncated so the bundle stays small enough to serve from a free instance.
"""

from __future__ import annotations

import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app import __version__
from app.config import get_settings
from app.models.repository import Repository
from app.models.run import AgentRun, AgentStep, FileChange, Review, SecurityFinding, TestRun
from app.models.task import Task
from app.models.telemetry import ModelUsage
from app.schemas.demo import DemoBundle, DemoGrade, DemoTask, RecordedWith
from app.schemas.run import (
    AgentStepOut,
    ModelUsageOut,
    ReviewOut,
    RunReplayOut,
    SecurityFindingOut,
    TestRunOut,
)
from app.schemas.task import FileChangeOut
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

MAX_TEXT = 12_000
_SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "node_modules"}


def _clip(value: Any) -> Any:
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + f"\n… [{len(value) - MAX_TEXT} more characters not shown]"
    if isinstance(value, dict):
        return {k: _clip(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clip(v) for v in value]
    return value


def repo_files(root: Path, limit: int = 40) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or any(part in _SKIP_DIRS for part in path.parts):
            continue
        try:
            files[path.relative_to(root).as_posix()] = _clip(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, OSError):
            continue
        if len(files) >= limit:
            break
    return files


def _git_commit() -> str | None:
    try:
        out = subprocess.run(  # noqa: S603
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def build_bundle(
    db: Session,
    run_id: uuid.UUID,
    *,
    benchmark_id: str,
    source_dir: Path,
    sandbox: str,
    grade: dict | None = None,
    recorded_at: datetime | None = None,
) -> DemoBundle:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise LookupError(f"run {run_id} not found")
    task = db.get(Task, run.task_id)
    repo = db.get(Repository, task.repository_id) if task else None
    if task is None or repo is None:
        raise LookupError(f"run {run_id} has no task or repository")

    steps = db.scalars(
        select(AgentStep)
        .where(AgentStep.agent_run_id == run.id)
        .options(selectinload(AgentStep.tool_calls))
        .order_by(AgentStep.seq)
    ).all()
    tests = db.scalars(select(TestRun).where(TestRun.agent_run_id == run.id)).all()
    findings = db.scalars(
        select(SecurityFinding).where(SecurityFinding.agent_run_id == run.id)
    ).all()
    review = db.scalar(select(Review).where(Review.agent_run_id == run.id))
    usage = db.scalars(select(ModelUsage).where(ModelUsage.agent_run_id == run.id)).all()
    changes = db.scalars(
        select(FileChange).where(FileChange.agent_run_id == run.id).order_by(FileChange.path)
    ).all()

    replay = RunReplayOut(
        id=run.id,
        task_id=run.task_id,
        status=run.status,
        model=run.model,
        autonomy=str(run.autonomy),
        correlation_id=run.correlation_id,
        confidence=run.confidence,
        summary=run.summary,
        error_category=run.error_category,
        error_message=run.error_message,
        total_input_tokens=run.total_input_tokens,
        total_output_tokens=run.total_output_tokens,
        total_cost_usd=float(run.total_cost_usd),
        started_at=run.started_at,
        finished_at=run.finished_at,
        steps=[AgentStepOut.model_validate(s) for s in steps],
        test_runs=[TestRunOut.model_validate(t) for t in tests],
        security_findings=[SecurityFindingOut.model_validate(f) for f in findings],
        review=ReviewOut.model_validate(review) if review else None,
        model_usage=[ModelUsageOut.model_validate(u) for u in usage],
    )
    replay = RunReplayOut.model_validate(_clip(replay.model_dump(mode="json")))
    files = [
        FileChangeOut.model_validate(_clip(FileChangeOut.model_validate(c).model_dump()))
        for c in changes
    ]

    settings = get_settings()
    providers = {u.provider for u in usage}
    return DemoBundle(
        recorded_at=recorded_at or datetime.now(UTC),
        recorded_with=RecordedWith(
            llm_provider=",".join(sorted(providers)) or settings.llm_provider,
            model=run.model,
            embedding_provider=settings.embedding_provider,
            sandbox=sandbox,
            sarathi_version=__version__,
            git_commit=_git_commit(),
            max_iterations=task.max_iterations,
        ),
        benchmark_id=benchmark_id,
        task=DemoTask(
            title=task.title.removeprefix("[eval] "),
            description=task.description,
            branch=task.branch,
            autonomy=str(task.autonomy),
            repository=repo.full_name,
        ),
        repo_files=repo_files(source_dir),
        run=replay,
        files=files,
        total_added=sum(c.lines_added for c in changes),
        total_removed=sum(c.lines_removed for c in changes),
        grade=DemoGrade(
            passed=grade["passed"],
            build_ok=grade["build_ok"],
            lint_ok=grade["lint_ok"],
            tests_ok=grade["tests_ok"],
            security_ok=grade["security_ok"],
            regression=grade["regression"],
            repair_iterations=grade["repair_iterations"],
            judge_score=grade.get("judge_score"),
            detail=_clip(grade.get("detail", {})),
        )
        if grade
        else None,
    )
