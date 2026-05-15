"""git-cliff integration — update CHANGELOG.md from commits.

The mechanical, repo-history-derived changelog. Pairs with `notes.py` which
produces the editorial LLM-drafted GitHub release body. They serve different
readers: CHANGELOG.md is for anyone browsing the repo; the GH release body is
for the release page.

Requires `git-cliff` to be reachable as a CLI. We try, in order:
  1. ``git-cliff`` on PATH
  2. ``uvx git-cliff@latest`` (network-free after first cache hit)

Config search order for ``cliff.toml``:
  1. ``<repo_root>/cliff.toml``
  2. ``$RELEASE_KIT_TEMPLATES_DIR/cliff.toml`` (if env var is set)
  3. Bundled package data ``release_kit/templates/cliff.toml``

When a fallback is used, we pass ``--config <abs-path>`` so git-cliff
finds it even though it isn't in the repo.
"""

from __future__ import annotations

import importlib.resources
import os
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


def _bundled_config() -> Path:
    """Return the cliff.toml bundled with release-kit as package data."""
    ref = importlib.resources.files("release_kit").joinpath("templates").joinpath("cliff.toml")
    return Path(str(ref))


def resolve_config(repo_root: Path) -> Path:
    """Return the cliff.toml path to use, preferring repo-local over bundled.

    Search order:
      1. ``<repo_root>/cliff.toml``
      2. ``$RELEASE_KIT_TEMPLATES_DIR/cliff.toml`` (explicit override; error if missing)
      3. Bundled package data (always present after install)

    The caller passes the result via ``--config`` to git-cliff so fallbacks work
    without a repo-local file.
    """
    local = repo_root / "cliff.toml"
    if local.exists():
        return local

    override = os.environ.get("RELEASE_KIT_TEMPLATES_DIR")
    if override:
        shared = Path(override).expanduser() / "cliff.toml"
        if shared.exists():
            return shared
        raise CliffError(
            f"no cliff.toml at {shared}. "
            "RELEASE_KIT_TEMPLATES_DIR is set but contains no cliff.toml."
        )

    bundled = _bundled_config()
    if bundled.exists():
        return bundled

    raise CliffError(
        f"no cliff.toml at {local}. "
        "Symlink one in or set RELEASE_KIT_TEMPLATES_DIR."
    )


# Back-compat alias for any older callers.
ensure_config = resolve_config


def update_changelog(repo_root: Path, *, version: str, path: Path | None = None) -> Path:
    """Prepend the unreleased section under ``version`` to ``CHANGELOG.md``.

    ``version`` is the new tag (with the ``v`` prefix, e.g. ``"v0.3.0"``).
    ``path`` defaults to ``repo_root / "CHANGELOG.md"``. The file is created
    with a Keep-a-Changelog header if it does not exist.

    Idempotent only inasmuch as git-cliff is — if the version section already
    exists (because the tag was previously written), the file content may
    change shape. Run from a clean tree.
    """
    config = resolve_config(repo_root)
    changelog_path = path or (repo_root / "CHANGELOG.md")

    cmd = _resolve_cmd() + [
        "--config", str(config),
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
    config = resolve_config(repo_root)
    changelog_path = path or (repo_root / "CHANGELOG.md")

    cmd = _resolve_cmd() + ["--config", str(config), "--output", str(changelog_path)]
    proc = subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise CliffError(
            f"git-cliff backfill failed:\n{proc.stderr.strip() or proc.stdout.strip()}"
        )
    return changelog_path
