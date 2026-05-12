"""Thin wrapper around ``gh release create``."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path


class GitHubError(Exception):
    pass


def create_release(
    *,
    repo_root: Path,
    tag: str,
    title: str,
    body: str,
    target: str = "main",
    verify_tag: bool = True,
) -> None:
    """Create a GitHub release via the ``gh`` CLI.

    ``verify_tag=False`` matches the prior bash script's behavior of allowing
    a freshly-pushed tag to be picked up without an explicit existence check.
    """
    with tempfile.NamedTemporaryFile(
        prefix="release-notes-", suffix=".md", mode="w", encoding="utf-8", delete=False
    ) as f:
        f.write(body)
        notes_path = Path(f.name)

    try:
        cmd = [
            "gh", "release", "create", tag,
            "--target", target,
            "--title", title,
            "--notes-file", str(notes_path),
            f"--verify-tag={'true' if verify_tag else 'false'}",
        ]
        proc = subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise GitHubError(f"gh release create failed:\n{proc.stderr.strip()}")
    finally:
        notes_path.unlink(missing_ok=True)
