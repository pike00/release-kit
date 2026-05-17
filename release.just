# Shared release recipes — imported by per-repo justfiles.
#
# Provides the parts that ARE the same across every repo:
#   - `release LEVEL`  — release-kit cut (preflight, git-cliff CHANGELOG.md,
#                        LLM notes, editor review, tag, push, GH release)
#   - `changelog-*`    — preview / backfill CHANGELOG.md via git-cliff
#   - `notes-dry-run`  — render LLM notes against current HEAD without committing
#
# `build` and `deploy` are NOT included here because they vary per repo:
# different images, different Dockerfiles, different deploy targets, sometimes
# multiple images per repo, sometimes PyPI instead of GHCR. Each repo defines
# those in its own justfile, but the shape stays consistent (see the other
# repos for reference).
#
# Usage: copy this file into the repo and add `import 'release.just'` to the
# main justfile.

# Cut a new release: bump LEVEL (patch|minor|major), update CHANGELOG.md via
# git-cliff, draft GH release notes via LLM, review in $EDITOR, tag, push,
# create GH release. Extra flags are forwarded to release-kit (e.g. --yes,
# --no-changelog).
release level *args:
    @release-kit release {{level}} {{args}}

# Alias for `release`.
tag level *args:
    @release-kit release {{level}} {{args}}

# Regenerate CHANGELOG.md from scratch from git history. Destructive — overwrites
# the existing file. Use after authoring `cliff.toml` for the first time.
changelog-backfill:
    uvx git-cliff@latest --output CHANGELOG.md
    @echo "✓ CHANGELOG.md regenerated from full git history"

# Preview the unreleased changelog section without writing anything.
changelog-preview:
    uvx git-cliff@latest --unreleased

# Draft release notes for HEAD vs last tag without making any changes. Prints
# {title, body} JSON to stdout. Useful for prompt iteration.
notes-dry-run:
    @release-kit draft

# Save a draft to release-notes.json for later use with `release-from-draft`.
notes-draft:
    @release-kit draft --output release-notes.json

# Cut a release using a pre-saved draft (release-notes.json). Skips the LLM call.
# Run `notes-draft` first, then optionally edit release-notes.json, then run this.
release-from-draft level *args:
    @release-kit release {{level}} --notes-file release-notes.json {{args}}

# Show built versions (git tag history) and the currently-in-production version.
# Production is resolved per `prod_source` in release-kit.toml — set to
# `homelab` (reads IMAGE_TAG from a compose .env), `pypi`, `ghcr`, or `none`.
version *args:
    @release-kit version {{args}}
