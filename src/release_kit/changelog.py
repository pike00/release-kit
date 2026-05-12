"""Keep-a-Changelog prepend logic.

We mutate CHANGELOG.md in place by inserting a new ``## [X.Y.Z] - YYYY-MM-DD``
section directly after the ``## [Unreleased]`` block (if present) or after the
top-level title. The body content is assumed to already be in Keep-a-Changelog
shape (``### Added``, ``### Changed``, …) — which is what the LLM prompt
produces.

If the file does not exist, we create it with a minimal Keep-a-Changelog
header and the new section.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

_HEADER = """\
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

"""

# Anchors we look for, in priority order:
#   1. "## [Unreleased]"           — Keep-a-Changelog default
#   2. The top-level "# " heading  — fall back to inserting after the title
#
# We anchor on lines starting with `## ` to match other section headings only
# when they're at the start of a line.
_UNRELEASED_RE = re.compile(r"^##\s*\[Unreleased\].*$", re.MULTILINE | re.IGNORECASE)
_TOP_TITLE_RE = re.compile(r"^#\s+\S.*$", re.MULTILINE)


def _strip_install_section(body: str) -> str:
    """Drop the trailing ``**Install**`` block.

    The LLM produces an Install heading + fenced bash block as the last thing
    in the GitHub release body. CHANGELOG.md doesn't want that — install
    instructions live in the README. Everything from the ``**Install**`` line
    to the end of the body is removed.
    """
    # Match the heading (bold-Markdown style as the prompt specifies). Allow
    # both `**Install**` and `## Install` just in case the model varies.
    # No trailing \b — `*` is not a word char so no boundary forms after `**`.
    pattern = re.compile(r"\n+(?:\*\*Install\*\*|##\s+Install).*\Z", re.DOTALL)
    return pattern.sub("", body).rstrip() + "\n"


def render_section(version: str, body: str, release_date: date | None = None) -> str:
    """Render the new ``## [X.Y.Z] - YYYY-MM-DD`` section as a string."""
    when = (release_date or date.today()).isoformat()
    cleaned = _strip_install_section(body).rstrip()
    return f"## [{version}] - {when}\n\n{cleaned}\n\n"


def prepend(path: Path, version: str, body: str, release_date: date | None = None) -> None:
    """Insert a new version section into the changelog at ``path``."""
    section = render_section(version, body, release_date)

    if not path.exists():
        path.write_text(_HEADER + section, encoding="utf-8")
        return

    existing = path.read_text(encoding="utf-8")

    # Refuse to add a duplicate version section.
    dup = re.search(rf"^##\s*\[{re.escape(version)}\]", existing, re.MULTILINE)
    if dup:
        raise ValueError(f"changelog already has a section for {version}")

    if m := _UNRELEASED_RE.search(existing):
        # Insert directly after the [Unreleased] heading line (keep it for
        # next time, with a blank line between it and the new section).
        end_of_line = existing.find("\n", m.end())
        if end_of_line == -1:
            end_of_line = len(existing)
        insert_at = end_of_line + 1
        new = existing[:insert_at] + "\n" + section + existing[insert_at:]
    elif m := _TOP_TITLE_RE.search(existing):
        # Insert after the first `# Title` line + the blank line that
        # typically follows. We insert two newlines before our section to
        # keep markdown spacing tidy.
        end_of_line = existing.find("\n", m.end())
        if end_of_line == -1:
            end_of_line = len(existing)
        insert_at = end_of_line + 1
        new = existing[:insert_at] + "\n" + section + existing[insert_at:]
    else:
        # No recognizable header at all — prepend the canonical header.
        new = _HEADER + section + existing

    path.write_text(new, encoding="utf-8")
