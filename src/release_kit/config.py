"""Per-project configuration loader.

Search order:
  1. ``<repo_root>/release-kit.toml`` — top-level ``[release-kit]`` table.
     Preferred for non-Python repos (Go, Svelte, etc.) and any repo that
     prefers a dedicated config file.
  2. ``<repo_root>/pyproject.toml`` — ``[tool.release-kit]`` table, falling
     back to ``[project]`` for ``project_name`` / ``project_description``.

``install_command_template`` is optional. When absent, the LLM is instructed
not to emit an Install section — appropriate for self-hosted services that
deploy via ``just deploy`` rather than installation by external users.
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
    install_command_template: str | None = Field(
        default=None,
        description=(
            'Optional install command shown in the release Install section, '
            'e.g. "uv tool install drape=={version}". Omit for service repos '
            "that aren't externally installable."
        ),
    )
    voice_notes: str = ""
    extra_instructions: str = ""
    model: str = Field(
        default="gpt-4o-mini",
        description=(
            "Model name passed to the OpenAI-compatible endpoint. "
            "Any model string your provider accepts (e.g. gpt-4o, deepseek/deepseek-chat, "
            "a LiteLLM alias). Overridable via OPENAI_MODEL env var."
        ),
    )
    base_url: str = Field(
        default="",
        description=(
            "OpenAI-compatible API base URL. Empty means use the OPENAI_BASE_URL env var "
            "or the SDK default (https://api.openai.com/v1). "
            "Example: http://localhost:4000 for a local LiteLLM proxy."
        ),
    )
    reasoning_effort: ReasoningEffort = "low"
    changelog_path: str = "CHANGELOG.md"
    branch: str = "main"
    # Populated by ``load()``; not parsed from disk.
    source_file: Path | None = None

    @model_validator(mode="after")
    def _check_install_template(self) -> "ProjectConfig":
        if (
            self.install_command_template is not None
            and "{version}" not in self.install_command_template
        ):
            raise ValueError(
                "install_command_template must contain the literal '{version}' placeholder"
            )
        return self


class ConfigError(Exception):
    """Raised when a consumer repo is missing required configuration."""


def _from_release_kit_toml(path: Path) -> ProjectConfig:
    """Load from a dedicated ``release-kit.toml`` file."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    cfg = data.get("release-kit", {})
    if not cfg:
        raise ConfigError(f"{path} has no [release-kit] top-level table")

    name = cfg.get("project_name")
    if not name:
        raise ConfigError(f"{path}: [release-kit].project_name is required")

    return ProjectConfig(
        project_name=name,
        project_description=cfg.get("project_description", ""),
        install_command_template=cfg.get("install_command_template"),
        voice_notes=cfg.get("voice_notes", ""),
        extra_instructions=cfg.get("extra_instructions", ""),
        model=cfg.get("model") or cfg.get("litellm_model", "gpt-4o-mini"),
        base_url=cfg.get("base_url", ""),
        reasoning_effort=cfg.get("reasoning_effort", "low"),
        changelog_path=cfg.get("changelog_path", "CHANGELOG.md"),
        branch=cfg.get("branch", "main"),
        source_file=path,
    )


def _from_pyproject(path: Path) -> ProjectConfig:
    """Load from ``[tool.release-kit]`` in pyproject.toml."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project", {})
    tool_cfg = data.get("tool", {}).get("release-kit", {})
    if not tool_cfg:
        raise ConfigError(f"{path} has no [tool.release-kit] table")

    name = tool_cfg.get("project_name") or project.get("name")
    if not name:
        raise ConfigError(
            f"{path}: project_name not set in [tool.release-kit] and no [project].name"
        )

    return ProjectConfig(
        project_name=name,
        project_description=tool_cfg.get("project_description") or project.get("description", ""),
        install_command_template=tool_cfg.get("install_command_template"),
        voice_notes=tool_cfg.get("voice_notes", ""),
        extra_instructions=tool_cfg.get("extra_instructions", ""),
        model=tool_cfg.get("model") or tool_cfg.get("litellm_model", "gpt-4o-mini"),
        base_url=tool_cfg.get("base_url", ""),
        reasoning_effort=tool_cfg.get("reasoning_effort", "low"),
        changelog_path=tool_cfg.get("changelog_path", "CHANGELOG.md"),
        branch=tool_cfg.get("branch", "main"),
        source_file=path,
    )


def load(repo_root: Path) -> ProjectConfig:
    """Load release-kit configuration for the given repo.

    Tries ``release-kit.toml`` first, then ``pyproject.toml``. Returns the
    first one that exists. Raises ConfigError if neither does.
    """
    release_kit_toml = repo_root / "release-kit.toml"
    if release_kit_toml.exists():
        return _from_release_kit_toml(release_kit_toml)

    pyproject = repo_root / "pyproject.toml"
    if pyproject.exists():
        return _from_pyproject(pyproject)

    raise ConfigError(
        f"no release-kit.toml or pyproject.toml at {repo_root}. "
        "Add a release-kit.toml with [release-kit] project_name = ... at minimum."
    )
