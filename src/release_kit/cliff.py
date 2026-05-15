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
  2. ``$RELEASE_KIT_TEMPLATES_DIR/cliff.toml``
  3. ``~/projects/_templates/cliff.toml`` (the shared template location)

When the fallback is used, we pass ``--config <abs-path>`` so git-cliff
finds it even though it isn't in the repo.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

_DEFAULT_TEMPLATES_DIR = Path("/home/will/projects/_templates")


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


def _shared_templates_dir() -> Path:
    """Return the directory holding shared templates (cliff.toml, release.just)."""
    override = os.environ.get("RELEASE_KIT_TEMPLATES_DIR")
    return Path(override).expanduser() if override else _DEFAULT_TEMPLATES_DIR


def resolve_config(repo_root: Path) -> Path:
    """Return the cliff.toml path to use, falling back to shared template.

    Raises ``CliffError`` if no cliff.toml is found in the repo OR the shared
    templates directory. The caller passes the result via ``--config`` to
    git-cliff so the fallback works without a repo-local file.
    """
    local = repo_root / "cliff.toml"
    if local.exists():
        return local

    shared = _shared_templates_dir() / "cliff.toml"
    if shared.exists():
        return shared

    raise CliffError(
        f"no cliff.toml at {local} and no shared template at {shared}. "
        f"Symlink one in: ln -s {shared} {local}"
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
