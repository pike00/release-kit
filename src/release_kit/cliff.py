"""git-cliff integration — update CHANGELOG.md from commits.

The mechanical, repo-history-derived changelog. Pairs with `notes.py` which
produces the editorial LLM-drafted GitHub release body. They serve different
readers: CHANGELOG.md is for anyone browsing the repo; the GH release body is
for the release page.

Requires `git-cliff` to be reachable as a CLI. We try, in order:
  1. ``git-cliff`` on PATH
  2. ``uvx git-cliff@latest`` (network-free after first cache hit)

A repo-local ``cliff.toml`` is required; if missing, we raise so the caller can
copy in the template at ``/home/will/projects/_templates/cliff.toml``.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class CliffError(Exception):
    """git-cliff invocation failed or prerequisites are missing."""


def _resolve_cmd() -> list[str]:
    if shutil.which("git-cliff"):
        return ["git-cliff"]
    if shutil.which("uvx"):
        return ["uvx", "git-cliff@latest"]
    raise CliffError(
        "git-cliff is not installed and uvx is not on PATH. "
        "Install with `uv tool install git-cliff` or via your system package manager."
    )


def ensure_config(repo_root: Path) -> Path:
    """Return the path to cliff.toml, raising CliffError if absent."""
    cfg = repo_root / "cliff.toml"
    if not cfg.exists():
        raise CliffError(
            f"no cliff.toml at {cfg}. Copy the template from "
            "/home/will/projects/_templates/cliff.toml"
        )
    return cfg


def update_changelog(repo_root: Path, *, version: str, path: Path | None = None) -> Path:
    """Prepend the unreleased section under ``version`` to ``CHANGELOG.md``.

    ``version`` is the new tag (with the ``v`` prefix, e.g. ``"v0.3.0"``).
    ``path`` defaults to ``repo_root / "CHANGELOG.md"``. The file is created
    with a Keep-a-Changelog header if it does not exist.

    Idempotent only inasmuch as git-cliff is — if the version section already
    exists (because the tag was previously written), the file content may
    change shape. Run from a clean tree.
    """
    ensure_config(repo_root)
    changelog_path = path or (repo_root / "CHANGELOG.md")

    cmd = _resolve_cmd() + [
        "--tag", version,
        "--unreleased",
        "--prepend", str(changelog_path),
    ]
    proc = subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise CliffError(
            f"git-cliff failed for {version}:\n{proc.stderr.strip() or proc.stdout.strip()}"
        )
    return changelog_path


def backfill(repo_root: Path, *, path: Path | None = None) -> Path:
    """Regenerate CHANGELOG.md from the entire git history. Destructive."""
    ensure_config(repo_root)
    changelog_path = path or (repo_root / "CHANGELOG.md")

    cmd = _resolve_cmd() + ["--output", str(changelog_path)]
    proc = subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise CliffError(
            f"git-cliff backfill failed:\n{proc.stderr.strip() or proc.stdout.strip()}"
        )
    return changelog_path
