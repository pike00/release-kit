from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from release_kit import cliff


def test_resolve_config_prefers_local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    local = tmp_path / "cliff.toml"
    local.write_text("[changelog]\nbody = 'local'\n", encoding="utf-8")

    shared_dir = tmp_path / "shared"
    shared_dir.mkdir()
    (shared_dir / "cliff.toml").write_text("[changelog]\nbody = 'shared'\n", encoding="utf-8")
    monkeypatch.setenv("RELEASE_KIT_TEMPLATES_DIR", str(shared_dir))

    assert cliff.resolve_config(tmp_path) == local


def test_resolve_config_falls_back_to_shared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared_dir = tmp_path / "shared"
    shared_dir.mkdir()
    shared_cfg = shared_dir / "cliff.toml"
    shared_cfg.write_text("[changelog]\nbody = 'shared'\n", encoding="utf-8")
    monkeypatch.setenv("RELEASE_KIT_TEMPLATES_DIR", str(shared_dir))

    # tmp_path has no cliff.toml of its own.
    assert cliff.resolve_config(tmp_path) == shared_cfg


def test_resolve_config_env_override_missing_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Explicit RELEASE_KIT_TEMPLATES_DIR that has no cliff.toml → error."""
    monkeypatch.setenv("RELEASE_KIT_TEMPLATES_DIR", str(tmp_path / "no-such-dir"))
    with pytest.raises(cliff.CliffError, match="no cliff.toml"):
        cliff.resolve_config(tmp_path)


def test_resolve_config_falls_back_to_bundled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No local cliff.toml and no env override → bundled package data is used."""
    monkeypatch.delenv("RELEASE_KIT_TEMPLATES_DIR", raising=False)
    result = cliff.resolve_config(tmp_path)
    assert result.exists()
    assert result.name == "cliff.toml"
    # Bundled file lives inside the release_kit package directory.
    assert "release_kit" in str(result)


# --- _resolve_cmd ---

def test_resolve_cmd_prefers_git_cliff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/git-cliff" if name == "git-cliff" else None)
    assert cliff._resolve_cmd() == ["git-cliff"]


def test_resolve_cmd_falls_back_to_uvx(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/uvx" if name == "uvx" else None)
    assert cliff._resolve_cmd() == ["uvx", "git-cliff@latest"]


def test_resolve_cmd_raises_when_neither(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(cliff.CliffError, match="not installed"):
        cliff._resolve_cmd()


# --- update_changelog ---

def _proc(returncode: int, stderr: str = "", stdout: str = "") -> MagicMock:
    m = MagicMock()
    m.returncode = returncode
    m.stderr = stderr
    m.stdout = stdout
    return m


def test_update_changelog_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/git-cliff" if name == "git-cliff" else None)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: _proc(0))
    result = cliff.update_changelog(tmp_path, version="v0.3.0")
    assert result == tmp_path / "CHANGELOG.md"


def test_update_changelog_custom_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom = tmp_path / "docs" / "CHANGES.md"
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/git-cliff" if name == "git-cliff" else None)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: _proc(0))
    result = cliff.update_changelog(tmp_path, version="v0.3.0", path=custom)
    assert result == custom


def test_update_changelog_failure_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/git-cliff" if name == "git-cliff" else None)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: _proc(1, stderr="cliff error"))
    with pytest.raises(cliff.CliffError, match="cliff error"):
        cliff.update_changelog(tmp_path, version="v0.3.0")


def test_update_changelog_failure_uses_stdout_when_no_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/git-cliff" if name == "git-cliff" else None)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: _proc(1, stdout="from stdout"))
    with pytest.raises(cliff.CliffError, match="from stdout"):
        cliff.update_changelog(tmp_path, version="v0.3.0")


# --- backfill ---

def test_backfill_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/git-cliff" if name == "git-cliff" else None)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: _proc(0))
    result = cliff.backfill(tmp_path)
    assert result == tmp_path / "CHANGELOG.md"


def test_backfill_failure_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/git-cliff" if name == "git-cliff" else None)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: _proc(1, stderr="backfill failed"))
    with pytest.raises(cliff.CliffError, match="backfill failed"):
        cliff.backfill(tmp_path)
