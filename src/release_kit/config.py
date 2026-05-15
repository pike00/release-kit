"""Per-project configuration loader.

Reads ``[tool.release-kit]`` from the consumer repo's ``pyproject.toml``,
falling back to ``[project]`` fields for ``project_name`` /
``project_description``. ``install_command_template`` is the only required
field that has no fallback.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ReasoningEffort = Literal["low", "medium", "high"]


class ProjectConfig(BaseModel):
    """Resolved release-kit configuration for one consumer repo."""

    project_name: str
    project_description: str = ""
    install_command_template: str = Field(
        description='e.g. "uv tool install drape=={version}"',
    )
    voice_notes: str = ""
    extra_instructions: str = ""
    litellm_model: str = "deepseek-v4-pro-cloud"
    reasoning_effort: ReasoningEffort = "low"
    changelog_path: str = "CHANGELOG.md"
    branch: str = "main"

    @model_validator(mode="after")
    def _check_install_template(self) -> "ProjectConfig":
        if "{version}" not in self.install_command_template:
            raise ValueError(
                "install_command_template must contain the literal '{version}' placeholder"
            )
        return self


class ConfigError(Exception):
    """Raised when a consumer repo is missing required configuration."""


def load(repo_root: Path) -> ProjectConfig:
    """Load configuration from ``repo_root/pyproject.toml``."""
    pyproject = repo_root / "pyproject.toml"
    if not pyproject.exists():
        raise ConfigError(f"no pyproject.toml at {pyproject}")

    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    project = data.get("project", {})
    tool_cfg = data.get("tool", {}).get("release-kit", {})

    name = tool_cfg.get("project_name") or project.get("name")
    if not name:
        raise ConfigError(
            "project_name not set in [tool.release-kit] and no [project].name in pyproject.toml"
        )

    install = tool_cfg.get("install_command_template")
    if not install:
        raise ConfigError(
            "[tool.release-kit].install_command_template is required "
            '(e.g. "uv tool install {name}=={{version}}")'
        )

    return ProjectConfig(
        project_name=name,
        project_description=tool_cfg.get("project_description") or project.get("description", ""),
        install_command_template=install,
        voice_notes=tool_cfg.get("voice_notes", ""),
        extra_instructions=tool_cfg.get("extra_instructions", ""),
        litellm_model=tool_cfg.get("litellm_model", "deepseek-v4-pro-cloud"),
        reasoning_effort=tool_cfg.get("reasoning_effort", "low"),
        changelog_path=tool_cfg.get("changelog_path", "CHANGELOG.md"),
        branch=tool_cfg.get("branch", "main"),
    )
