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

Config can live in either of two files (release-kit.toml wins if both exist):

**Option 1 — `release-kit.toml` at repo root** (recommended; works for any repo, Python or not):

```toml
[release-kit]
project_name = "docket"
project_description = "Project task tracker for the homelab"
branch = "master"

# Optional — omit for self-hosted services that aren't externally installable.
# When present, must contain the literal "{version}" placeholder; the release
# notes will include an Install heading + fenced bash block.
# install_command_template = "uv tool install drape=={version}"

# Optional voice / tone notes appended to the system prompt.
voice_notes = "precise, factual, no marketing language, no emoji, no exclamation points"

# Optional freeform instructions appended after the body rules.
# extra_instructions = "..."

# Optional model overrides.
litellm_model = "deepseek-v4-pro-cloud"
reasoning_effort = "low"           # low | medium | high

# Set to "" to skip CHANGELOG management.
changelog_path = "CHANGELOG.md"
```

**Option 2 — `[tool.release-kit]` in `pyproject.toml`** (Python repos):

```toml
[tool.release-kit]
install_command_template = "uv tool install drape=={version}"
# project_name / project_description fall back to [project].name / .description
voice_notes = "..."
litellm_model = "deepseek-v4-pro-cloud"
reasoning_effort = "low"
changelog_path = "CHANGELOG.md"
branch = "main"
```

### `release-kit doctor`

Run inside any consumer repo to verify setup without mutating state:

```
release-kit doctor — repo readiness check

  repo root:       /home/will/projects/docket
  config file:     /home/will/projects/docket/release-kit.toml
  project_name:    docket
  branch:          master
  litellm_model:   deepseek-v4-pro-cloud
  changelog_path:  CHANGELOG.md
  install command: <none — Install section will be omitted>
  cliff.toml:      /home/will/projects/docket/cliff.toml

  CLI availability:
    ✓ git, gh, git-cliff (via uvx), uvx

✓ release-kit setup looks good.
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
release-kit doctor                       # verify config + tools (non-mutating)
release-kit changelog prepend ...        # standalone changelog update (legacy)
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

## Shared just + cliff templates

Two shared files live in `/home/will/projects/_templates/`:

- `release.just` — `release`/`release-yes`/`changelog-backfill`/`changelog-preview`/`notes-dry-run` recipes
- `cliff.toml` — `git-cliff` config used to generate `CHANGELOG.md`

Each consumer repo symlinks them in:

```bash
cd ~/projects/<repo>
ln -s ../_templates/cliff.toml cliff.toml
ln -s ../_templates/release.just release.just
```

The consumer's `justfile` then does `import 'release.just'` (just follows the symlink). git-cliff also follows the symlink for `cliff.toml`.

If a symlink is missing (e.g. fresh clone on another machine), `release-kit` falls back to `~/projects/_templates/cliff.toml` directly via `--config`. Override the templates dir with `RELEASE_KIT_TEMPLATES_DIR=/path`.

`build`, `deploy`, and `ship` live in each consumer's main justfile because they vary per repo (image name, Dockerfile path, deploy target).
