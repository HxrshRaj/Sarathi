"""The public demo: one real agent run, recorded locally and served read-only.

The live deploy has no sandbox (no Docker on free hosts), so it cannot run generated code.
Instead the demo replays a run that was executed for real on a developer machine, with
tests run in the Docker sandbox, and says so in `source`, `recorded_at` and
`recorded_with`. Nothing in a bundle is synthesised: `worker.demo.record` exports it
straight from the database rows the run wrote.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.run import RunReplayOut
from app.schemas.task import FileChangeOut


class RecordedWith(BaseModel):
    llm_provider: str
    model: str
    embedding_provider: str
    sandbox: str  # "docker" when tests really ran; "disabled" otherwise
    sarathi_version: str
    git_commit: str | None = None
    # The task's max_iterations; the run may use up to max(6, 4 x this) agent turns.
    max_iterations: int | None = None


class DemoTask(BaseModel):
    title: str
    description: str
    branch: str
    autonomy: str
    repository: str


class DemoGrade(BaseModel):
    """The evaluation harness's verdict on the run (deterministic gates)."""

    passed: bool
    build_ok: bool
    lint_ok: bool
    tests_ok: bool
    security_ok: bool
    regression: bool
    repair_iterations: int
    judge_score: int | None
    detail: dict


class DemoBundle(BaseModel):
    source: Literal["recorded"] = "recorded"
    recorded_at: datetime
    recorded_with: RecordedWith
    benchmark_id: str
    task: DemoTask
    repo_files: dict[str, str]  # the demo repository before the run, path -> content
    run: RunReplayOut
    files: list[FileChangeOut]
    total_added: int
    total_removed: int
    grade: DemoGrade | None = None
