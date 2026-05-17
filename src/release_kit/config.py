"""Per-project configuration loader.

Search order (first match wins):
  1. ``<repo_root>/release-kit.toml``          — ``[release-kit]`` table
  2. ``<repo_root>/pyproject.toml``             — ``[tool.release-kit]`` table
  3. ``<repo_root>/Cargo.toml``                 — ``[package.metadata.release-kit]`` table
  4. ``<repo_root>/package.json``               — ``"release-kit"`` top-level key

``release-kit.toml`` is the universal fallback for repos without a recognised
manifest (Go, shell scripts, bare Docker services, etc.) and takes precedence
when multiple manifests are present.

``install_command_template`` is optional. When absent, the LLM is instructed
not to emit an Install section — appropriate for self-hosted services that
deploy via ``just deploy`` rather than installation by external users.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr, model_validator

ReasoningEffort = Literal["low", "medium", "high"]
ProdSource = Literal["homelab", "pypi", "ghcr", "pages", "none"]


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

    # Production-version resolution for `release-kit version`. Used to answer
    # "what tag is currently deployed?" for the running app.
    prod_source: ProdSource = Field(
        default="none",
        description=(
            "Resolver for the currently-in-production version. "
            "`homelab` reads IMAGE_TAG from a compose .env file under $HOME/Documents/Homelab/. "
            "`pypi` queries pypi.org for the latest published version. "
            "`ghcr` lists GHCR tags (latest by date). "
            "`pages` is reserved for Cloudflare Pages (not yet wired). "
            "`none` reports history only."
        ),
    )
    prod_homelab_env: str = Field(
        default="",
        description=(
            "Path under $HOME/Documents/Homelab/ to a compose .env file with "
            "IMAGE_TAG=<tag>. Required when prod_source = 'homelab'. "
            'Example: "apps/docket/.env".'
        ),
    )
    prod_pypi_name: str = Field(
        default="",
        description=(
            "PyPI package name. Defaults to project_name when prod_source = 'pypi'."
        ),
    )
    prod_ghcr_image: str = Field(
        default="",
        description=(
            'GHCR image path, e.g. "ghcr.io/pike00/docket-api". '
            "Required when prod_source = 'ghcr'."
        ),
    )

    # Not part of the config schema — populated by load() after construction.
    _source_file: Path | None = PrivateAttr(default=None)

    @property
    def source_file(self) -> Path | None:
        return self._source_file

    @model_validator(mode="after")
    def _check_install_template(self) -> "ProjectConfig":
        if (
            self.install_command_template is not None
            and not re.search(r"(?<!\{)\{version\}(?!\})", self.install_command_template)
        ):
            raise ValueError(
                "install_command_template must contain the literal '{version}' placeholder"
            )
        return self


class ConfigError(Exception):
    """Raised when a consumer repo is missing required configuration."""


def _build(cfg: dict, *, name: str, description: str, source_file: Path) -> ProjectConfig:
    """Construct a ProjectConfig from a flat cfg dict plus caller-resolved name/description."""
    obj = ProjectConfig(
        project_name=name,
        project_description=cfg.get("project_description") or description,
        install_command_template=cfg.get("install_command_template"),
        voice_notes=cfg.get("voice_notes", ""),
        extra_instructions=cfg.get("extra_instructions", ""),
        model=cfg.get("model", "gpt-4o-mini"),
        base_url=cfg.get("base_url", ""),
        reasoning_effort=cfg.get("reasoning_effort", "low"),
        changelog_path=cfg.get("changelog_path", "CHANGELOG.md"),
        branch=cfg.get("branch", "main"),
        prod_source=cfg.get("prod_source", "none"),
        prod_homelab_env=cfg.get("prod_homelab_env", ""),
        prod_pypi_name=cfg.get("prod_pypi_name", ""),
        prod_ghcr_image=cfg.get("prod_ghcr_image", ""),
    )
    obj._source_file = source_file
    return obj


def _from_release_kit_toml(path: Path) -> ProjectConfig:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    cfg = data.get("release-kit", {})
    if not cfg:
        raise ConfigError(f"{path} has no [release-kit] top-level table")
    name = cfg.get("project_name")
    if not name:
        raise ConfigError(f"{path}: [release-kit].project_name is required")
    return _build(cfg, name=name, description="", source_file=path)


def _from_pyproject(path: Path) -> ProjectConfig:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project", {})
    cfg = data.get("tool", {}).get("release-kit", {})
    if not cfg:
        raise ConfigError(f"{path} has no [tool.release-kit] table")
    name = cfg.get("project_name") or project.get("name")
    if not name:
        raise ConfigError(
            f"{path}: project_name not set in [tool.release-kit] and no [project].name"
        )
    return _build(cfg, name=name, description=project.get("description", ""), source_file=path)


def _from_cargo_toml(path: Path) -> ProjectConfig:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    cfg = data.get("package", {}).get("metadata", {}).get("release-kit", {})
    if not cfg:
        raise ConfigError(f"{path} has no [package.metadata.release-kit] table")
    name = cfg.get("project_name") or data.get("package", {}).get("name")
    if not name:
        raise ConfigError(
            f"{path}: project_name not set in [package.metadata.release-kit] and no [package].name"
        )
    description = data.get("package", {}).get("description", "")
    return _build(cfg, name=name, description=description, source_file=path)


def _from_package_json(path: Path) -> ProjectConfig:
    data = json.loads(path.read_text(encoding="utf-8"))
    cfg = data.get("release-kit", {})
    if not cfg:
        raise ConfigError(f"{path} has no \"release-kit\" key")
    name = cfg.get("project_name") or data.get("name")
    if not name:
        raise ConfigError(
            f"{path}: project_name not set in release-kit config and no top-level name"
        )
    description = data.get("description", "")
    return _build(cfg, name=name, description=description, source_file=path)


def load(repo_root: Path) -> ProjectConfig:
    """Load release-kit configuration, trying manifests in priority order.

    1. release-kit.toml  → [release-kit]
    2. pyproject.toml    → [tool.release-kit]
    3. Cargo.toml        → [package.metadata.release-kit]
    4. package.json      → "release-kit" key
    """
    candidates = [
        (repo_root / "release-kit.toml", _from_release_kit_toml),
        (repo_root / "pyproject.toml",   _from_pyproject),
        (repo_root / "Cargo.toml",        _from_cargo_toml),
        (repo_root / "package.json",      _from_package_json),
    ]
    for path, loader in candidates:
        if path.exists():
            return loader(path)

    raise ConfigError(
        f"no release-kit config found at {repo_root}. "
        "Run `release-kit init` to scaffold one, or add a [release-kit] table to "
        "release-kit.toml, [tool.release-kit] to pyproject.toml, "
        "[package.metadata.release-kit] to Cargo.toml, or a \"release-kit\" key to package.json."
    )
