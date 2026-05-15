from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from release_kit import github


def _fake_run(returncode: int, stderr: str = "") -> MagicMock:
    result = MagicMock()
    result.returncode = returncode
    result.stderr = stderr
    return result


def test_create_release_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: _fake_run(0))
    # Should not raise.
    github.create_release(
        repo_root=tmp_path,
        tag="v0.3.0",
        title="v0.3.0 — adds X",
        body="### Added\n- X\n",
    )


def test_create_release_failure_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **kw: _fake_run(1, "gh: unauthorized")
    )
    with pytest.raises(github.GitHubError, match="gh release create failed"):
        github.create_release(
            repo_root=tmp_path,
            tag="v0.3.0",
            title="v0.3.0 — adds X",
            body="### Added\n- X\n",
        )


def test_create_release_cleans_up_notes_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Temp notes file must be removed even on success."""
    import subprocess
    captured_path: list[Path] = []

    original_run = subprocess.run

    def spy_run(cmd: list[str], **kwargs: object) -> MagicMock:
        # Capture the --notes-file path from the gh command.
        for i, arg in enumerate(cmd):
            if arg == "--notes-file" and i + 1 < len(cmd):
                captured_path.append(Path(cmd[i + 1]))
        return _fake_run(0)

    monkeypatch.setattr(subprocess, "run", spy_run)
    github.create_release(
        repo_root=tmp_path,
        tag="v0.3.0",
        title="v0.3.0 — adds X",
        body="body text",
    )
    assert captured_path, "notes-file path not captured"
    assert not captured_path[0].exists(), "temp notes file was not cleaned up"


def test_create_release_cleans_up_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Temp notes file must be removed even when gh fails."""
    import subprocess
    captured_path: list[Path] = []

    def spy_run(cmd: list[str], **kwargs: object) -> MagicMock:
        for i, arg in enumerate(cmd):
            if arg == "--notes-file" and i + 1 < len(cmd):
                captured_path.append(Path(cmd[i + 1]))
        return _fake_run(1, "error")

    monkeypatch.setattr(subprocess, "run", spy_run)
    with pytest.raises(github.GitHubError):
        github.create_release(
            repo_root=tmp_path,
            tag="v0.3.0",
            title="t",
            body="b",
        )
    assert captured_path
    assert not captured_path[0].exists()


def test_create_release_verify_tag_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """verify_tag=False passes --verify-tag=false to gh."""
    import subprocess
    captured_cmd: list[list[str]] = []

    def spy_run(cmd: list[str], **kwargs: object) -> MagicMock:
        captured_cmd.append(cmd)
        return _fake_run(0)

    monkeypatch.setattr(subprocess, "run", spy_run)
    github.create_release(
        repo_root=tmp_path,
        tag="v0.3.0",
        title="t",
        body="b",
        verify_tag=False,
    )
    assert any("--verify-tag=false" in arg for arg in captured_cmd[0])
