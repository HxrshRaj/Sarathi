"""Record the public demo run.

    python -m worker.demo --benchmark fix-discount-total --model gemini-3.5-flash \\
        --out packages/evaluation/demo/recorded_run.json

Runs ONE benchmark through the real pipeline (index → plan → retrieve → edit → test in the
Docker sandbox → repair → security → review), grades it with the evaluation harness, and
writes the resulting rows as a DemoBundle. Needs Postgres, a real LLM key (a fake model
makes no edits) and the sandbox images (`docker compose --profile sandbox-images build`).
It refuses to record with the fake provider or without a sandbox unless told to, so a
bundle can't quietly claim more than happened.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import uuid
from pathlib import Path

from app.config import get_settings
from app.db import SyncSessionLocal

from worker.demo.export import build_bundle
from worker.evaluation.benchmarks import load_benchmarks
from worker.evaluation.runner import _run_one
from worker.sandbox.runner import SandboxConfig, docker_available


def _sandbox_image_present() -> bool:
    if not docker_available():
        return False
    import docker

    try:
        docker.from_env().images.get(SandboxConfig.for_language("python").image)
    except Exception:  # noqa: BLE001 - image missing or daemon error
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worker.demo")
    parser.add_argument("--benchmark", default="fix-discount-total")
    parser.add_argument("--set", default="v1")
    parser.add_argument("--model", default=None)
    parser.add_argument("--out", default="packages/evaluation/demo/recorded_run.json")
    parser.add_argument("--allow-fake", action="store_true", help="for testing the recorder only")
    parser.add_argument("--allow-no-sandbox", action="store_true")
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=None,
        help="override the benchmark's max_iterations for this recording (stored in the bundle)",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if settings.llm_provider == "fake" and not args.allow_fake:
        print("Refusing to record with LLM_PROVIDER=fake: it makes no real edits.", file=sys.stderr)
        return 2
    bench = next((b for b in load_benchmarks(args.set) if b.id == args.benchmark), None)
    if bench is None:
        print(f"No benchmark {args.benchmark!r} in set {args.set!r}", file=sys.stderr)
        return 2
    if args.max_iterations:
        bench = dataclasses.replace(bench, max_iterations=args.max_iterations)
    sandbox = "disabled" if settings.sandbox_disabled else "docker"
    if sandbox == "docker" and not _sandbox_image_present():
        sandbox = "unavailable"
    if sandbox != "docker" and not args.allow_no_sandbox:
        print(
            "Refusing to record without the Docker sandbox: tests would not run.", file=sys.stderr
        )
        return 2

    model = args.model or settings.llm_default_model
    row = _run_one("demo-recording", bench, model)
    run_id = uuid.UUID(row["detail"]["run_id"])
    with SyncSessionLocal() as db:
        bundle = build_bundle(
            db, run_id, benchmark_id=bench.id, source_dir=bench.repo_dir, sandbox=sandbox, grade=row
        )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(bundle.model_dump(mode="json"), indent=1, ensure_ascii=False) + "\n", "utf-8"
    )
    print(f"run {run_id}: {row['detail']['run_status']}, passed={row['passed']} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
