"""Typer CLI: ``release-kit cut`` / ``release-kit notes`` / ``release-kit changelog prepend``."""

from __future__ import annotations

import importlib.resources
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from . import changelog, cliff, config, editor, git, github, notes

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Release manager: preflight → LLM-drafted notes → review → tag → push → GitHub release.",
)
changelog_app = typer.Typer(no_args_is_help=True, help="Standalone CHANGELOG.md operations.")
app.add_typer(changelog_app, name="changelog")


def _progress_to_stderr(elapsed: int) -> None:
    sys.stderr.write(f"\r    elapsed: {elapsed}s…  ")
    sys.stderr.flush()


def _err(msg: str) -> None:
    typer.echo(f"error: {msg}", err=True)


@app.command("release")
def cmd_release(
    level: Annotated[str, typer.Argument(help="patch | minor | major")],
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip the final confirm prompt")] = False,
    no_changelog: Annotated[
        bool, typer.Option("--no-changelog", help="Skip CHANGELOG.md update")
    ] = False,
    notes_file: Annotated[
        Path | None,
        typer.Option("--notes-file", help="Load pre-drafted notes JSON (from `release-kit draft --output`); skips LLM call"),
    ] = None,
) -> None:
    """Run the full release flow: preflight → LLM notes → review → tag → push → GH release."""
    if level not in {"patch", "minor", "major"}:
        _err(f"unknown bump level {level!r}; expected patch | minor | major")
        raise typer.Exit(2)

    try:
        root = git.repo_root()
    except git.GitError as exc:
        _err(str(exc)); raise typer.Exit(1)

    try:
        cfg = config.load(root)
    except config.ConfigError as exc:
        _err(str(exc)); raise typer.Exit(1)

    try:
        git.preflight(root, required_cli=["gh", "git"], branch=cfg.branch)
        plan = git.plan_bump(root, level)  # type: ignore[arg-type]
        commits = git.collect_commits(root, plan.log_range)
    except git.GitError as exc:
        _err(str(exc)); raise typer.Exit(1)

    typer.echo(f"==> Bumping {plan.current} → {plan.new} ({level})")
    typer.echo(f"==> {git.commit_count(commits)} commits since {plan.previous_tag or '<root>'}")

    if notes_file is not None:
        try:
            raw = json.loads(notes_file.read_text(encoding="utf-8"))
            drafted = notes.ReleaseNotes.model_validate(raw)
        except Exception as exc:  # noqa: BLE001
            _err(f"failed to load notes file {notes_file}: {exc}")
            raise typer.Exit(1)
        typer.echo(f"==> Loaded notes from {notes_file} (skipping LLM call).")
    else:
        model = cfg.model
        typer.echo(
            f"==> Drafting notes via {model} (pydantic-ai)…\n"
            f"    Reasoning models can take 30–60s."
        )
        try:
            drafted = notes.draft_notes(
                version=plan.new,
                previous_tag=plan.previous_tag,
                commits=commits,
                config=cfg,
                on_progress=_progress_to_stderr,
            )
        except Exception as exc:  # noqa: BLE001 — surface any model/transport error
            sys.stderr.write("\n")
            _err(f"LLM call failed: {exc}")
            raise typer.Exit(1)
        sys.stderr.write("\n")

    try:
        final = editor.review(drafted, new_tag=plan.new_tag, previous_tag=plan.previous_tag)
    except editor.EditorError as exc:
        _err(str(exc)); raise typer.Exit(1)

    typer.echo("\n===== TITLE =====")
    typer.echo(final.title)
    typer.echo("\n===== BODY =====")
    typer.echo(final.body)
    typer.echo("=================\n")

    if not yes:
        if not typer.confirm(f"Publish {plan.new_tag} with these notes?", default=False):
            typer.echo("aborted")
            raise typer.Exit(1)

    # CHANGELOG.md — generated mechanically from git history via git-cliff.
    # This is separate from the LLM-drafted release body (which becomes the
    # GitHub release page). git-cliff reads commits between the previous tag
    # and HEAD, groups them per cliff.toml, and prepends the section. We
    # update BEFORE tagging so the change is part of the source tree at the
    # moment of the tag; the consumer commits it themselves.
    if not no_changelog and cfg.changelog_path:
        try:
            updated = cliff.update_changelog(
                root, version=plan.new_tag, path=root / cfg.changelog_path
            )
            typer.echo(
                f"==> Updated {updated.relative_to(root)} via git-cliff "
                "(commit it after the release)."
            )
        except cliff.CliffError as exc:
            typer.echo(f"==> Skipping changelog update: {exc}")

    try:
        if git.commit_release_changes(root, plan.new_tag):
            typer.echo(f"==> Committed CHANGELOG + pushed (chore(release): {plan.new_tag}).")
        git.create_and_push_tag(root, plan.new_tag, message=final.title)
    except git.GitError as exc:
        _err(str(exc)); raise typer.Exit(1)

    try:
        github.create_release(
            repo_root=root,
            tag=plan.new_tag,
            title=final.title,
            body=final.body,
            target=cfg.branch,
            verify_tag=False,
        )
    except github.GitHubError as exc:
        _err(str(exc)); raise typer.Exit(1)

    typer.echo(f"==> Done. Tag {plan.new_tag} pushed and release created.")


@app.command("draft")
def cmd_draft(
    since: Annotated[str, typer.Option("--since", help="Previous tag (defaults to last_tag)")] = "",
    version: Annotated[str, typer.Option("--version", help="Version label, e.g. 0.3.0")] = "",
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Save draft JSON to this file instead of stdout"),
    ] = None,
) -> None:
    """Draft LLM release notes for HEAD vs last tag; print or save ``{title, body}`` JSON.

    Pass the saved file to ``release-kit release --notes-file`` to skip the LLM
    call when cutting the actual release.
    """
    try:
        root = git.repo_root()
        cfg = config.load(root)
    except (git.GitError, config.ConfigError) as exc:
        _err(str(exc)); raise typer.Exit(1)

    previous = since or git.last_tag(root)
    log_range = f"{previous}..HEAD" if previous else "HEAD"
    try:
        commits = git.collect_commits(root, log_range)
    except git.GitError as exc:
        _err(str(exc)); raise typer.Exit(1)

    if not version:
        # Default: bump patch from the previous tag, just for prompting.
        plan = git.plan_bump(root, "patch")
        version = plan.new

    try:
        drafted = notes.draft_notes(
            version=version, previous_tag=previous, commits=commits,
            config=cfg, on_progress=_progress_to_stderr,
        )
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write("\n")
        _err(f"LLM call failed: {exc}")
        raise typer.Exit(1)
    sys.stderr.write("\n")

    payload = json.dumps(drafted.model_dump(), indent=2) + "\n"
    if output is not None:
        output.write_text(payload, encoding="utf-8")
        typer.echo(f"==> Draft saved to {output}")
    else:
        sys.stdout.write(payload)


@changelog_app.command("prepend")
def cmd_changelog_prepend(
    version: Annotated[str, typer.Option("--version", help="Version, e.g. 0.3.0")],
    body_file: Annotated[Path, typer.Option("--body-file", help="Markdown body of the section")],
    path: Annotated[Path, typer.Option("--path", help="Changelog file")] = Path("CHANGELOG.md"),
    when: Annotated[str, typer.Option("--date", help="Override release date (YYYY-MM-DD)")] = "",
) -> None:
    """Insert a new version section at the top of CHANGELOG.md."""
    body = body_file.read_text(encoding="utf-8")
    release_date = date.fromisoformat(when) if when else None
    try:
        changelog.prepend(path, version, body, release_date)
    except ValueError as exc:
        _err(str(exc)); raise typer.Exit(1)
    typer.echo(f"==> Prepended {version} to {path}")


def _init_config(root: Path, *, force: bool, wrote: list, skipped: list) -> None:
    """Inject release-kit config into the best available manifest, or create release-kit.toml."""
    from . import config as _config

    # If config is already loadable (and not --force), skip.
    if not force:
        try:
            _config.load(root)
            skipped.append("config (already present)")
            return
        except _config.ConfigError:
            pass

    project_name = _infer_project_name(root)

    # Prefer injecting into an existing manifest over creating a new file.
    pyproject = root / "pyproject.toml"
    cargo = root / "Cargo.toml"
    pkg_json = root / "package.json"

    rk_toml = root / "release-kit.toml"

    if pyproject.exists():
        try:
            _inject_into_pyproject(pyproject, project_name)
            wrote.append("pyproject.toml ([tool.release-kit] added)")
            if rk_toml.exists():
                rk_toml.unlink()
                wrote.append("release-kit.toml (removed — pyproject.toml now takes precedence)")
        except Exception as exc:  # noqa: BLE001
            _err(f"could not inject into pyproject.toml: {exc} — falling back to release-kit.toml")
            _write_release_kit_toml(rk_toml, project_name)
            wrote.append("release-kit.toml")
    elif cargo.exists():
        try:
            _inject_into_cargo(cargo, project_name)
            wrote.append("Cargo.toml ([package.metadata.release-kit] added)")
            if rk_toml.exists():
                rk_toml.unlink()
                wrote.append("release-kit.toml (removed — Cargo.toml now takes precedence)")
        except Exception as exc:  # noqa: BLE001
            _err(f"could not inject into Cargo.toml: {exc} — falling back to release-kit.toml")
            _write_release_kit_toml(rk_toml, project_name)
            wrote.append("release-kit.toml")
    elif pkg_json.exists():
        _inject_into_package_json(pkg_json, project_name)
        wrote.append('package.json ("release-kit" key added)')
    else:
        _write_release_kit_toml(root / "release-kit.toml", project_name)
        wrote.append("release-kit.toml")


def _infer_project_name(repo_root: Path) -> str:
    """Guess project name from git remote URL or directory name."""
    try:
        result = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        if result.returncode == 0:
            url = result.stdout.strip().rstrip("/")
            name = url.split("/")[-1]
            if name.endswith(".git"):
                name = name[:-4]
            if name:
                return name
    except Exception:  # noqa: BLE001
        pass
    return repo_root.name


def _bundled(filename: str) -> str:
    ref = importlib.resources.files("release_kit").joinpath("templates").joinpath(filename)
    return Path(str(ref)).read_text(encoding="utf-8")


def _rk_config_block(project_name: str) -> dict:
    return {
        "project_name": project_name,
        "branch": "main",
        # Commented-out keys are omitted here and noted in the output message.
    }


def _inject_into_pyproject(path: Path, project_name: str) -> None:
    import tomlkit
    doc = tomlkit.loads(path.read_text(encoding="utf-8"))
    tool = doc.get("tool")
    if tool is None:
        tool = tomlkit.table()
        doc.add("tool", tool)
    rk = tomlkit.table()
    rk.add("project_name", project_name)
    rk.add("branch", "main")
    tool["release-kit"] = rk
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")


def _inject_into_cargo(path: Path, project_name: str) -> None:
    import tomlkit
    doc = tomlkit.loads(path.read_text(encoding="utf-8"))
    pkg = doc.get("package")
    if pkg is None:
        raise ValueError("Cargo.toml has no [package] table — is this a workspace root?")
    meta = pkg.get("metadata")
    if meta is None:
        meta = tomlkit.table()
        pkg.add("metadata", meta)
    rk = tomlkit.table()
    rk.add("project_name", project_name)
    rk.add("branch", "main")
    meta["release-kit"] = rk
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")


def _inject_into_package_json(path: Path, project_name: str) -> None:
    import json as _json
    data = _json.loads(path.read_text(encoding="utf-8"))
    data["release-kit"] = {"project_name": project_name, "branch": "main"}
    path.write_text(_json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _write_release_kit_toml(path: Path, project_name: str) -> None:
    path.write_text(
        f'[release-kit]\nproject_name = "{project_name}"\nbranch = "main"\n'
        f'# model = "gpt-4o-mini"\n'
        f'# base_url = ""\n'
        f'# changelog_path = "CHANGELOG.md"\n'
        f'# install_command_template = "uv tool install {project_name}={{{{version}}}}"\n',
        encoding="utf-8",
    )


@app.command("init")
def cmd_init(
    force: Annotated[bool, typer.Option("--force", "-f", help="Overwrite existing files")] = False,
) -> None:
    """Scaffold release-kit files in the current repo.

    Writes ``cliff.toml`` and ``release.just`` from bundled templates, injects
    release-kit config into the repo's existing manifest (pyproject.toml,
    Cargo.toml, or package.json) or creates ``release-kit.toml`` as a fallback,
    and ensures the ``justfile`` imports ``release.just``.

    Safe to re-run — skips files that already exist unless ``--force`` is passed.
    """
    try:
        root = git.repo_root()
    except git.GitError as exc:
        _err(str(exc)); raise typer.Exit(1)

    wrote: list[str] = []
    skipped: list[str] = []

    for filename in ("cliff.toml", "release.just"):
        dest = root / filename
        if dest.exists() and not force:
            skipped.append(filename)
            continue
        dest.write_text(_bundled(filename), encoding="utf-8")
        wrote.append(filename)

    # Inject config into the best available manifest.
    _init_config(root, force=force, wrote=wrote, skipped=skipped)

    # Ensure justfile imports release.just.
    justfile = root / "justfile"
    import_line = "import 'release.just'"
    if justfile.exists():
        content = justfile.read_text(encoding="utf-8")
        if import_line in content:
            skipped.append("justfile (import already present)")
        else:
            # Prepend the import so it's the first line.
            justfile.write_text(import_line + "\n\n" + content, encoding="utf-8")
            wrote.append("justfile (added import)")
    else:
        justfile.write_text(
            f"{import_line}\n\n"
            "# Add repo-specific recipes below.\n"
            "# build tag:\n"
            "#     docker build -t ghcr.io/you/my-app:{{tag}} .\n"
            "#\n"
            "# deploy tag:\n"
            "#     ssh ares 'just -d ~/apps/my-app deploy {{tag}}'\n",
            encoding="utf-8",
        )
        wrote.append("justfile")

    for f in wrote:
        typer.echo(f"  ✓ wrote     {f}")
    for f in skipped:
        typer.echo(f"  - skipped   {f}  (already exists; use --force to overwrite)")

    if not wrote:
        typer.echo("\nNothing to do.")
        return

    typer.echo("\nNext steps:")
    typer.echo("  1. Set OPENAI_API_KEY (or configure base_url in release-kit.toml for a local proxy)")
    typer.echo("  2. release-kit doctor")


@app.command("doctor")
def cmd_doctor() -> None:
    """Smoke-test the current repo's release-kit setup. Non-mutating.

    Reports config source, branch, model, install command (if any), the
    cliff.toml location, and whether required CLIs are available. Exits 0
    if everything is wired up; non-zero with a clear message otherwise.
    """
    import shutil  # local import, doctor is a rare path

    from . import cliff

    typer.echo("release-kit doctor — repo readiness check\n")

    try:
        root = git.repo_root()
    except git.GitError as exc:
        _err(str(exc)); raise typer.Exit(1)
    typer.echo(f"  repo root:       {root}")

    try:
        cfg = config.load(root)
    except config.ConfigError as exc:
        _err(f"config: {exc}")
        raise typer.Exit(1)
    typer.echo(f"  config file:     {cfg.source_file or '<unknown>'}")
    typer.echo(f"  project_name:    {cfg.project_name}")
    typer.echo(f"  branch:          {cfg.branch}")
    typer.echo(f"  model:           {cfg.model}")
    base_url_display = (
        cfg.base_url
        or os.environ.get("OPENAI_BASE_URL")
        or os.environ.get("LITELLM_URL")
        or "<SDK default — https://api.openai.com/v1>"
    )
    typer.echo(f"  base_url:        {base_url_display}")
    typer.echo(f"  changelog_path:  {cfg.changelog_path}")
    typer.echo(
        f"  install command: "
        f"{cfg.install_command_template or '<none — Install section will be omitted>'}"
    )

    try:
        cliff_cfg = cliff.resolve_config(root)
        typer.echo(f"  cliff.toml:      {cliff_cfg}")
    except cliff.CliffError as exc:
        _err(f"cliff: {exc}")
        raise typer.Exit(1)

    typer.echo("\n  CLI availability:")
    issues = 0
    for tool in ("git", "gh", "git-cliff", "uvx"):
        path = shutil.which(tool)
        if path:
            typer.echo(f"    ✓ {tool:<10} {path}")
        elif tool in ("git-cliff",) and shutil.which("uvx"):
            typer.echo(f"    ✓ {tool:<10} (via uvx git-cliff@latest)")
        elif tool == "uvx":
            # uvx is only required as a git-cliff fallback; skip the warning
            # if a real git-cliff is on PATH.
            if not shutil.which("git-cliff"):
                typer.echo(f"    ✗ {tool:<10} not on PATH (and no git-cliff either)")
                issues += 1
        else:
            typer.echo(f"    ✗ {tool:<10} not on PATH")
            issues += 1

    if issues:
        typer.echo(f"\n✗ {issues} missing tool(s).", err=True)
        raise typer.Exit(1)
    typer.echo("\n✓ release-kit setup looks good.")


if __name__ == "__main__":
    app()
