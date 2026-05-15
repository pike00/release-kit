from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from release_kit import changelog


def test_render_section_strips_install_block() -> None:
    body = (
        "### Fixed\n"
        "- A bug.\n"
        "\n"
        "**Install**\n"
        "\n"
        "```bash\n"
        "uv tool install drape==0.3.0\n"
        "```\n"
    )
    section = changelog.render_section("0.3.0", body, release_date=date(2026, 5, 11))
    assert section.startswith("## [0.3.0] - 2026-05-11\n")
    assert "### Fixed" in section
    assert "- A bug." in section
    assert "**Install**" not in section
    assert "uv tool install" not in section


def test_render_section_strips_install_heading_variant() -> None:
    body = "### Added\n- Thing.\n\n## Install\n\n```bash\nfoo\n```\n"
    section = changelog.render_section("0.3.0", body, release_date=date(2026, 5, 11))
    assert "Install" not in section
    assert "### Added" in section


def test_prepend_creates_file_with_header(tmp_path: Path) -> None:
    path = tmp_path / "CHANGELOG.md"
    body = "### Added\n- Initial release.\n"
    changelog.prepend(path, "0.1.0", body, release_date=date(2026, 1, 1))

    content = path.read_text(encoding="utf-8")
    assert content.startswith("# Changelog")
    assert "Keep a Changelog" in content
    assert "## [Unreleased]" in content
    assert "## [0.1.0] - 2026-01-01" in content
    assert "### Added" in content


def test_prepend_inserts_after_unreleased(tmp_path: Path) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text("""\
# Changelog

## [Unreleased]

## [0.1.0] - 2026-01-01

### Added
- Initial release.
""", encoding="utf-8")

    changelog.prepend(path, "0.2.0", "### Fixed\n- Bug.\n", release_date=date(2026, 2, 2))
    content = path.read_text(encoding="utf-8")

    # New section appears between Unreleased and 0.1.0.
    unreleased_idx = content.index("## [Unreleased]")
    new_idx = content.index("## [0.2.0]")
    old_idx = content.index("## [0.1.0]")
    assert unreleased_idx < new_idx < old_idx


def test_prepend_inserts_after_title_when_no_unreleased(tmp_path: Path) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text("# My Changes\n\nSome blurb.\n\n## [0.1.0] - 2026-01-01\n\n### Added\n- x\n",
                    encoding="utf-8")

    changelog.prepend(path, "0.2.0", "### Fixed\n- y\n", release_date=date(2026, 2, 2))
    content = path.read_text(encoding="utf-8")

    title_idx = content.index("# My Changes")
    new_idx = content.index("## [0.2.0]")
    old_idx = content.index("## [0.1.0]")
    assert title_idx < new_idx < old_idx


def test_prepend_refuses_duplicate_version(tmp_path: Path) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text("# Changelog\n\n## [0.1.0] - 2026-01-01\n\n### Added\n- x\n",
                    encoding="utf-8")
    with pytest.raises(ValueError, match="0.1.0"):
        changelog.prepend(path, "0.1.0", "### Fixed\n- y\n")


def test_prepend_unreleased_heading_at_eof_no_newline(tmp_path: Path) -> None:
    """[Unreleased] line with no trailing newline — covers the len(existing) branch."""
    path = tmp_path / "CHANGELOG.md"
    # Deliberately omit trailing newline after [Unreleased]
    path.write_bytes(b"# Changelog\n\n## [Unreleased]")
    changelog.prepend(path, "0.1.0", "### Added\n- x\n", release_date=date(2026, 1, 1))
    content = path.read_text(encoding="utf-8")
    assert "## [0.1.0]" in content


def test_prepend_title_at_eof_no_newline(tmp_path: Path) -> None:
    """Top-level title with no trailing newline — covers the len(existing) branch."""
    path = tmp_path / "CHANGELOG.md"
    path.write_bytes(b"# Changelog")
    changelog.prepend(path, "0.1.0", "### Added\n- x\n", release_date=date(2026, 1, 1))
    content = path.read_text(encoding="utf-8")
    assert "## [0.1.0]" in content


def test_prepend_handles_file_without_header(tmp_path: Path) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text("just random text\n", encoding="utf-8")
    changelog.prepend(path, "0.1.0", "### Added\n- x\n", release_date=date(2026, 1, 1))
    content = path.read_text(encoding="utf-8")
    # Canonical header prepended.
    assert content.startswith("# Changelog")
    assert "## [0.1.0] - 2026-01-01" in content
    # Original content preserved.
    assert "just random text" in content
