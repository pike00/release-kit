from __future__ import annotations

from pathlib import Path

import pytest

from release_kit import config


def write_pyproject(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")


def test_load_full_config(tmp_path: Path) -> None:
    write_pyproject(tmp_path / "pyproject.toml", """\
[project]
name = "drape"
description = "Mask secrets"

[tool.release-kit]
install_command_template = "uv tool install drape=={version}"
voice_notes = "terse"
extra_instructions = "no emoji"
litellm_model = "deepseek-v4-pro-cloud"
reasoning_effort = "medium"
changelog_path = "CHANGES.md"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "drape"
    assert cfg.project_description == "Mask secrets"
    assert cfg.install_command_template == "uv tool install drape=={version}"
    assert cfg.voice_notes == "terse"
    assert cfg.extra_instructions == "no emoji"
    assert cfg.reasoning_effort == "medium"
    assert cfg.changelog_path == "CHANGES.md"


def test_load_falls_back_to_project_fields(tmp_path: Path) -> None:
    write_pyproject(tmp_path / "pyproject.toml", """\
[project]
name = "drape"
description = "from project block"

[tool.release-kit]
install_command_template = "uv tool install drape=={version}"
""")
    cfg = config.load(tmp_path)
    assert cfg.project_name == "drape"
    assert cfg.project_description == "from project block"
    assert cfg.litellm_model == "deepseek-v4-pro-cloud"
    assert cfg.reasoning_effort == "low"
    assert cfg.changelog_path == "CHANGELOG.md"


def test_load_missing_pyproject_raises(tmp_path: Path) -> None:
    with pytest.raises(config.ConfigError, match="no pyproject.toml"):
        config.load(tmp_path)


def test_load_missing_install_template_raises(tmp_path: Path) -> None:
    write_pyproject(tmp_path / "pyproject.toml", """\
[project]
name = "drape"
""")
    with pytest.raises(config.ConfigError, match="install_command_template is required"):
        config.load(tmp_path)


def test_install_template_must_have_version_placeholder(tmp_path: Path) -> None:
    write_pyproject(tmp_path / "pyproject.toml", """\
[project]
name = "drape"

[tool.release-kit]
install_command_template = "uv tool install drape"
""")
    with pytest.raises(Exception, match="version"):
        config.load(tmp_path)


def test_missing_project_name_with_no_fallback_raises(tmp_path: Path) -> None:
    write_pyproject(tmp_path / "pyproject.toml", """\
[tool.release-kit]
install_command_template = "uv tool install x=={version}"
""")
    with pytest.raises(config.ConfigError, match="project_name not set"):
        config.load(tmp_path)
