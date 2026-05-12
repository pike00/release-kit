set shell := ["bash", "-cu"]

default:
    @just --list

test:
    uv run pytest

check:
    uv run ruff check .
    uv run mypy src/release_kit

fmt:
    uv run ruff check --fix .
    uv run ruff format .

# Install (or reinstall) the CLI as a uv tool
install:
    uv tool install --reinstall .

# Local dev shell
dev:
    uv sync
