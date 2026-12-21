"""Workspace handling must behave the same on Windows and Linux: clones keep the
repo's own line endings (the agent edits by exact text match), and paths compare
correctly even when the workspace root is not given in resolved form."""

import subprocess

from worker import git_ops


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_clone_keeps_lf_when_autocrlf_is_on(tmp_path, monkeypatch):
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("[core]\n\tautocrlf = true\n", encoding="utf-8")
    monkeypatch.setitem(git_ops._NONINTERACTIVE_ENV, "GIT_CONFIG_GLOBAL", str(gitconfig))

    src = tmp_path / "src"
    src.mkdir()
    (src / "a.py").write_bytes(b"x = 1\ny = 2\n")
    _git(src, "init", "-b", "main")
    _git(src, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    _git(src, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "init")

    dest = tmp_path / "dest"
    git_ops.clone_at(str(src), dest, ref="main", blobless=False)
    assert (dest / "a.py").read_bytes() == b"x = 1\ny = 2\n"


def test_list_files_works_for_an_unresolved_workspace_root(tmp_path, monkeypatch):
    """A root given without its drive (e.g. RUN_WORKSPACE_ROOT=/data/... on Windows)
    or as a relative path must still list files."""
    from worker.tools.fs_tools import WorkspaceFS

    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path.parent)
    fs = WorkspaceFS(type(tmp_path)(tmp_path.name))  # relative path
    assert fs.list_dir("") == ["app/", "app/a.py"]
