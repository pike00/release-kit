from __future__ import annotations

from pathlib import Path

import pytest

from release_kit import config


def write(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")


# ── pyproject.toml source ──────────────────────────────────────────────────


def test_load_full_pyproject(tmp_path: Path) -> None:
    write(tmp_path / "pyproject.toml", """\
[project]
name = "drape"
description = "Mask secrets"

[tool.release-kit]
install_command_template = "uv tool install drape=={version}"
voice_notes = "terse"
extra_instructions = "no emoji"
model = "gpt-4o"
base_url = "http://localhost:4000"
reasoning_effort = "medium"
changelog_path = "CHANGES.md"
branch = "master"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "drape"
    assert cfg.project_description == "Mask secrets"
    assert cfg.install_command_template == "uv tool install drape=={version}"
    assert cfg.voice_notes == "terse"
    assert cfg.extra_instructions == "no emoji"
    assert cfg.model == "gpt-4o"
    assert cfg.base_url == "http://localhost:4000"
    assert cfg.reasoning_effort == "medium"
    assert cfg.changelog_path == "CHANGES.md"
    assert cfg.branch == "master"
    assert cfg.source_file == tmp_path / "pyproject.toml"


def test_pyproject_falls_back_to_project_fields(tmp_path: Path) -> None:
    write(tmp_path / "pyproject.toml", """\
[project]
name = "drape"
description = "from project block"

[tool.release-kit]
install_command_template = "uv tool install drape=={version}"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "drape"
    assert cfg.project_description == "from project block"
    assert cfg.model == "gpt-4o-mini"
    assert cfg.base_url == ""
    assert cfg.reasoning_effort == "low"
    assert cfg.changelog_path == "CHANGELOG.md"
    assert cfg.branch == "main"


def test_pyproject_litellm_model_back_compat(tmp_path: Path) -> None:
    """Legacy litellm_model key in pyproject.toml still loads correctly."""
    write(tmp_path / "pyproject.toml", """\
[project]
name = "drape"

[tool.release-kit]
litellm_model = "deepseek/deepseek-chat"
""")
    cfg = config.load(tmp_path)
    assert cfg.model == "deepseek/deepseek-chat"


def test_pyproject_missing_tool_block_raises(tmp_path: Path) -> None:
    write(tmp_path / "pyproject.toml", """\
[project]
name = "drape"
""")
    with pytest.raises(config.ConfigError, match=r"no \[tool\.release-kit\] table"):
        config.load(tmp_path)


def test_pyproject_missing_project_name_raises(tmp_path: Path) -> None:
    write(tmp_path / "pyproject.toml", """\
[tool.release-kit]
install_command_template = "uv tool install x=={version}"
""")
    with pytest.raises(config.ConfigError, match="project_name not set"):
        config.load(tmp_path)


# ── release-kit.toml source ────────────────────────────────────────────────


def test_load_release_kit_toml(tmp_path: Path) -> None:
    write(tmp_path / "release-kit.toml", """\
[release-kit]
project_name = "docket"
project_description = "Project task tracker"
branch = "master"
model = "gpt-4o"
reasoning_effort = "low"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "docket"
    assert cfg.project_description == "Project task tracker"
    assert cfg.branch == "master"
    assert cfg.model == "gpt-4o"
    assert cfg.install_command_template is None  # optional, omitted
    assert cfg.source_file == tmp_path / "release-kit.toml"


def test_release_kit_toml_litellm_model_back_compat(tmp_path: Path) -> None:
    """Legacy litellm_model key in release-kit.toml still loads correctly."""
    write(tmp_path / "release-kit.toml", """\
[release-kit]
project_name = "docket"
litellm_model = "deepseek/deepseek-chat"
""")
    cfg = config.load(tmp_path)
    assert cfg.model == "deepseek/deepseek-chat"


def test_release_kit_toml_takes_precedence_over_pyproject(tmp_path: Path) -> None:
    write(tmp_path / "release-kit.toml", """\
[release-kit]
project_name = "winner"
""")
    write(tmp_path / "pyproject.toml", """\
[tool.release-kit]
project_name = "loser"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "winner"


def test_release_kit_toml_missing_table_raises(tmp_path: Path) -> None:
    write(tmp_path / "release-kit.toml", "# empty\n")
    with pytest.raises(config.ConfigError, match=r"no \[release-kit\] top-level table"):
        config.load(tmp_path)


def test_release_kit_toml_missing_name_raises(tmp_path: Path) -> None:
    write(tmp_path / "release-kit.toml", """\
[release-kit]
branch = "main"
""")
    with pytest.raises(config.ConfigError, match="project_name is required"):
        config.load(tmp_path)


# ── Cargo.toml source ─────────────────────────────────────────────────────


def test_load_cargo_toml(tmp_path: Path) -> None:
    write(tmp_path / "Cargo.toml", """\
[package]
name = "my-crate"
description = "A Rust crate"
version = "0.1.0"

[package.metadata.release-kit]
branch = "main"
model = "gpt-4o"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "my-crate"
    assert cfg.project_description == "A Rust crate"
    assert cfg.model == "gpt-4o"
    assert cfg.source_file == tmp_path / "Cargo.toml"


def test_cargo_toml_explicit_project_name_overrides_package(tmp_path: Path) -> None:
    write(tmp_path / "Cargo.toml", """\
[package]
name = "my-crate"

[package.metadata.release-kit]
project_name = "explicit-name"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "explicit-name"


def test_cargo_toml_missing_metadata_raises(tmp_path: Path) -> None:
    write(tmp_path / "Cargo.toml", """\
[package]
name = "my-crate"
""")
    with pytest.raises(config.ConfigError, match=r"no \[package\.metadata\.release-kit\]"):
        config.load(tmp_path)


# ── package.json source ────────────────────────────────────────────────────


def test_load_package_json(tmp_path: Path) -> None:
    write(tmp_path / "package.json", """\
{
  "name": "my-app",
  "description": "A Node app",
  "release-kit": {
    "branch": "main",
    "model": "gpt-4o"
  }
}
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "my-app"
    assert cfg.project_description == "A Node app"
    assert cfg.model == "gpt-4o"
    assert cfg.source_file == tmp_path / "package.json"


def test_package_json_explicit_project_name_overrides_name(tmp_path: Path) -> None:
    write(tmp_path / "package.json", """\
{
  "name": "@scope/my-app",
  "release-kit": {
    "project_name": "my-app"
  }
}
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "my-app"


def test_package_json_missing_release_kit_key_raises(tmp_path: Path) -> None:
    write(tmp_path / "package.json", '{"name": "my-app"}')
    with pytest.raises(config.ConfigError, match='"release-kit" key'):
        config.load(tmp_path)


# ── precedence ─────────────────────────────────────────────────────────────


def test_pyproject_beats_cargo(tmp_path: Path) -> None:
    write(tmp_path / "pyproject.toml", """\
[tool.release-kit]
project_name = "python-winner"
""")
    write(tmp_path / "Cargo.toml", """\
[package]
name = "rust-loser"

[package.metadata.release-kit]
project_name = "rust-loser"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "python-winner"


def test_cargo_beats_package_json(tmp_path: Path) -> None:
    write(tmp_path / "Cargo.toml", """\
[package]
name = "rust-winner"

[package.metadata.release-kit]
project_name = "rust-winner"
""")
    write(tmp_path / "package.json", '{"name": "js-loser", "release-kit": {"project_name": "js-loser"}}')
    cfg = config.load(tmp_path)
    assert cfg.project_name == "rust-winner"


# ── no manifest ────────────────────────────────────────────────────────────


def test_load_missing_all_manifests_raises(tmp_path: Path) -> None:
    with pytest.raises(config.ConfigError, match="no release-kit config found"):
        config.load(tmp_path)


# ── install_command_template validation ────────────────────────────────────


def test_install_template_is_optional(tmp_path: Path) -> None:
    write(tmp_path / "release-kit.toml", """\
[release-kit]
project_name = "docket"
""")
    cfg = config.load(tmp_path)
    assert cfg.install_command_template is None


def test_install_template_must_have_version_placeholder(tmp_path: Path) -> None:
    write(tmp_path / "release-kit.toml", """\
[release-kit]
project_name = "drape"
install_command_template = "uv tool install drape"
""")
    with pytest.raises(Exception, match="version"):
        config.load(tmp_path)
