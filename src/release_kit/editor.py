"""$EDITOR review flow: round-trip {title, body} through a markdown file."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .notes import ReleaseNotes


class EditorError(Exception):
    """Raised when the editor flow can't proceed."""


def _resolve_editor() -> str:
    for env in ("VISUAL", "EDITOR"):
        if v := os.environ.get(env):
            return v
    for candidate in ("nano", "vim", "vi"):
        if shutil.which(candidate):
            return candidate
    raise EditorError("no editor found; set $EDITOR or install nano/vim/vi")


def _serialize(notes: ReleaseNotes, *, new_tag: str, previous_tag: str | None) -> str:
    """Render the file the user will edit."""
    return (
        f"{notes.title}\n"
        f"\n"
        f"---\n"
        f"\n"
        f"{notes.body}\n"
        f"\n"
        f"<!--\n"
        f"The first non-empty line above is the release TITLE.\n"
        f"Everything after the '---' separator is the BODY (markdown).\n"
        f"Edit freely, save, and quit. HTML comment blocks are stripped.\n"
        f"Tag: {new_tag}    Commits: {previous_tag or '<root>'}..HEAD\n"
        f"-->\n"
    )


def _parse(content: str) -> ReleaseNotes:
    """Recover {title, body} after the user has edited the file."""
    # Strip HTML comment blocks.
    no_comments_lines: list[str] = []
    in_comment = False
    for line in content.splitlines():
        if "<!--" in line:
            in_comment = True
        if not in_comment:
            no_comments_lines.append(line)
        if "-->" in line:
            in_comment = False
    cleaned = "\n".join(no_comments_lines)

    # First non-empty line is the title.
    lines = cleaned.splitlines()
    idx = 0
    while idx < len(lines) and not lines[idx].strip():
        idx += 1
    if idx >= len(lines):
        raise EditorError("title is empty after edit")
    title = lines[idx].strip()
    idx += 1

    # Find the first '---' separator and take everything after as body.
    sep_idx: int | None = None
    for i in range(idx, len(lines)):
        if lines[i].strip() == "---":
            sep_idx = i
            break
    if sep_idx is None:
        raise EditorError("missing '---' separator between title and body")

    body_lines = lines[sep_idx + 1 :]
    # Trim leading and trailing blank lines.
    while body_lines and not body_lines[0].strip():
        body_lines.pop(0)
    while body_lines and not body_lines[-1].strip():
        body_lines.pop()
    body = "\n".join(body_lines)

    if not body:
        raise EditorError("body is empty after edit")

    return ReleaseNotes(title=title, body=body)


def review(
    notes: ReleaseNotes,
    *,
    new_tag: str,
    previous_tag: str | None,
) -> ReleaseNotes:
    """Open the user's editor on the rendered notes; return the edited result."""
    editor = _resolve_editor()
    with tempfile.NamedTemporaryFile(
        prefix="release-notes-", suffix=".md", mode="w", encoding="utf-8", delete=False
    ) as tmp:
        tmp.write(_serialize(notes, new_tag=new_tag, previous_tag=previous_tag))
        tmp_path = Path(tmp.name)

    try:
        proc = subprocess.run([editor, str(tmp_path)], check=False)
        if proc.returncode != 0:
            raise EditorError(f"editor exited with status {proc.returncode}")
        return _parse(tmp_path.read_text(encoding="utf-8"))
    finally:
        tmp_path.unlink(missing_ok=True)
