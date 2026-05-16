"""LLM-drafted release notes via pydantic-ai against an OpenAI-compatible endpoint."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.providers.openai import OpenAIProvider

from . import secrets
from .config import ProjectConfig

# Library-owned skeleton. Per-project hooks (project_name, description,
# voice_notes, install_command_template, extra_instructions) are
# interpolated by render_system_prompt. The output framing instructions
# that the old script had ("Output: ONLY the JSON object...") are gone —
# pydantic-ai's output_type enforces the schema.
_SYSTEM_PROMPT_TEMPLATE = """\
You are an experienced open-source maintainer writing GitHub release notes
for the package "{project_name}"{description_clause}. Audience: developers
and operators running it locally or in CI.

Voice: {voice_notes}

Title rules:
  - Format exactly: "vX.Y.Z — <what users notice>"
  - No more than 80 characters total
  - No trailing punctuation
  - Summarize the most important user-visible change, not the bump kind

Body rules (GitHub-flavored markdown):
  - Group bullets under "### Added", "### Changed", "### Fixed",
    "### Removed", "### Security", "### Deprecated". Include ONLY
    sections that apply.
  - Each bullet describes user-visible impact, not commit mechanics. If
    several commits implement one feature, collapse them into a single
    bullet. Skip mechanical commits (deps bumps, lockfile churn, internal
    refactors, CI tweaks) unless they materially affect users.
  - For breaking changes, prefix the bullet with **Breaking:** and include
    a brief migration note inline.
  - Reference user-visible function / CLI flag names in `code` formatting.
  - Do not invent features that are not supported by the commit log.
{install_block}{extra_block}"""

_INSTALL_BLOCK_TEMPLATE = """\
  - End the body with an "**Install**" heading followed by a single fenced
    bash block:
        {install_command}
"""

_DEFAULT_VOICE = "precise, factual, no marketing language, no emoji, no exclamation points"

_EXTRA_INSTRUCTIONS_LIMIT = 4096


class ReleaseNotes(BaseModel):
    """Schema enforced by pydantic-ai for the model output."""

    title: str = Field(
        description=(
            'Release title: "vX.Y.Z — <user-visible summary>", '
            "≤80 chars, no trailing punctuation"
        )
    )
    body: str = Field(
        description=(
            "GitHub-flavored markdown release body, grouped under "
            "### Added / ### Changed / ### Fixed / ### Removed / "
            "### Security / ### Deprecated, ending with **Install** and a "
            "fenced bash block"
        )
    )


def render_system_prompt(config: ProjectConfig, version: str) -> str:
    """Build the system prompt by interpolating per-project fields."""
    desc = config.project_description.strip()
    description_clause = f" — {desc}" if desc else ""
    voice = config.voice_notes.strip() or _DEFAULT_VOICE
    extra = config.extra_instructions.strip()
    if len(extra) > _EXTRA_INSTRUCTIONS_LIMIT:
        raise ValueError(
            f"extra_instructions exceeds {_EXTRA_INSTRUCTIONS_LIMIT} characters "
            f"({len(extra)}); truncate before calling release-kit"
        )
    extra_block = f"\n\nAdditional instructions:\n{extra}\n" if extra else ""

    if config.install_command_template:
        install_block = _INSTALL_BLOCK_TEMPLATE.format(
            install_command=config.install_command_template.format(version=version)
        )
    else:
        install_block = ""

    return _SYSTEM_PROMPT_TEMPLATE.format(
        project_name=config.project_name,
        description_clause=description_clause,
        voice_notes=voice,
        install_block=install_block,
        extra_block=extra_block,
    )


def _resolve_base_url(config: ProjectConfig) -> str | None:
    """Return the resolved API base URL, or None to use the SDK default."""
    raw: str | None = config.base_url or None
    if raw is None:
        for var in ("OPENAI_BASE_URL", "LITELLM_URL"):
            if val := os.environ.get(var):
                raw = val
                break
    if raw is None:
        return None
    raw = raw.rstrip("/")
    if not raw.endswith("/v1"):
        raw = f"{raw}/v1"
    return raw


def _build_agent(config: ProjectConfig, system_prompt: str) -> Agent[None, ReleaseNotes]:
    base_url = _resolve_base_url(config)
    model_name = os.environ.get("OPENAI_MODEL") or config.model
    api_key = secrets.get_api_key()

    model = OpenAIChatModel(
        model_name,
        provider=OpenAIProvider(base_url=base_url, api_key=api_key),
    )
    return Agent(
        model,
        instructions=system_prompt,
        output_type=ReleaseNotes,
        model_settings=OpenAIChatModelSettings(
            max_tokens=4096,
            temperature=0.3,
            openai_reasoning_effort=config.reasoning_effort,
        ),
        retries=2,
    )


def draft_notes(
    *,
    version: str,
    previous_tag: str | None,
    commits: str,
    config: ProjectConfig,
    on_progress: Callable[[int], None] | None = None,
) -> ReleaseNotes:
    """Draft release notes via the configured LLM.

    ``on_progress`` (if provided) is called every 5 seconds with the elapsed
    wall-clock seconds while the model is thinking. It runs on a background
    thread; do not mutate shared state from it without synchronization.
    """
    system_prompt = render_system_prompt(config, version)
    agent = _build_agent(config, system_prompt)

    user_prompt = (
        f"Draft release notes for {config.project_name} {version}.\n\n"
        f"Commits since {previous_tag or '<root commit>'}:\n\n"
        f"{commits}\n"
    )

    stop = threading.Event()
    ticker_thread: threading.Thread | None = None
    if on_progress is not None:
        def _tick() -> None:
            start = time.monotonic()
            while not stop.wait(5.0):
                on_progress(int(time.monotonic() - start))

        ticker_thread = threading.Thread(target=_tick, daemon=True)
        ticker_thread.start()

    try:
        result = agent.run_sync(user_prompt)
    finally:
        stop.set()
        if ticker_thread is not None:
            ticker_thread.join(timeout=1.0)

    return result.output
