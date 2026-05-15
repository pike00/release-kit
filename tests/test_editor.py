from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from release_kit import editor
from release_kit.notes import ReleaseNotes


def test_serialize_round_trip() -> None:
    original = ReleaseNotes(title="v0.3.0 — adds X", body="### Added\n- X\n")
    rendered = editor._serialize(original, new_tag="v0.3.0", previous_tag="v0.2.0")
    parsed = editor._parse(rendered)
    assert parsed.title == "v0.3.0 — adds X"
    assert parsed.body.strip() == "### Added\n- X"


def test_parse_strips_comment_block() -> None:
    content = """\
v0.3.0 — clean

---

### Added
- thing

<!--
secret hidden notes
-->
"""
    parsed = editor._parse(content)
    assert parsed.title == "v0.3.0 — clean"
    assert "secret hidden notes" not in parsed.body
    assert "### Added" in parsed.body


def test_parse_handles_blank_lines_before_title() -> None:
    content = "\n\n\nv0.3.0 — late title\n\n---\n\n### Fixed\n- y\n"
    parsed = editor._parse(content)
    assert parsed.title == "v0.3.0 — late title"


def test_parse_missing_separator_raises() -> None:
    with pytest.raises(editor.EditorError, match="separator"):
        editor._parse("just a title\n\nno separator here\n")


def test_parse_empty_title_raises() -> None:
    with pytest.raises(editor.EditorError, match="title is empty"):
        editor._parse("\n\n   \n")


def test_parse_empty_body_raises() -> None:
    with pytest.raises(editor.EditorError, match="body is empty"):
        editor._parse("v0.3.0\n\n---\n\n\n")


# --- _resolve_editor ---

def test_resolve_editor_uses_visual(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VISUAL", "code --wait")
    assert editor._resolve_editor() == "code --wait"


def test_resolve_editor_uses_editor_when_no_visual(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setenv("EDITOR", "emacs")
    assert editor._resolve_editor() == "emacs"


def test_resolve_editor_falls_back_to_nano(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/nano" if name == "nano" else None)
    assert editor._resolve_editor() == "nano"


def test_resolve_editor_raises_when_none_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(editor.EditorError, match="no editor found"):
        editor._resolve_editor()


# --- review ---

def _make_notes() -> ReleaseNotes:
    return ReleaseNotes(title="v0.3.0 — adds X", body="### Added\n- X\n")


def test_review_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EDITOR", "true")  # `true` always exits 0

    edited_content = "v0.3.0 — edited\n\n---\n\n### Fixed\n- y\n"

    proc = MagicMock()
    proc.returncode = 0

    def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
        # Write edited content into the temp file that review() created.
        Path(cmd[1]).write_text(edited_content, encoding="utf-8")
        return proc

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = editor.review(_make_notes(), new_tag="v0.3.0", previous_tag="v0.2.0")
    assert result.title == "v0.3.0 — edited"
    assert "### Fixed" in result.body


def test_review_editor_nonzero_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EDITOR", "false")

    proc = MagicMock()
    proc.returncode = 1
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: proc)
    with pytest.raises(editor.EditorError, match="editor exited with status 1"):
        editor.review(_make_notes(), new_tag="v0.3.0", previous_tag=None)


def test_review_cleans_up_temp_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """Temp file must be deleted even after successful edit."""
    monkeypatch.setenv("EDITOR", "true")
    captured: list[Path] = []

    edited = "v0.3.0 — ok\n\n---\n\n### Added\n- thing\n"

    def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
        p = Path(cmd[1])
        captured.append(p)
        p.write_text(edited, encoding="utf-8")
        m = MagicMock()
        m.returncode = 0
        return m

    monkeypatch.setattr(subprocess, "run", fake_run)
    editor.review(_make_notes(), new_tag="v0.3.0", previous_tag="v0.2.0")
    assert captured and not captured[0].exists()
