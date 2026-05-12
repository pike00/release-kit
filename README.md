# release-kit

Personal release manager. Cuts releases from the current git repo: preflight,
LLM-drafted notes via the homelab LiteLLM proxy (pydantic-ai), `$EDITOR`
review, tag, push, `gh release create`, optional CHANGELOG.md prepend.

## Install

```bash
uv tool install ~/projects/release-kit
```

Requires Python 3.14+ (uv installs automatically).

## Per-project config

Add a `[tool.release-kit]` block to the consumer repo's `pyproject.toml`:

```toml
[tool.release-kit]
# Required: the install command shown in the release notes' "Install" block.
install_command_template = "uv tool install drape=={version}"

# Optional — defaults pulled from [project] if absent.
project_name = "drape"
project_description = "Mask secrets in .env / SOPS / YAML / JSON / TOML files for safe LLM inspection"

# Optional voice / tone notes appended to the system prompt.
voice_notes = "precise, factual, no marketing language, no emoji, no exclamation points"

# Optional freeform instructions appended after the body rules.
extra_instructions = """
Always mention the security-advisory format used in CHANGELOG.md when a fix
addresses a CVE-like issue.
"""

# Optional model overrides.
litellm_model = "deepseek-v4-pro-cloud"
reasoning_effort = "low"           # low | medium | high

# Set to "" to skip CHANGELOG management.
changelog_path = "CHANGELOG.md"
```

## Environment

```
LITELLM_URL          # default: http://127.0.0.1:4000
LITELLM_MODEL        # overrides [tool.release-kit].litellm_model when set
LITELLM_MASTER_KEY   # bearer token; if unset, auto-decrypted from
                     # $HOMELAB_REPO/ai/litellm/.env.sops via `just secrets`
HOMELAB_REPO         # default: ~/Documents/Homelab
```

## CLI

```
release-kit cut {patch|minor|major}      # full flow
release-kit notes --since <tag>          # just draft notes, print JSON
release-kit changelog prepend ...        # standalone changelog update
```

## What it does

`release-kit cut patch` in a consumer repo:

1. Preflight: on `main`, clean tree, in sync with `origin/main`, required CLIs present.
2. Compute next version by bumping the latest semver tag.
3. Collect `git log --no-merges` since the last tag.
4. Draft `{title, body}` via pydantic-ai → LiteLLM proxy.
5. Open `$EDITOR` for review.
6. Optionally prepend a new section to `CHANGELOG.md` (Keep-a-Changelog format).
7. Create + push the annotated tag.
8. `gh release create` with the edited body.
