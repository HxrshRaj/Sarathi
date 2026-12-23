"""Code search tools: literal/regex grep over the workspace, and semantic
retrieval over the indexed repository version.
"""

from __future__ import annotations

import time
from pathlib import Path

import regex
from pydantic import BaseModel, Field

from worker.tools.base import Tool, ToolError, ToolResult, resolve_in_workspace
from worker.tools.policy import read_denied

_MAX_MATCHES = 80
_SEARCH_BUDGET_S = 10.0  # total regex time per call; `re` has no timeout, `regex` does
_SKIP = {".git", "node_modules", ".venv", "__pycache__", "dist", "build", ".next"}


class SearchCodeArgs(BaseModel):
    pattern: str = Field(description="Python regular expression", max_length=300)
    path: str = Field(default="", description="limit search to this subtree")
    max_results: int = Field(default=40, le=_MAX_MATCHES)


class RetrieveArgs(BaseModel):
    query: str
    symbol_hints: list[str] = Field(default_factory=list)
    limit: int = Field(default=12, le=40)


def build_search_tools(workspace: Path, semantic_search) -> list[Tool]:  # noqa: ANN001
    def search_code(a: SearchCodeArgs) -> ToolResult:
        try:
            rx = regex.compile(a.pattern)
        except regex.error as exc:
            raise ToolError(f"Bad regex: {exc}") from exc
        root = workspace.resolve()
        base = resolve_in_workspace(root, a.path) if a.path else root
        deadline = time.monotonic() + _SEARCH_BUDGET_S
        if not base.exists():
            raise ToolError(f"Path not found: {a.path}")
        hits: list[dict] = []
        for p in base.rglob("*"):
            if not p.is_file() or any(s in p.parts for s in _SKIP):
                continue
            rel = p.relative_to(root).as_posix()
            if read_denied(rel) or not p.resolve().is_relative_to(root):  # secrets, symlinks out
                continue
            try:
                text = p.read_text("utf-8", errors="ignore")
            except OSError:
                continue
            for i, line in enumerate(text.splitlines(), start=1):
                try:
                    left = deadline - time.monotonic()
                    hit = left > 0 and rx.search(line, timeout=left)
                    if left <= 0:
                        raise TimeoutError
                except TimeoutError as exc:
                    raise ToolError("Search took too long; use a simpler pattern") from exc
                if hit:
                    hits.append({"path": rel, "line": i, "text": line[:300]})
                    if len(hits) >= a.max_results:
                        return ToolResult(ok=True, data={"matches": hits, "truncated": True})
        return ToolResult(ok=True, data={"matches": hits, "truncated": False})

    def retrieve(a: RetrieveArgs) -> ToolResult:
        chunks = semantic_search(a.query, a.symbol_hints, a.limit)
        return ToolResult(ok=True, data={"chunks": chunks})

    return [
        Tool("search_code", "Regex search over repository files.", SearchCodeArgs, search_code),
        Tool(
            "retrieve",
            "Semantic + keyword retrieval over the indexed repository.",
            RetrieveArgs,
            retrieve,
        ),
    ]
