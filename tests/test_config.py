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


# ── neither source present ─────────────────────────────────────────────────


def test_load_missing_both_files_raises(tmp_path: Path) -> None:
    with pytest.raises(config.ConfigError, match="no release-kit.toml or pyproject.toml"):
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
