from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from release_kit import secrets


def test_get_api_key_from_openai_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    assert secrets.get_api_key() == "sk-test-openai"


def test_get_api_key_prefers_openai_over_litellm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "lk-litellm")
    assert secrets.get_api_key() == "sk-openai"


def test_get_api_key_from_litellm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("LITELLM_MASTER_KEY", "lk-test-litellm")
    assert secrets.get_api_key() == "lk-test-litellm"


def test_get_api_key_no_homelab_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("HOMELAB_REPO", str(tmp_path / "nonexistent"))
    with pytest.raises(secrets.SecretError, match="No API key found"):
        secrets.get_api_key()


def test_get_api_key_sops_file_missing_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("HOMELAB_REPO", str(tmp_path))
    # justfile exists but no sops file
    (tmp_path / "justfile").write_text("", encoding="utf-8")
    with pytest.raises(secrets.SecretError, match="No API key found"):
        secrets.get_api_key()


def test_get_api_key_sops_subprocess_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("RELEASE_KIT_HOMELAB_BOOTSTRAP", "1")
    monkeypatch.setenv("HOMELAB_REPO", str(tmp_path))
    (tmp_path / "justfile").write_text("", encoding="utf-8")
    sops_dir = tmp_path / "ai" / "litellm"
    sops_dir.mkdir(parents=True)
    (sops_dir / ".env.sops").write_text("encrypted", encoding="utf-8")

    def fake_run(*args: object, **kwargs: object) -> None:
        raise subprocess.CalledProcessError(1, "just")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(secrets.SecretError, match="sops decryption failed"):
        secrets.get_api_key()


def test_get_api_key_sops_times_out(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("RELEASE_KIT_HOMELAB_BOOTSTRAP", "1")
    monkeypatch.setenv("HOMELAB_REPO", str(tmp_path))
    (tmp_path / "justfile").write_text("", encoding="utf-8")
    sops_dir = tmp_path / "ai" / "litellm"
    sops_dir.mkdir(parents=True)
    (sops_dir / ".env.sops").write_text("encrypted", encoding="utf-8")

    def fake_run(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired("just", 30)

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(secrets.SecretError, match="sops decryption failed"):
        secrets.get_api_key()


def test_get_api_key_sops_key_not_in_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("RELEASE_KIT_HOMELAB_BOOTSTRAP", "1")
    monkeypatch.setenv("HOMELAB_REPO", str(tmp_path))
    (tmp_path / "justfile").write_text("", encoding="utf-8")
    sops_dir = tmp_path / "ai" / "litellm"
    sops_dir.mkdir(parents=True)
    (sops_dir / ".env.sops").write_text("encrypted", encoding="utf-8")

    result = MagicMock()
    result.stdout = "SOME_OTHER_KEY=value\n"
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: result)
    with pytest.raises(secrets.SecretError, match="LITELLM_MASTER_KEY not found"):
        secrets.get_api_key()


def test_get_api_key_sops_success(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("RELEASE_KIT_HOMELAB_BOOTSTRAP", "1")
    monkeypatch.setenv("HOMELAB_REPO", str(tmp_path))
    (tmp_path / "justfile").write_text("", encoding="utf-8")
    sops_dir = tmp_path / "ai" / "litellm"
    sops_dir.mkdir(parents=True)
    (sops_dir / ".env.sops").write_text("encrypted", encoding="utf-8")

    result = MagicMock()
    result.stdout = "SOME_KEY=foo\nLITELLM_MASTER_KEY=sk-from-sops\nOTHER=bar\n"
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: result)
    assert secrets.get_api_key() == "sk-from-sops"
