---
title: Lang-specific dev.just scaffolding
status: active
repos: [release-kit]
started: 2026-05-15
last_updated: 2026-05-15
next_step: Design the --lang flag API and template set, decide whether dev.just is a separate file or merged into the scaffolded justfile
---

# Lang-specific dev.just scaffolding

## Goal
Ship one or more `dev.just` templates (python, node, go, bare) via `release-kit init --lang <lang>`. Each contains standard `test`/`check`/`fmt`/`dev` recipes for that language. Repos import both `release.just` and `dev.just` in their local `justfile`. Goal: make `release-kit init` the single command to set up a complete just-based workflow for any new repo.

## Tasks
- [ ] Design `--lang` flag API (python | node | go | bare | auto-detect?)
- [ ] Write python dev.just template (uv run pytest, ruff check, ruff format, mypy, uv sync)
- [ ] Write node dev.just template (npm test / vitest, eslint, prettier, npm install)
- [ ] Write go dev.just template (go test ./..., go vet, gofmt, go mod tidy)
- [ ] Write bare dev.just template (commented stubs only)
- [ ] Add templates to src/release_kit/templates/
- [ ] Update init command to accept --lang, write dev.just, and import it in justfile
- [ ] Update doctor to verify dev.just import if lang is set
- [ ] Add tests for init --lang variants
- [ ] Update README with lang flag docs

## Session Log

### 2026-05-15
- Idea surfaced during conversation about expanding release.just beyond release commands
- Decision: keep release.just stable/shared; lang-specific dev recipes belong in a separate dev.just to avoid imposing Python tooling on Go repos etc.
- Scaffolded this project to track the work

## Notes

### 2026-05-15
- **Decisions:** Separate file (dev.just) rather than merged into release.just — release.just ships unchanged to all repos, dev.just is opt-in per language
- **Gotchas:** `release.just` is intentionally language-agnostic; mixing in `uv run pytest` would break non-Python adopters
- **Issues:** Need to decide whether `--lang` is explicit-only or if `init` can auto-detect (pyproject.toml → python, go.mod → go, package.json → node)
- **Accomplished:** Idea captured; project scaffolded
