from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from release_kit import git as gitmod

from .conftest import make_commit, make_tag


def test_repo_root(tmp_git_repo: Path) -> None:
    assert gitmod.repo_root(tmp_git_repo).resolve() == tmp_git_repo.resolve()


def test_last_tag_none_on_empty_repo(tmp_git_repo: Path) -> None:
    assert gitmod.last_tag(tmp_git_repo) is None


def test_last_tag_returns_latest(tmp_git_repo: Path) -> None:
    make_tag(tmp_git_repo, "v0.1.0")
    make_commit(tmp_git_repo, "second")
    make_tag(tmp_git_repo, "v0.2.0")
    assert gitmod.last_tag(tmp_git_repo) == "v0.2.0"


@pytest.mark.parametrize(
    "current_tag,level,expected_new,expected_tag",
    [
        (None, "patch", "0.0.1", "v0.0.1"),
        ("v0.1.0", "patch", "0.1.1", "v0.1.1"),
        ("v0.1.0", "minor", "0.2.0", "v0.2.0"),
        ("v0.1.0", "major", "1.0.0", "v1.0.0"),
        ("v1.2.3", "patch", "1.2.4", "v1.2.4"),
    ],
)
def test_plan_bump(tmp_git_repo: Path, current_tag: str | None, level: str,
                   expected_new: str, expected_tag: str) -> None:
    if current_tag:
        make_tag(tmp_git_repo, current_tag)
    plan = gitmod.plan_bump(tmp_git_repo, level)  # type: ignore[arg-type]
    assert plan.new == expected_new
    assert plan.new_tag == expected_tag


def test_plan_bump_refuses_existing_tag(tmp_git_repo: Path,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    make_tag(tmp_git_repo, "v0.1.0")
    # Also tag v0.1.1 on the same commit, then force last_tag to still return
    # v0.1.0 — plan_bump will compute v0.1.1 and must refuse the collision.
    subprocess.run(["git", "-C", str(tmp_git_repo), "tag", "v0.1.1"], check=True)
    monkeypatch.setattr(gitmod, "last_tag", lambda _root: "v0.1.0")
    with pytest.raises(gitmod.GitError, match="already exists"):
        gitmod.plan_bump(tmp_git_repo, "patch")


def test_plan_bump_rejects_non_semver_tag(tmp_git_repo: Path) -> None:
    make_tag(tmp_git_repo, "release-2026q1")
    with pytest.raises(gitmod.GitError, match="semver-shaped"):
        gitmod.plan_bump(tmp_git_repo, "patch")


def test_collect_commits_lists_messages(tmp_git_repo: Path) -> None:
    make_tag(tmp_git_repo, "v0.1.0")
    make_commit(tmp_git_repo, "add: new flag")
    make_commit(tmp_git_repo, "fix: edge case")
    commits = gitmod.collect_commits(tmp_git_repo, "v0.1.0..HEAD")
    assert "add: new flag" in commits
    assert "fix: edge case" in commits
    assert gitmod.commit_count(commits) == 2


def test_collect_commits_empty_range_raises(tmp_git_repo: Path) -> None:
    make_tag(tmp_git_repo, "v0.1.0")
    with pytest.raises(gitmod.GitError, match="nothing to release"):
        gitmod.collect_commits(tmp_git_repo, "v0.1.0..HEAD")


def test_preflight_rejects_non_main(tmp_git_repo: Path) -> None:
    subprocess.run(["git", "-C", str(tmp_git_repo), "checkout", "-q", "-b", "feature"], check=True)
    with pytest.raises(gitmod.GitError, match="must be on main"):
        gitmod.preflight(tmp_git_repo)


def test_preflight_honors_custom_branch(
    tmp_git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """preflight with branch='master' should reject 'main' and accept 'master'."""
    def fake_run(args: list[str], cwd: Path) -> str:
        if args[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return "master"
        if args[:2] == ["git", "status"]:
            return ""
        if args[:3] == ["git", "rev-parse", "HEAD"]:
            return "abc"
        if args[:3] == ["git", "rev-parse", "origin/master"]:
            return "abc"
        return ""

    monkeypatch.setattr(gitmod, "_run", fake_run)
    # Should NOT raise — matching branch.
    gitmod.preflight(tmp_git_repo, branch="master")


def test_preflight_rejects_main_when_branch_is_master(tmp_git_repo: Path) -> None:
    # tmp_git_repo defaults to 'main'; with branch='master' we should reject.
    with pytest.raises(gitmod.GitError, match="must be on master"):
        gitmod.preflight(tmp_git_repo, branch="master")


def test_preflight_rejects_dirty_tree(tmp_git_repo: Path) -> None:
    (tmp_git_repo / "dirty.txt").write_text("x\n", encoding="utf-8")
    with pytest.raises(gitmod.GitError, match="dirty"):
        gitmod.preflight(tmp_git_repo)


def test_collect_commits_counts_only_bullet_lines(tmp_git_repo: Path) -> None:
    make_tag(tmp_git_repo, "v0.1.0")
    make_commit(tmp_git_repo, "feat: thing")
    commits = gitmod.collect_commits(tmp_git_repo, "v0.1.0..HEAD")
    # Body lines (non-bullets) should not inflate the count.
    assert gitmod.commit_count(commits) == 1


# --- commit_release_changes ---

def test_commit_release_changes_no_dirty_files(tmp_git_repo: Path) -> None:
    result = gitmod.commit_release_changes(tmp_git_repo, "v0.3.0")
    assert result is False


def test_commit_release_changes_allowed_files(tmp_git_repo: Path) -> None:
    (tmp_git_repo / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run(args: list[str], cwd: Path) -> str:
        calls.append(args)
        if args[:2] == ["git", "status"]:
            return "M  CHANGELOG.md"
        return ""

    import release_kit.git as gitmod_mod
    original = gitmod_mod._run
    gitmod_mod._run = fake_run  # type: ignore[assignment]
    try:
        result = gitmod.commit_release_changes(tmp_git_repo, "v0.3.0")
    finally:
        gitmod_mod._run = original
    assert result is True
    # add + commit + push were called
    assert any(args[:2] == ["git", "add"] for args in calls)
    assert any("commit" in args for args in calls)
    assert any("push" in args for args in calls)


def test_commit_release_changes_unexpected_files_raises(
    tmp_git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(args: list[str], cwd: Path) -> str:
        if args[:2] == ["git", "status"]:
            return "M  secret.py"
        return ""

    monkeypatch.setattr(gitmod, "_run", fake_run)
    with pytest.raises(gitmod.GitError, match="unexpected dirty files"):
        gitmod.commit_release_changes(tmp_git_repo, "v0.3.0")


# --- create_and_push_tag ---

def test_create_and_push_tag(tmp_git_repo: Path) -> None:
    """create_and_push_tag via monkeypatched _run — avoids needing a real remote."""
    calls: list[list[str]] = []

    def fake_run(args: list[str], cwd: Path) -> str:
        calls.append(args)
        return ""

    import release_kit.git as gitmod_mod
    original = gitmod_mod._run
    gitmod_mod._run = fake_run  # type: ignore[assignment]
    try:
        gitmod.create_and_push_tag(tmp_git_repo, "v0.3.0", "chore(release): v0.3.0")
    finally:
        gitmod_mod._run = original

    assert any(args[:3] == ["git", "tag", "-a"] for args in calls)
    assert any("push" in args and "v0.3.0" in args for args in calls)


def test_preflight_missing_cli(tmp_git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Force preflight past the branch + cleanliness + sync checks by stubbing
    # the remote-sync portion. Easiest: rename PATH so `definitely-not-a-cli`
    # is missing.
    # Skip the network-touching parts by monkey-patching _run; we only care
    # the CLI gate fires.
    calls: list[list[str]] = []

    def fake_run(args: list[str], cwd: Path) -> str:
        calls.append(args)
        # mimic clean tree + main branch + sync OK
        if args[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return "main"
        if args[:2] == ["git", "status"]:
            return ""
        if args[:3] == ["git", "rev-parse", "HEAD"]:
            return "abc"
        if args[:3] == ["git", "rev-parse", "origin/main"]:
            return "abc"
        return ""

    monkeypatch.setattr(gitmod, "_run", fake_run)
    with pytest.raises(gitmod.GitError, match="definitely-not-a-cli"):
        gitmod.preflight(tmp_git_repo, required_cli=["definitely-not-a-cli"])
