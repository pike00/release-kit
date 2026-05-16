# release-kit

[![CI](https://github.com/pike00/release-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/pike00/release-kit/actions/workflows/ci.yml)

Opinionated release CLI for solo-developer git repos. Cuts a release from the
current repo: preflight, mechanical `CHANGELOG.md` update via
[`git-cliff`](https://git-cliff.org/), LLM-drafted GH release narrative via
any OpenAI-compatible endpoint, `$EDITOR` review, commit, tag, push,
`gh release create`.

**Provider support:** the LLM call uses the OpenAI-compatible API exclusively.
To use Anthropic, Google, or other providers, route them through a
[LiteLLM proxy](https://docs.litellm.ai/docs/proxy/quick_start) and point
`base_url` at it.

The two surfaces serve different readers:
- **`CHANGELOG.md`** — mechanical, commits → grouped sections per `cliff.toml`,
  lives in the repo for anyone browsing the source.
- **GH release body** — editorial, written from the same commit range, lives
  on the GitHub release page for anyone watching the project.

## Install

```bash
uv tool install git+https://github.com/pike00/release-kit
```

Requires Python 3.14+ (uv installs it automatically).

## Per-project config

Config can live in either of two files (release-kit.toml wins if both exist):

**Option 1 — `release-kit.toml` at repo root** (recommended; works for any repo, Python or not):

```toml
[release-kit]
project_name = "docket"
project_description = "Project task tracker"
branch = "master"

# Optional — omit for services/tools that aren't externally installable.
# When present, must contain the literal "{version}" placeholder; the release
# notes will include an Install heading + fenced bash block.
# install_command_template = "uv tool install docket=={version}"

# Optional voice / tone notes appended to the system prompt.
voice_notes = "precise, factual, no marketing language, no emoji, no exclamation points"

# Optional freeform instructions appended after the body rules.
# extra_instructions = "..."

# Model and endpoint. Defaults: gpt-4o-mini against OPENAI_BASE_URL (or
# https://api.openai.com/v1 if not set). Must be an OpenAI-compatible model
# string. To use Anthropic/Google/etc., route via a LiteLLM proxy and set
# base_url + the provider's model name (e.g. "anthropic/claude-sonnet-4-5").
model = "gpt-4o-mini"
# base_url = "http://localhost:4000"  # LiteLLM proxy or any OpenAI-compatible endpoint

# OpenAI reasoning models only (o1, o3, o4-mini, deepseek-r1, …).
# Silently ignored for standard chat models and non-OpenAI providers.
reasoning_effort = "low"           # low | medium | high

# Set to "" to skip CHANGELOG management.
changelog_path = "CHANGELOG.md"
```

**Option 2 — `[tool.release-kit]` in `pyproject.toml`** (Python repos):

```toml
[tool.release-kit]
install_command_template = "uv tool install mypackage=={version}"
# project_name / project_description fall back to [project].name / .description
voice_notes = "..."
model = "gpt-4o-mini"              # OpenAI-compatible; use LiteLLM proxy for other providers
reasoning_effort = "low"           # reasoning models only; ignored otherwise
changelog_path = "CHANGELOG.md"
branch = "main"
```

### `release-kit doctor`

Run inside any consumer repo to verify setup without mutating state:

```
release-kit doctor — repo readiness check

  repo root:       /home/you/projects/docket
  config file:     /home/you/projects/docket/release-kit.toml
  project_name:    docket
  branch:          master
  model:           gpt-4o-mini
  base_url:        <SDK default — https://api.openai.com/v1>
  changelog_path:  CHANGELOG.md
  install command: <none — Install section will be omitted>
  cliff.toml:      /home/you/projects/docket/cliff.toml

  CLI availability:
    ✓ git, gh, git-cliff (via uvx), uvx

✓ release-kit setup looks good.
```

## Environment

```
OPENAI_API_KEY       # bearer token for the LLM endpoint (required)
OPENAI_BASE_URL      # API base URL; default: https://api.openai.com/v1
                     # set to http://localhost:4000 for a local LiteLLM proxy
OPENAI_MODEL         # overrides [release-kit].model when set

LITELLM_MASTER_KEY   # back-compat alias for OPENAI_API_KEY (still honoured)

RELEASE_KIT_TEMPLATES_DIR   # directory containing a custom cliff.toml;
                             # falls back to the bundled default when unset
```

`OPENAI_API_KEY` is also read automatically by pydantic-ai / the OpenAI SDK,
so standard OpenAI tooling that sets it will just work.

## CLI

```
release-kit release {patch|minor|major}       # full flow
release-kit draft --since <tag>              # draft notes only, save JSON
release-kit release --notes-file <file>      # release using pre-drafted notes
release-kit doctor                           # verify config + tools (non-mutating)
release-kit changelog prepend ...            # standalone changelog update (legacy)

# Two-step workflow (draft → review → release):
release-kit draft --since v0.1.0 > notes.json
release-kit release patch --notes-file notes.json
```

## What it does

`release-kit release patch` in a consumer repo:

1. Preflight: on `main` (or `master`), clean tree, in sync with `origin`, required CLIs present.
2. Compute next version by bumping the latest semver tag.
3. Collect `git log --no-merges` since the last tag.
4. Draft `{title, body}` via pydantic-ai against the configured OpenAI-compatible endpoint.
5. Open `$EDITOR` for review.
6. Update `CHANGELOG.md` by shelling out to `git-cliff --tag <new-tag> --unreleased --prepend CHANGELOG.md`. The mechanical, commit-derived section is prepended under `[Unreleased]`. Uses a repo-local `cliff.toml` if present, otherwise falls back to the bundled default.
7. Commit `CHANGELOG.md` (and `pyproject.toml` / `uv.lock` if also dirty) as `chore(release): vX.Y.Z`, then push.
8. Create the annotated tag and push it.
9. `gh release create` with the edited body.

If the consumer repo has no `cliff.toml`, the bundled default is used automatically — no setup needed.

## cliff.toml

`release-kit` bundles a default `cliff.toml` that produces
[Keep-a-Changelog](https://keepachangelog.com/en/1.1.0/)-shaped output with
permissive commit parsing (no strict conventional-commits required). It is used
automatically when no `cliff.toml` is found in the repo root.

To use a custom config, drop a `cliff.toml` in your repo root — it takes
precedence over the bundled default:

```bash
cd ~/projects/<repo>
uvx git-cliff@latest --output CHANGELOG.md   # backfill from full history
```

Or point at a shared directory with `RELEASE_KIT_TEMPLATES_DIR=/path/to/dir`
(the directory must contain `cliff.toml`).

`build`, `deploy`, and `ship` live in each consumer's main justfile because
they vary per repo (image name, Dockerfile path, deploy target).
