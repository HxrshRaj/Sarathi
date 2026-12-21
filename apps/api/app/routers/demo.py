"""Public, read-only demo: no login, no writes, no code execution.

Serves the recorded run bundle (see app.schemas.demo). The file ships with the repo; set
DEMO_RUN_PATH to serve another one.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Request, Response

from app.config import get_settings
from app.errors import NotFound
from app.ratelimit import enforce
from app.schemas.demo import DemoBundle

router = APIRouter(prefix="/demo", tags=["demo"])

_cache: tuple[float, DemoBundle] | None = None


def bundle_path() -> Path:
    configured = get_settings().demo_run_path
    if configured:
        return Path(configured)
    # apps/api/app/routers/demo.py -> repo root
    return (
        Path(__file__).resolve().parents[4]
        / "packages"
        / "evaluation"
        / "demo"
        / "recorded_run.json"
    )


def load_bundle() -> DemoBundle | None:
    global _cache
    path = bundle_path()
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    if _cache is None or _cache[0] != mtime:
        _cache = (mtime, DemoBundle.model_validate(json.loads(path.read_text("utf-8"))))
    return _cache[1]


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "?")


@router.get("", response_model=DemoBundle)
async def demo(request: Request, response: Response) -> DemoBundle:
    await enforce("demo", client_ip(request))
    bundle = load_bundle()
    if bundle is None:
        raise NotFound("Recorded demo run")
    response.headers["Cache-Control"] = "public, max-age=300"
    return bundle
