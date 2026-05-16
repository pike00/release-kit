"""Tests for release-kit init injection helpers in cli.py."""

from __future__ import annotations

from pathlib import Path

# ── helpers ────────────────────────────────────────────────────────────────

def _write(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")


# ── _inject_into_pyproject ─────────────────────────────────────────────────


def test_inject_pyproject_no_tool_table(tmp_path: Path) -> None:
    _write(tmp_path / "pyproject.toml", "[project]\nname = 'myapp'\n")
    from release_kit.cli import _inject_into_pyproject
    _inject_into_pyproject(tmp_path / "pyproject.toml", "myapp")
    import tomllib
    data = tomllib.loads((tmp_path / "pyproject.toml").read_text())
    assert data["tool"]["release-kit"]["project_name"] == "myapp"
    assert data["tool"]["release-kit"]["branch"] == "main"


def test_inject_pyproject_existing_tool_table(tmp_path: Path) -> None:
    body = "[project]\nname = 'myapp'\n\n[tool.ruff]\nselect = ['E']\n"
    _write(tmp_path / "pyproject.toml", body)
    from release_kit.cli import _inject_into_pyproject
    _inject_into_pyproject(tmp_path / "pyproject.toml", "myapp")
    import tomllib
    data = tomllib.loads((tmp_path / "pyproject.toml").read_text())
    assert data["tool"]["release-kit"]["project_name"] == "myapp"
    # Existing sibling table is preserved.
    assert data["tool"]["ruff"]["select"] == ["E"]


def test_inject_pyproject_force_overwrites_existing(tmp_path: Path) -> None:
    """Injecting when [tool.release-kit] already exists must not raise KeyAlreadyPresent."""
    _write(tmp_path / "pyproject.toml", """\
[project]
name = "myapp"

[tool.release-kit]
project_name = "old-name"
branch = "master"
""")
    from release_kit.cli import _inject_into_pyproject
    # Must not raise.
    _inject_into_pyproject(tmp_path / "pyproject.toml", "new-name")
    import tomllib
    data = tomllib.loads((tmp_path / "pyproject.toml").read_text())
    assert data["tool"]["release-kit"]["project_name"] == "new-name"


# ── _inject_into_cargo ─────────────────────────────────────────────────────


def test_inject_cargo_no_metadata(tmp_path: Path) -> None:
    _write(tmp_path / "Cargo.toml", "[package]\nname = 'my-crate'\n")
    from release_kit.cli import _inject_into_cargo
    _inject_into_cargo(tmp_path / "Cargo.toml", "my-crate")
    import tomllib
    data = tomllib.loads((tmp_path / "Cargo.toml").read_text())
    assert data["package"]["metadata"]["release-kit"]["project_name"] == "my-crate"


def test_inject_cargo_force_overwrites_existing(tmp_path: Path) -> None:
    _write(tmp_path / "Cargo.toml", """\
[package]
name = "my-crate"

[package.metadata.release-kit]
project_name = "old-name"
""")
    from release_kit.cli import _inject_into_cargo
    _inject_into_cargo(tmp_path / "Cargo.toml", "new-name")
    import tomllib
    data = tomllib.loads((tmp_path / "Cargo.toml").read_text())
    assert data["package"]["metadata"]["release-kit"]["project_name"] == "new-name"


# ── _init_config: release-kit.toml removal on successful injection ─────────


def test_init_config_removes_shadowing_rk_toml_when_pyproject_present(tmp_path: Path) -> None:
    """When pyproject.toml exists and injection succeeds, release-kit.toml is removed."""
    _write(tmp_path / "pyproject.toml", "[project]\nname = 'myapp'\n")
    _write(tmp_path / "release-kit.toml", "[release-kit]\nproject_name = 'old'\n")

    from release_kit.cli import _init_config

    wrote: list[str] = []
    skipped: list[str] = []
    _init_config(tmp_path, force=True, wrote=wrote, skipped=skipped)

    assert not (tmp_path / "release-kit.toml").exists()
    assert any("removed" in w for w in wrote)
    assert any("pyproject.toml" in w for w in wrote)


def test_init_config_removes_shadowing_rk_toml_when_cargo_present(tmp_path: Path) -> None:
    _write(tmp_path / "Cargo.toml", "[package]\nname = 'my-crate'\n")
    _write(tmp_path / "release-kit.toml", "[release-kit]\nproject_name = 'old'\n")

    from release_kit.cli import _init_config

    wrote: list[str] = []
    skipped: list[str] = []
    _init_config(tmp_path, force=True, wrote=wrote, skipped=skipped)

    assert not (tmp_path / "release-kit.toml").exists()
    assert any("removed" in w for w in wrote)


def test_init_config_skips_when_config_already_present(tmp_path: Path) -> None:
    _write(tmp_path / "release-kit.toml", "[release-kit]\nproject_name = 'existing'\n")

    from release_kit.cli import _init_config

    wrote: list[str] = []
    skipped: list[str] = []
    _init_config(tmp_path, force=False, wrote=wrote, skipped=skipped)

    assert not wrote
    assert any("config" in s for s in skipped)


def test_init_config_creates_rk_toml_when_no_manifest(tmp_path: Path) -> None:
    from release_kit.cli import _init_config

    wrote: list[str] = []
    skipped: list[str] = []
    _init_config(tmp_path, force=True, wrote=wrote, skipped=skipped)

    assert (tmp_path / "release-kit.toml").exists()
    assert any("release-kit.toml" in w for w in wrote)
