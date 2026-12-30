# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The git worktree one phase or issue runs in, apart from the main checkout.

The stages of a run work in the worktree, so the main checkout keeps its branch
and its files. Run state stays in the main checkout: the configured data folders
that git does not put in a worktree are linked into it. ``open`` prints the
checkout the run works in, ``path`` the one it works in now, and ``close`` why
the worktree stays, or nothing once it is gone.
"""

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from args import _bootstrap as _bootstrap  # noqa: F401 - register the package

from args import conventions, legacy, worktree_record
from args.atomic_file import LockRefused, append_inside, replace_text
from args.config.loader import ConfigError as SettingsError
from args.gitsync.git import (
    ConfigError,
    git,
    git_read,
    git_toplevel,
    integration_branch,
)
from args.phases.group import ReservationGroupError, declared_group_members

WORKTREES = ".args-worktrees"
NO_WORKTREE = (
    "no worktree is used: the run state is committed in the main checkout itself, "
    "and a worktree cannot do that without writing on the base branch"
)


def _run(repo: Path, *args: str) -> str:
    rc, out, err = git(repo, *args)
    if rc != 0:
        reason = (err.splitlines() or [f"exit {rc}"])[-1]
        raise ConfigError(f"git {args[0]} failed: {reason}")
    return out


def worktree_path(home: Path, number: int, kind: str) -> Path:
    """The worktree one run uses. A group shares one, as it shares one branch."""
    if kind == "phase":
        document = conventions.resolve_phase_file(home, number)
        members = declared_group_members(document, number) if document else None
        number = min(map(int, members)) if members else number
    name = f"{kind}-{number:06d}"
    # A worktree that v0.1.0 made stays where it is: run state holds its path.
    old = home / legacy.WORKTREES / name
    return old if worktree_record.read_record(old) else home / WORKTREES / name


def _run_state_checkout(home: Path, number: int, kind: str) -> Path | None:
    """The checkout that owns one run's state.

    Stricter than gitsync's ``runstate_repo``, which answers with the board when
    the run folder cannot be named: a file input needs the run's own file."""
    if configured := conventions.runstate_repo(home):
        return configured
    find = conventions.resolve_issue_file
    if kind == "phase":
        find = conventions.resolve_phase_file
    work_file = find(home, number) or "phase-000000.md"
    run_dir = conventions.phase_run_dir(home, number, work_file)
    return git_toplevel(run_dir) or conventions.board_repo(home)


def _exclude_file(home: Path) -> Path:
    """The repository's local exclude file, refused when it or its folder is a link."""
    # Not --git-path: git may resolve a link there, and it would pass for a file.
    path = home / _run(home, "rev-parse", "--git-common-dir") / "info" / "exclude"
    for name in (path.parent, path):
        if name.is_symlink():
            raise ConfigError(
                f"{name} is a symbolic link, which Args does not write through; "
                "remove the link and run again"
            )
    return path


def _exclude(home: Path, line: str) -> None:
    """Add one line to the repository's local exclude file, once."""
    path = _exclude_file(home)
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if line not in text.splitlines():
        path.parent.mkdir(parents=True, exist_ok=True)
        append_inside(path, f"{line}\n")


def _data_folders(home: Path) -> list[Path]:
    """The configured data folders inside the main checkout, parents first."""
    task_dir = conventions.setting("issues.task-dir", None)
    folders = [
        conventions.runs_dir(home),
        conventions.board_repo(home),
        conventions.runstate_repo(home),
        conventions.phases_repo(home),
        conventions.phases_folder(home),
        None if task_dir is None else home / task_dir,
    ]
    inside = {
        folder.relative_to(home)
        for folder in folders
        if folder is not None and folder != home and folder.is_relative_to(home)
    }
    return sorted(inside, key=lambda path: (len(path.parts), path))


def _link(home: Path, worktree: Path, relative: Path) -> None:
    """Make one data folder of the main checkout reachable in the worktree."""
    source, copy, at = home, worktree, Path()
    for part in relative.parts:
        source, copy, at = source / part, copy / part, at / part
        if copy.is_symlink():
            return
        if copy.is_dir():
            if not (source / ".git").exists() or any(copy.iterdir()):
                continue
            # A submodule's empty folder.
            copy.rmdir()
            copy.symlink_to(source)
            _run(worktree, "update-index", "--skip-worktree", at.as_posix())
            return
        if copy.exists() or not source.is_dir():
            return
        copy.symlink_to(source)
        if git(worktree, "check-ignore", "-q", at.as_posix())[0] != 0:
            _exclude(home, f"/{at.as_posix()}")
        return


def open_worktree(home: Path, path: Path, config: Path, number: int, kind: str) -> Path:
    """The checkout the run works in: its worktree, made when it is missing."""
    if _run_state_checkout(home, number, kind) == home:
        # The one layout that keeps the run in the main checkout.
        print(NO_WORKTREE, file=sys.stderr)
        return home
    _exclude_file(home)  # refused before anything is made
    if not (path / ".git").is_file():
        _run(home, "worktree", "prune")
        _exclude(home, f"/{WORKTREES}/")
        _run(home, "worktree", "add", "--quiet", "--detach", str(path), "HEAD")
    record = {"home": str(home), "config": str(config)}
    gitdir = Path(_run(path, "rev-parse", "--absolute-git-dir"))
    replace_text(gitdir / worktree_record.RECORD_NAME, json.dumps(record))
    # The run folder exists before it is linked, so no run writes into the worktree.
    runs = conventions.runs_dir(home)
    if runs.is_relative_to(home):
        runs.mkdir(parents=True, exist_ok=True)
    for relative in _data_folders(home):
        _link(home, path, relative)
    return path


def _unlinked_submodule_gap(path: Path) -> str:
    """Why a submodule folder with no checkout keeps the worktree, or "".

    Git lists nothing inside such a folder, so the status check cannot see what a
    removal would delete. A folder that cannot be read is never taken as empty.
    """
    for line in git_read(path, "ls-files", "--stage", "-z").split("\0"):
        if not line.startswith("160000 "):
            continue
        folder = path / line.split("\t", 1)[1]
        if folder.is_symlink():
            continue  # a link to the main checkout's submodule, not this worktree's
        try:
            if not folder.exists() or (folder / ".git").exists():
                continue
            if not folder.is_dir() or any(folder.iterdir()):
                return "it holds files in a submodule folder that has no checkout"
        except OSError:
            return "it holds a submodule folder with no checkout that cannot be read"
    return ""


def close_worktree(home: Path, path: Path) -> str:
    """Remove the run's worktree. Returns why it stays, or "" when it is gone.

    A removal never deletes run state or uncommitted work: the removal is git's
    own, without --force, and it unlinks the data links without following them.
    """
    if worktree_record.read_record(path) is None:
        return ""
    if git_read(path, "status", "--porcelain", "--untracked-files=all"):
        return "it holds uncommitted changes"
    base = integration_branch(home)
    if git_read(path, "rev-list", "--count", "HEAD", "--not", "--remotes", base) != "0":
        return "it holds commits that are on no remote"
    runs = conventions.runs_dir(home)
    if runs.is_relative_to(home):
        copy = path / runs.relative_to(home)
        if copy.is_dir() and copy.resolve() == copy and any(copy.iterdir()):
            return "its run folder is not the main checkout's and holds files"
    if gap := _unlinked_submodule_gap(path):
        return gap
    # git refuses to remove a worktree whose submodule was replaced by a link.
    for line in git_read(path, "ls-files", "-v", "--stage").splitlines():
        if line.startswith("S 160000 "):
            name = line.split("\t", 1)[1]
            if (path / name).is_symlink():
                (path / name).unlink()
                (path / name).mkdir()
                _run(path, "update-index", "--no-skip-worktree", name)
    rc, _, err = git(home, "worktree", "remove", str(path))
    if rc != 0:
        return f"git did not remove it: {(err.splitlines() or [f'exit {rc}'])[-1]}"
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="The git worktree one run works in.", allow_abbrev=False
    )
    parser.add_argument("action", choices=("open", "close", "path", "layout"))
    parser.add_argument("--config")
    parser.add_argument("--repo-root", dest="config_repo_root")
    parser.add_argument("--phases-directory", dest="config_phases_directory")
    parser.add_argument("--phase-glob", dest="config_phase_glob", action="append")
    parser.add_argument("--driver", dest="config_driver")
    parser.add_argument("--root", required=True, help="the main checkout")
    parser.add_argument("--phase", type=int, required=True)
    parser.add_argument("--kind", choices=("phase", "issue"), default="phase")
    args = parser.parse_args(argv)
    try:
        config = conventions.configure_from_args(args)
        home = Path(args.root).resolve()
        path = worktree_path(home, args.phase, args.kind)
        if args.action == "layout":
            # Asked before a phase is chosen; every number names the same tree.
            own = _run_state_checkout(home, 0, "phase") != home
            print("worktree" if own else "shared")
        elif args.action == "open":
            print(open_worktree(home, path, config.path, args.phase, args.kind))
        elif args.action == "path":
            print(path if worktree_record.read_record(path) else home)
        elif reason := close_worktree(home, path):
            print(f"{reason}: {path}")
    except (
        ConfigError,
        SettingsError,
        ReservationGroupError,
        LockRefused,
        OSError,
        ValueError,
    ) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
