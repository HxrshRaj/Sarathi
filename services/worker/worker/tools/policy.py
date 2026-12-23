"""What the agent may not touch, even inside its own workspace.

The path jail (base.resolve_in_workspace) keeps tools inside the workspace. This module covers what is dangerous
*inside* it: git internals (editing .git/config makes the worker's own `git diff` run a command on the host), CI
definitions (they run with repository secrets after a merge), and files that hold credentials.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from worker.codeintel.secrets import redact

_SECRET_NAMES = re.compile(
    r"^(\.env(\..+)?|.+\.env|\.npmrc|\.pypirc|\.netrc|\.git-credentials|credentials(\.json)?"
    r"|id_(rsa|dsa|ecdsa|ed25519)|.+\.(pem|key|p12|pfx|jks|keystore))$",
    re.I,
)
_SECRET_EXEMPT = re.compile(r"\.(example|sample|template|dist)$", re.I)
_PROTECTED_WRITE = (
    ".github/workflows/",
    ".github/actions/",
    ".gitlab-ci",
    ".circleci/",
    "jenkinsfile",
    "azure-pipelines",
    ".husky/",
    ".pre-commit-config",
)
_TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_[^/]+$|_test\.[^/]+$|\.(test|spec)\.[^/]+$", re.I
)


def _norm(rel: str) -> str:
    parts = [p for p in PurePosixPath(rel.replace("\\", "/")).parts if p != "."]
    # Windows ignores trailing dots and spaces, and ":" opens an alternate stream
    return "/".join(p.split(":")[0].rstrip(". ") or p for p in parts).lower()


def is_git_internal(rel: str) -> bool:
    return any(p in (".git", "git~1") for p in _norm(rel).split("/"))


def read_denied(rel: str) -> str | None:
    if is_git_internal(rel):
        return "git internals are not readable"
    name = _norm(rel).rsplit("/", 1)[-1]
    if _SECRET_NAMES.match(name) and not _SECRET_EXEMPT.search(name):
        return "this file normally holds credentials and is not readable by the agent"
    return None


def write_denied(rel: str) -> str | None:
    path = _norm(rel)
    if is_git_internal(rel):
        return "git internals are not writable"
    if path.startswith(_PROTECTED_WRITE) or path.rsplit("/", 1)[-1] == "codeowners":
        return "CI and ownership files can only be changed by a person"
    return read_denied(rel)


def delete_denied(rel: str) -> str | None:
    if _TEST_PATH.search(_norm(rel)):
        return "tests can only be deleted by a person"
    return write_denied(rel)


def redact_data(obj: Any) -> Any:
    """Redact secret-shaped values in every string of a tool result before the model sees it."""
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        return {k: redact_data(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [redact_data(v) for v in obj]
    return obj


# ── test command allowlist ───────────────────────────────────────────────────
_RUNNERS: tuple[tuple[str, ...], ...] = (
    ("python", "-m", "pytest"),
    ("pytest",),
    ("npx", "jest"),
    ("npx", "vitest", "run"),
    ("npm", "test"),
    ("go", "test"),
)
_FLAGS = frozenset(
    {
        "-q",
        "-v",
        "-vv",
        "-x",
        "-s",
        "--silent",
        "--lf",
        "--ff",
        "--tb=short",
        "--tb=long",
        "--verbose",
    }
)
_VALUE_FLAGS = frozenset({"-k", "-m", "-run", "-t"})
_VALUE = re.compile(r"^[\w .\[\]:/^$|-]{1,200}$")
_TARGET = re.compile(r"^(?!-)[\w./\[\]:@-]{1,300}$")


def check_test_command(argv: list[str]) -> str | None:
    """None if `argv` is a known test runner with plain targets, else the reason it is refused."""
    prefix = next((r for r in _RUNNERS if tuple(argv[: len(r)]) == r), None)
    if prefix is None:
        return "only the project's test runners can be started"
    rest = iter(argv[len(prefix) :])
    for arg in rest:
        if arg in _FLAGS:
            continue
        if arg == "-p":
            if next(rest, "") != "no:cacheprovider":
                return "loading plugins is not allowed"
        elif arg in _VALUE_FLAGS:
            if not _VALUE.match(next(rest, "")):
                return f"invalid value for {arg}"
        elif not _TARGET.match(arg) or arg.startswith("/") or ".." in arg.split("/"):
            return f"argument not allowed: {arg[:60]!r}"
    return None
