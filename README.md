# release-kit

Personal release manager. Cuts releases from the current git repo: preflight,
mechanical `CHANGELOG.md` update via [`git-cliff`](https://git-cliff.org/),
LLM-drafted GH release narrative via the homelab LiteLLM proxy (pydantic-ai),
`$EDITOR` review, commit, tag, push, `gh release create`.

The two surfaces serve different readers:
- **`CHANGELOG.md`** — mechanical, commits → grouped sections per `cliff.toml`,
  lives in the repo for anyone browsing the source.
- **GH release body** — editorial, written from the same commit range, lives
  on the GitHub release page for anyone watching the project.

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

# Release branch — preflight enforces "currently on this branch" and the
# GH release is targeted at it. Default "main".
branch = "main"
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

1. Preflight: on `main` (or `master`), clean tree, in sync with `origin`, required CLIs present.
2. Compute next version by bumping the latest semver tag.
3. Collect `git log --no-merges` since the last tag.
4. Draft `{title, body}` via pydantic-ai → LiteLLM proxy.
5. Open `$EDITOR` for review.
6. Update `CHANGELOG.md` by shelling out to `git-cliff --tag <new-tag> --unreleased --prepend CHANGELOG.md`. The mechanical, commit-derived section is prepended under `[Unreleased]`. Requires the consumer repo to ship a `cliff.toml` (template at `/home/will/projects/_templates/cliff.toml`).
7. Commit `CHANGELOG.md` (and `pyproject.toml` / `uv.lock` if also dirty) as `chore(release): vX.Y.Z`, then push.
8. Create the annotated tag and push it.
9. `gh release create` with the edited body.

If the consumer repo has no `cliff.toml`, the CHANGELOG step prints a hint and is skipped — the rest of the flow still works.

## Shared just template

Consumers typically import the shared recipe set at `/home/will/projects/_templates/release.just`:

```just
# In the consumer's main justfile:
import 'release.just'
```

The shared file provides `release LEVEL`, `release-yes LEVEL`, `changelog-backfill`, `changelog-preview`, and `notes-dry-run`. `publish` and `bump` live in each consumer's justfile because they vary per repo (image name, Dockerfile path, deploy target).
