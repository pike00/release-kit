"""CLI smoke-tests for cmd_release, cmd_draft, and cmd_doctor.

These tests use typer.testing.CliRunner and monkeypatch to short-circuit
the external calls (git, LLM, gh) so that the CLI wiring and error-path
handling can be verified without a real repo or API key.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from release_kit.cli import app
from release_kit.notes import ReleaseNotes

runner = CliRunner()


# ── fixtures ───────────────────────────────────────────────────────────────


def _fake_cfg(tmp_path: Path) -> MagicMock:
    cfg = MagicMock()
    cfg.project_name = "myproject"
    cfg.branch = "main"
    cfg.model = "gpt-4o-mini"
    cfg.base_url = None
    cfg.changelog_path = ""
    cfg.install_command_template = None
    cfg.source_file = tmp_path / "release-kit.toml"
    return cfg


def _fake_plan(tmp_path: Path) -> MagicMock:
    plan = MagicMock()
    plan.current = "0.1.0"
    plan.new = "0.2.0"
    plan.new_tag = "v0.2.0"
    plan.previous_tag = "v0.1.0"
    plan.log_range = "v0.1.0..HEAD"
    return plan


def _fake_notes() -> ReleaseNotes:
    return ReleaseNotes(title="v0.2.0 — new stuff", body="### Added\n- things\n")


# ── cmd_doctor ─────────────────────────────────────────────────────────────


def test_doctor_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import cliff, config, git

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: _fake_cfg(tmp_path))
    monkeypatch.setattr(cliff, "resolve_config", lambda _root: tmp_path / "cliff.toml")
    import shutil
    monkeypatch.setattr(shutil, "which", lambda tool: f"/usr/bin/{tool}")

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "release-kit setup looks good" in result.stdout


def test_doctor_no_git_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import git

    monkeypatch.setattr(git, "repo_root", lambda: (_ for _ in ()).throw(git.GitError("not a repo")))

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1
    assert "not a repo" in result.stderr


def test_doctor_config_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import config, git

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: (_ for _ in ()).throw(
        config.ConfigError("no config found")
    ))

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1
    assert "config" in result.stderr


def test_doctor_missing_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import cliff, config, git

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: _fake_cfg(tmp_path))
    monkeypatch.setattr(cliff, "resolve_config", lambda _root: tmp_path / "cliff.toml")
    import shutil
    monkeypatch.setattr(shutil, "which", lambda tool: None)

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1
    assert "missing tool" in result.stderr


# ── cmd_draft ──────────────────────────────────────────────────────────────


def test_draft_prints_json_to_stdout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import config, git, notes

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: _fake_cfg(tmp_path))
    monkeypatch.setattr(git, "last_tag", lambda _root: "v0.1.0")
    monkeypatch.setattr(git, "collect_commits", lambda _root, _range: "commit1\ncommit2")
    monkeypatch.setattr(git, "plan_bump", lambda _root, _level: _fake_plan(tmp_path))
    monkeypatch.setattr(notes, "draft_notes", lambda **_kw: _fake_notes())

    result = runner.invoke(app, ["draft"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["title"] == "v0.2.0 — new stuff"
    assert "Added" in payload["body"]


def test_draft_saves_to_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import config, git, notes

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: _fake_cfg(tmp_path))
    monkeypatch.setattr(git, "last_tag", lambda _root: "v0.1.0")
    monkeypatch.setattr(git, "collect_commits", lambda _root, _range: "commit1")
    monkeypatch.setattr(git, "plan_bump", lambda _root, _level: _fake_plan(tmp_path))
    monkeypatch.setattr(notes, "draft_notes", lambda **_kw: _fake_notes())

    out_file = tmp_path / "notes.json"
    result = runner.invoke(app, ["draft", "--output", str(out_file)])
    assert result.exit_code == 0
    assert out_file.exists()
    payload = json.loads(out_file.read_text())
    assert payload["title"] == "v0.2.0 — new stuff"


def test_draft_llm_error_exits_nonzero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import config, git, notes

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: _fake_cfg(tmp_path))
    monkeypatch.setattr(git, "last_tag", lambda _root: "v0.1.0")
    monkeypatch.setattr(git, "collect_commits", lambda _root, _range: "")
    monkeypatch.setattr(git, "plan_bump", lambda _root, _level: _fake_plan(tmp_path))
    monkeypatch.setattr(
        notes, "draft_notes",
        lambda **_kw: (_ for _ in ()).throw(RuntimeError("connection refused"))
    )

    result = runner.invoke(app, ["draft"])
    assert result.exit_code == 1
    assert "LLM call failed" in result.stderr


# ── cmd_release ────────────────────────────────────────────────────────────


def test_release_invalid_level(monkeypatch: pytest.MonkeyPatch) -> None:
    result = runner.invoke(app, ["release", "bogus"])
    assert result.exit_code != 0


def test_release_no_git_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import git

    monkeypatch.setattr(git, "repo_root", lambda: (_ for _ in ()).throw(git.GitError("not a repo")))

    result = runner.invoke(app, ["release", "patch"])
    assert result.exit_code == 1
    assert "not a repo" in result.stderr


def test_release_preflight_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from release_kit import config, git

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: _fake_cfg(tmp_path))
    monkeypatch.setattr(
        git, "preflight",
        lambda _root, **_kw: (_ for _ in ()).throw(git.GitError("dirty working tree"))
    )

    result = runner.invoke(app, ["release", "patch"])
    assert result.exit_code == 1
    assert "dirty working tree" in result.stderr


def test_release_loads_notes_file_skips_llm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from release_kit import config, editor, git, github

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: _fake_cfg(tmp_path))
    monkeypatch.setattr(git, "preflight", lambda *a, **kw: None)
    monkeypatch.setattr(git, "plan_bump", lambda _root, _level: _fake_plan(tmp_path))
    monkeypatch.setattr(git, "collect_commits", lambda _root, _range: "c1\nc2")
    monkeypatch.setattr(git, "commit_count", lambda _commits: 2)
    monkeypatch.setattr(editor, "review", lambda drafted, **_kw: drafted)
    monkeypatch.setattr(git, "commit_release_changes", lambda *a, **kw: False)
    monkeypatch.setattr(git, "create_and_push_tag", lambda *a, **kw: None)
    monkeypatch.setattr(github, "create_release", lambda **_kw: None)

    notes_file = tmp_path / "notes.json"
    notes_file.write_text(
        json.dumps({"title": "v0.2.0", "body": "body"}), encoding="utf-8"
    )

    result = runner.invoke(app, ["release", "patch", "--notes-file", str(notes_file), "--yes"])
    assert result.exit_code == 0
    assert "Loaded notes from" in result.stdout
    assert "Done" in result.stdout


def test_release_notes_file_bad_json_exits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from release_kit import config, git

    monkeypatch.setattr(git, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load", lambda _root: _fake_cfg(tmp_path))
    monkeypatch.setattr(git, "preflight", lambda *a, **kw: None)
    monkeypatch.setattr(git, "plan_bump", lambda _root, _level: _fake_plan(tmp_path))
    monkeypatch.setattr(git, "collect_commits", lambda _root, _range: "c1")
    monkeypatch.setattr(git, "commit_count", lambda _commits: 1)

    bad_file = tmp_path / "bad.json"
    bad_file.write_text("not json", encoding="utf-8")

    result = runner.invoke(app, ["release", "patch", "--notes-file", str(bad_file), "--yes"])
    assert result.exit_code == 1
    assert "failed to load notes file" in result.stderr
