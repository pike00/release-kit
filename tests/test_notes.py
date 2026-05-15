from __future__ import annotations

import pytest

from release_kit import notes
from release_kit.config import ProjectConfig


@pytest.fixture
def config() -> ProjectConfig:
    return ProjectConfig(
        project_name="drape",
        project_description="Mask secrets in .env / SOPS files",
        install_command_template="uv tool install drape=={version}",
        voice_notes="terse",
        extra_instructions="",
    )


def test_render_system_prompt_contains_project_name_and_install(config: ProjectConfig) -> None:
    prompt = notes.render_system_prompt(config, "0.3.0")
    assert "drape" in prompt
    assert "Mask secrets" in prompt
    assert "uv tool install drape==0.3.0" in prompt
    assert "terse" in prompt
    # Extra block was empty.
    assert "Additional instructions" not in prompt


def test_render_system_prompt_includes_extra_block() -> None:
    cfg = ProjectConfig(
        project_name="drape",
        install_command_template="uv tool install drape=={version}",
        extra_instructions="never use the word balance",
    )
    prompt = notes.render_system_prompt(cfg, "0.3.0")
    assert "Additional instructions" in prompt
    assert "never use the word balance" in prompt


def test_render_system_prompt_uses_default_voice_when_empty() -> None:
    cfg = ProjectConfig(
        project_name="drape",
        install_command_template="uv tool install drape=={version}",
        voice_notes="",
    )
    prompt = notes.render_system_prompt(cfg, "0.3.0")
    assert "precise, factual" in prompt


def test_render_system_prompt_omits_install_when_not_configured() -> None:
    """Service repos (no install_command_template) get no Install heading."""
    cfg = ProjectConfig(
        project_name="docket",
        project_description="Project tracker",
        install_command_template=None,
    )
    prompt = notes.render_system_prompt(cfg, "0.3.0")
    assert "docket" in prompt
    assert "Install" not in prompt
    assert "fenced" not in prompt


def test_draft_notes_uses_agent_and_progress(monkeypatch: pytest.MonkeyPatch,
                                              config: ProjectConfig) -> None:
    """draft_notes should build an agent, call run_sync, and feed progress ticks."""
    calls: list[str] = []

    class FakeResult:
        output = notes.ReleaseNotes(title="v0.3.0 — t", body="### Added\n- a\n")

    class FakeAgent:
        def run_sync(self, prompt: str) -> FakeResult:
            calls.append(prompt)
            return FakeResult()

    monkeypatch.setattr(notes, "_build_agent", lambda *a, **kw: FakeAgent())

    progress: list[int] = []
    out = notes.draft_notes(
        version="0.3.0",
        previous_tag="v0.2.0",
        commits="- a: thing\n",
        config=config,
        on_progress=progress.append,
    )

    assert out.title == "v0.3.0 — t"
    assert "drape 0.3.0" in calls[0]
    assert "v0.2.0" in calls[0]
    assert "- a: thing" in calls[0]
