from __future__ import annotations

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
