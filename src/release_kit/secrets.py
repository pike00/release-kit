"""LITELLM_MASTER_KEY bootstrap.

Order of resolution:
  1. ``$LITELLM_MASTER_KEY`` if set in env.
  2. Shell out to ``just secrets sopsx ai/litellm/.env.sops -d`` in
     ``$HOMELAB_REPO`` (default ``~/Documents/Homelab``) and grep for the key.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


class SecretError(Exception):
    """Raised when the LiteLLM key can't be resolved."""


def get_litellm_key() -> str:
    """Return the bearer token for the LiteLLM proxy."""
    if key := os.environ.get("LITELLM_MASTER_KEY"):
        return key

    homelab = Path(os.environ.get("HOMELAB_REPO", str(Path.home() / "Documents" / "Homelab")))
    justfile = homelab / "justfile"
    sops_file = homelab / "ai" / "litellm" / ".env.sops"

    if not justfile.exists() or not sops_file.exists():
        raise SecretError(
            "LITELLM_MASTER_KEY not in env and could not bootstrap from sops. "
            f"Expected {sops_file} (set HOMELAB_REPO to override)."
        )

    try:
        result = subprocess.run(
            ["just", "secrets", "sopsx", "ai/litellm/.env.sops", "-d"],
            cwd=homelab,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise SecretError(f"sops decryption failed: {exc}") from exc

    for line in result.stdout.splitlines():
        if line.startswith("LITELLM_MASTER_KEY="):
            return line.split("=", 1)[1].strip()

    raise SecretError("LITELLM_MASTER_KEY not found in decrypted sops output")
