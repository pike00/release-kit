"""`release-kit version` — built history + currently-in-production resolver.

History comes from `git tag -l --sort=-creatordate`, scoped to the repo's
release tag shape (cliff.toml's tag_pattern, defaulting to v-prefixed semver).

Production version comes from one of four sources, selected by
``prod_source`` in the project config:

* ``homelab`` — read ``IMAGE_TAG=`` from ``$HOME/Documents/Homelab/<prod_homelab_env>``.
  Authoritative for ares-deployed services. No network calls.
* ``pypi`` — query ``https://pypi.org/pypi/<name>/json``. Returns ``info.version``.
* ``ghcr`` — list image tags via the public GHCR registry API.
* ``none`` — history-only (default for un-deployed repos).

Resolvers are deliberately conservative: any failure prints a single
``unknown (<reason>)`` line and never raises out of ``cmd_version``.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import ProjectConfig


@dataclass(frozen=True)
class TagEntry:
    """One row in the built-versions table."""

    tag: str
    date: str       # ISO yyyy-mm-dd
    short_sha: str
    is_head: bool


@dataclass(frozen=True)
class ProdVersion:
    """Resolved production version, or ``unknown`` with a reason."""

    version: str | None
    source_label: str    # what was consulted, e.g. "apps/docket/.env IMAGE_TAG"
    reason: str = ""     # populated when version is None


def list_tags(repo_root: Path, *, limit: int = 10) -> list[TagEntry]:
    """Return the most recent ``limit`` tags, sorted by creator-date descending.

    Each entry carries date (yyyy-mm-dd), short SHA, and whether the tagged
    commit equals HEAD. Returns an empty list if the repo has no tags or git
    is unavailable.
    """
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root, capture_output=True, text=True, check=True,
        ).stdout.strip()
    except subprocess.CalledProcessError:
        return []

    fmt = "%(refname:short)%09%(creatordate:short)%09%(*objectname:short)%09%(*objectname)"
    try:
        result = subprocess.run(
            ["git", "tag", "-l", "--sort=-creatordate", f"--format={fmt}"],
            cwd=repo_root, capture_output=True, text=True, check=True,
        )
    except subprocess.CalledProcessError:
        return []

    out: list[TagEntry] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        tag, date, short_sha, full_sha = parts[0], parts[1], parts[2], parts[3]
        # Lightweight (non-annotated) tags leave *objectname empty; fall back to
        # the tag ref itself.
        if not short_sha:
            try:
                short_sha = subprocess.run(
                    ["git", "rev-parse", "--short", tag],
                    cwd=repo_root, capture_output=True, text=True, check=True,
                ).stdout.strip()
                full_sha = subprocess.run(
                    ["git", "rev-parse", tag],
                    cwd=repo_root, capture_output=True, text=True, check=True,
                ).stdout.strip()
            except subprocess.CalledProcessError:
                continue
        out.append(TagEntry(tag=tag, date=date, short_sha=short_sha, is_head=(full_sha == head)))
        if len(out) >= limit:
            break
    return out


def resolve_prod(cfg: ProjectConfig) -> ProdVersion:
    """Dispatch to the configured resolver. Never raises."""
    if cfg.prod_source == "none":
        return ProdVersion(version=None, source_label="<not configured>",
                           reason="prod_source = 'none'")
    if cfg.prod_source == "homelab":
        return _resolve_homelab(cfg)
    if cfg.prod_source == "pypi":
        return _resolve_pypi(cfg)
    if cfg.prod_source == "ghcr":
        return _resolve_ghcr(cfg)
    if cfg.prod_source == "pages":
        return ProdVersion(version=None, source_label="cloudflare pages",
                           reason="pages resolver not yet implemented")
    return ProdVersion(version=None, source_label="<unknown source>",
                       reason=f"unknown prod_source={cfg.prod_source!r}")


def _resolve_homelab(cfg: ProjectConfig) -> ProdVersion:
    rel = cfg.prod_homelab_env
    if not rel:
        return ProdVersion(version=None, source_label="homelab",
                           reason="prod_homelab_env is empty")
    home = os.environ.get("HOME") or str(Path.home())
    env_path = Path(home) / "Documents" / "Homelab" / rel
    label = f"~/Documents/Homelab/{rel} IMAGE_TAG"
    if not env_path.exists():
        return ProdVersion(version=None, source_label=label,
                           reason=f"file not found: {env_path}")
    try:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("IMAGE_TAG="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if not value:
                    return ProdVersion(version=None, source_label=label,
                                       reason="IMAGE_TAG is empty")
                return ProdVersion(version=value, source_label=label)
    except OSError as exc:
        return ProdVersion(version=None, source_label=label, reason=f"read error: {exc}")
    return ProdVersion(version=None, source_label=label,
                       reason="no IMAGE_TAG= line in file")


def _resolve_pypi(cfg: ProjectConfig) -> ProdVersion:
    name = cfg.prod_pypi_name or cfg.project_name
    url = f"https://pypi.org/pypi/{name}/json"
    label = f"pypi.org/project/{name}"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return ProdVersion(version=None, source_label=label,
                               reason="package not published")
        return ProdVersion(version=None, source_label=label, reason=f"HTTP {exc.code}")
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
        return ProdVersion(version=None, source_label=label, reason=str(exc))
    version = data.get("info", {}).get("version")
    if not version:
        return ProdVersion(version=None, source_label=label, reason="no info.version in payload")
    return ProdVersion(version=version, source_label=label)


def _resolve_ghcr(cfg: ProjectConfig) -> ProdVersion:
    image = cfg.prod_ghcr_image
    if not image:
        return ProdVersion(version=None, source_label="ghcr",
                           reason="prod_ghcr_image is empty")
    # GHCR's tag list requires a bearer token (anonymous for public packages).
    # The flow: GET ghcr.io/token?scope=repository:<image>:pull → token,
    # then GET /v2/<image>/tags/list → {"tags": [...]}. The list is
    # alphabetic, not chronological; we return the count and let the user
    # cross-reference with the history table.
    repo = image.removeprefix("ghcr.io/")
    label = f"ghcr.io/{repo}"
    token_url = f"https://ghcr.io/token?scope=repository:{repo}:pull"
    try:
        with urllib.request.urlopen(token_url, timeout=5) as response:
            token = json.loads(response.read().decode("utf-8")).get("token")
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
        return ProdVersion(version=None, source_label=label, reason=f"token fetch: {exc}")
    if not token:
        return ProdVersion(version=None, source_label=label, reason="no token returned")
    tags_url = f"https://ghcr.io/v2/{repo}/tags/list"
    request = urllib.request.Request(tags_url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            tags = json.loads(response.read().decode("utf-8")).get("tags") or []
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
        return ProdVersion(version=None, source_label=label, reason=f"tag list: {exc}")
    # Prefer the highest semver-shaped tag; fall back to the last entry.
    semver = [t for t in tags if t.startswith("v") and "." in t and "sha-" not in t]
    chosen = sorted(semver)[-1] if semver else (tags[-1] if tags else None)
    if not chosen:
        return ProdVersion(version=None, source_label=label, reason="no tags published")
    return ProdVersion(version=chosen, source_label=label)
