"""API key bootstrap for the LLM endpoint.

Resolution order:
  1. ``$OPENAI_API_KEY`` (standard; read by the OpenAI SDK automatically)
  2. ``$LITELLM_MASTER_KEY`` (back-compat for LiteLLM proxy setups)
  3. Personal sops auto-decrypt (opt-in) — set ``RELEASE_KIT_HOMELAB_BOOTSTRAP=1``
     to enable; shells out to ``just secrets sopsx`` in ``$HOMELAB_REPO``
     (default ``~/Documents/Homelab``). Skipped unless the env var is set.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


class SecretError(Exception):
    """Raised when no API key could be resolved."""


def get_api_key() -> str:
    """Return the bearer token for the configured LLM endpoint.

    Tries OPENAI_API_KEY and LITELLM_MASTER_KEY first. If neither is set and
    RELEASE_KIT_HOMELAB_BOOTSTRAP=1 is not in the environment, raises
    SecretError with a clear message. The sops bootstrap is a personal
    escape hatch; it is off by default.
    """
    for var in ("OPENAI_API_KEY", "LITELLM_MASTER_KEY"):
        if key := os.environ.get(var):
            return key

    if not os.environ.get("RELEASE_KIT_HOMELAB_BOOTSTRAP"):
        raise SecretError(
            "No API key found. Set OPENAI_API_KEY=<your-key> "
            "(or LITELLM_MASTER_KEY for a LiteLLM proxy)."
        )

    homelab = Path(os.environ.get("HOMELAB_REPO", str(Path.home() / "Documents" / "Homelab")))
    justfile = homelab / "justfile"
    sops_file = homelab / "ai" / "litellm" / ".env.sops"

    if not justfile.exists() or not sops_file.exists():
        raise SecretError(
            "No API key found. Set OPENAI_API_KEY=<your-key> "
            "(or LITELLM_MASTER_KEY for a LiteLLM proxy)."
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

    raise SecretError(
        "LITELLM_MASTER_KEY not found in decrypted sops output. "
        "Set OPENAI_API_KEY=<your-key> directly."
    )

