"""Git plumbing: preflight, version-from-tag, commit log, tag + push."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

BumpLevel = Literal["patch", "minor", "major"]

SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


class GitError(Exception):
    """Any git operation that fails or violates a preflight rule."""


def _run(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise GitError(f"`{' '.join(args)}` failed:\n{proc.stderr.strip()}")
    return proc.stdout.rstrip("\n")


def repo_root(start: Path | None = None) -> Path:
    """Return the top-level git directory containing ``start`` (or cwd)."""
    cwd = start or Path.cwd()
    return Path(_run(["git", "rev-parse", "--show-toplevel"], cwd=cwd))


def preflight(
    root: Path,
    required_cli: list[str] | None = None,
    branch: str = "main",
) -> None:
    """Verify cleanliness and tooling before mutating anything.

    Checks:
      - on the configured release branch (default ``main``)
      - clean working tree (no unstaged or staged changes)
      - local branch matches origin/<branch> after a fetch
      - every CLI in ``required_cli`` resolves on ``$PATH``
    """
    current = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root)
    if current != branch:
        raise GitError(f"must be on {branch} (currently on {current!r})")

    if _run(["git", "status", "--porcelain"], cwd=root):
        raise GitError("working tree is dirty; commit or stash first")

    _run(["git", "fetch", "--quiet", "--prune", "--prune-tags", "--tags", "origin", branch],
         cwd=root)
    # Best-effort tag push; non-FF rejections are fine and silenced.
    subprocess.run(["git", "push", "--quiet", "--tags", "origin"], cwd=root,
                   capture_output=True, check=False)

    local_sha = _run(["git", "rev-parse", "HEAD"], cwd=root)
    remote_sha = _run(["git", "rev-parse", f"origin/{branch}"], cwd=root)
    if local_sha != remote_sha:
        raise GitError(
            f"local {branch} ({local_sha[:8]}) is not in sync with origin/{branch} "
            f"({remote_sha[:8]}); pull/rebase + push first"
        )

    missing = [t for t in (required_cli or []) if shutil.which(t) is None]
    if missing:
        raise GitError(f"required CLI(s) not on PATH: {', '.join(missing)}")


def last_tag(root: Path) -> str | None:
    """Return the most recent annotated/lightweight tag, or ``None``."""
    try:
        return _run(["git", "describe", "--tags", "--abbrev=0"], cwd=root)
    except GitError:
        return None


@dataclass(frozen=True)
class VersionPlan:
    current: str            # "0.2.0" (no leading v)
    new: str                # "0.3.0"
    new_tag: str            # "v0.3.0"
    log_range: str          # "v0.2.0..HEAD" or "HEAD"
    previous_tag: str | None  # raw tag string, or None if first release


def plan_bump(root: Path, level: BumpLevel) -> VersionPlan:
    """Compute the next semver from the latest tag."""
    tag = last_tag(root)
    if tag:
        current = tag.removeprefix("v")
        log_range = f"{tag}..HEAD"
    else:
        current = "0.0.0"
        log_range = "HEAD"

    m = SEMVER_RE.match(current)
    if not m:
        raise GitError(f"latest tag {tag!r} is not semver-shaped (X.Y.Z)")
    major, minor, patch = (int(x) for x in m.groups())

    if level == "patch":
        new = f"{major}.{minor}.{patch + 1}"
    elif level == "minor":
        new = f"{major}.{minor + 1}.0"
    elif level == "major":
        new = f"{major + 1}.0.0"
    else:  # pragma: no cover — Literal guards this
        raise GitError(f"unknown bump level: {level!r}")

    new_tag = f"v{new}"
    # Refuse to clobber an existing tag.
    existing = subprocess.run(["git", "rev-parse", new_tag], cwd=root,
                              capture_output=True, check=False)
    if existing.returncode == 0:
        raise GitError(f"tag {new_tag} already exists")

    return VersionPlan(current=current, new=new, new_tag=new_tag,
                       log_range=log_range, previous_tag=tag)


def collect_commits(root: Path, log_range: str) -> str:
    """Return ``git log --no-merges`` output for the range."""
    commits = _run(
        ["git", "log", "--no-merges", "--pretty=format:- %s%n%b", log_range],
        cwd=root,
    )
    if not commits.strip():
        raise GitError(f"no commits in {log_range} — nothing to release")
    return commits


def commit_count(commits: str) -> int:
    """Count the bullet lines from ``collect_commits`` output."""
    return sum(1 for line in commits.splitlines() if line.startswith("- "))


def commit_release_changes(root: Path, tag: str) -> bool:
    """If the working tree has uncommitted changes, commit + push them.

    Called between the CHANGELOG update and the tag so that the tagged commit
    contains the changelog entry. Returns True if a commit was made.

    Refuses if any dirty file is outside the allowlist of changelog and
    lock files — preflight required a clean tree, so anything unexpected
    after our own mutations is the consumer's stray edit.
    """
    status = _run(["git", "status", "--porcelain"], cwd=root)
    if not status:
        return False

    allowed = {
        "CHANGELOG.md",
        "pyproject.toml", "uv.lock",
        "Cargo.toml", "Cargo.lock",
        "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
    }
    dirty = {line[3:].strip() for line in status.splitlines()}
    unexpected = dirty - allowed
    if unexpected:
        raise GitError(
            f"unexpected dirty files after CHANGELOG update: {sorted(unexpected)}. "
            "release-kit only auto-commits changelog and lock files."
        )

    _run(["git", "add", *sorted(dirty)], cwd=root)
    _run(["git", "commit", "-m", f"chore(release): {tag}"], cwd=root)
    _run(["git", "push", "origin", "HEAD"], cwd=root)
    return True


def create_and_push_tag(root: Path, tag: str, message: str) -> None:
    """Create an annotated tag and push it to ``origin``."""
    _run(["git", "tag", "-a", tag, "-m", message], cwd=root)
    _run(["git", "push", "origin", tag], cwd=root)
