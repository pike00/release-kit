from __future__ import annotations

from pathlib import Path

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
