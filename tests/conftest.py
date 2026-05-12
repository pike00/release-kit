"""Shared pytest fixtures."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def tmp_git_repo(tmp_path: Path) -> Path:
    """Initialize a throwaway git repo with one commit on ``main``."""
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "test@example.com"],
                   check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Test"], check=True)
    (tmp_path / "README.md").write_text("seed\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-q", "-m", "seed"], check=True)
    return tmp_path


def make_commit(repo: Path, msg: str, filename: str = "f.txt", content: str | None = None) -> str:
    """Add and commit a file; return the commit SHA.

    ``content`` defaults to the commit message so successive calls always
    produce a non-empty diff.
    """
    if content is None:
        content = msg
    (repo / filename).write_text(content + "\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", filename], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", msg], check=True)
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                   text=True).strip()


def make_tag(repo: Path, tag: str, message: str | None = None) -> None:
    """Create an annotated tag on HEAD."""
    args = ["git", "-C", str(repo), "tag", "-a", tag, "-m", message or tag]
    subprocess.run(args, check=True)
