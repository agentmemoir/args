#!/usr/bin/env python3
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Make the pipeline's git hooks ready in the work checkout before a Glide run.

The pipeline's pre_run hook refuses a run while the checkout's hooks are missing or
stale. This runs that hook first. When it refuses and the configuration names a hook
install command (`commands.hooks-install`, an argument list, never a shell string),
it backs up the checkout's hooks folder, runs the command, and runs the hook again.
It runs nothing without that backup. Each outcome is one line. A refusal that
remains is named with its action and check.

The driver runs it as `hooks_setup.py <run-state folder> --repo <checkout>` followed
by the configuration arguments. It exits 0 when the hook accepts the checkout, and 1
when a person has to act.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

if __name__ == "__main__":
    # The driver runs this file as a script, so the package is not on the path yet.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from argus import conventions  # noqa: E402
from argus.gitsync.git import ConfigError, git  # noqa: E402
from argus.prerun_hook import main as prerun_main  # noqa: E402

INSTALL_TIMEOUT_S = 600
ACTION = (
    "action: set commands.hooks-install to the argument list that installs this "
    "project's git hooks, then run --check again"
)
CHECK = "check: the pre_run hook line reads accepted"


def pre_run_report(pipeline: Path, repo: Path) -> tuple[bool, str]:
    """Run the pipeline's pre_run hook in the checkout; return (accepted, its text)."""
    text = io.StringIO()
    previous = Path.cwd()
    os.chdir(repo)
    try:
        with contextlib.redirect_stdout(text):
            status = prerun_main(["--pipeline", str(pipeline)])
    finally:
        os.chdir(previous)
    return status == 0, text.getvalue().strip()


def first_line(text: str) -> str:
    """The first line of a hook report, which names the refusal."""
    lines = text.splitlines()
    return lines[0] if lines else "no message from the pre_run hook"


def hooks_folder(repo: Path) -> Path | None:
    """The folder git reads hooks from for this checkout, honouring core.hooksPath.

    Raises:
        ConfigError: The configured git command is not found.
        OSError: The configured git command cannot run.
        UnicodeDecodeError: git names a folder that is not UTF-8.
    """
    rc, out, _ = git(repo, "rev-parse", "--git-path", "hooks")
    if rc != 0 or not out:
        return None
    path = Path(out)
    return path if path.is_absolute() else repo / path


def save_linked_content(hooks: Path, saved: Path) -> None:
    """Copy what each link to a regular file reads now, apart from the links.

    An install command that writes through such a link changes its target, and
    the copied link alone cannot bring the old content back.
    """
    for folder, _, names in os.walk(hooks):
        for link in (Path(folder, name) for name in names):
            if link.is_symlink() and link.is_file():
                copy = saved / link.relative_to(hooks)
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(link, copy)


def back_up(hooks: Path, run_dir: Path) -> Path | None:
    """Copy the hooks folder into the run state before anything replaces it.

    The backup holds `hooks`, with links kept as links (a dangling one is no
    failure), and `linked-content`. A failed copy leaves nothing behind.
    """
    if not hooks.is_dir():
        return None
    root = run_dir / "hooks-backup"
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    partial = Path(tempfile.mkdtemp(prefix=f"{stamp}-", suffix=".partial", dir=root))
    try:
        shutil.copytree(hooks, partial / "hooks", symlinks=True)
        save_linked_content(hooks, partial / "linked-content")
        return partial.rename(partial.with_suffix(""))
    except OSError:
        # The copy takes the source's folder modes, and a read-only folder cannot
        # be emptied. os.walk does not enter a link.
        for folder, _, _ in os.walk(partial):
            Path(folder).chmod(0o700)
        shutil.rmtree(partial, ignore_errors=True)
        raise


def ensure_hooks(
    run_dir: Path, repo: Path, pipeline: Path, install: list[str] | None
) -> tuple[int, str]:
    """Return (status, one line) after making the hooks ready for this checkout."""
    accepted, report = pre_run_report(pipeline, repo)
    if accepted:
        return 0, "hooks: present (the pre_run hook accepted the work checkout)"
    refusal = first_line(report)
    if not install:
        return 1, (
            "Needs You. The pre_run hook refuses the work checkout, and "
            "commands.hooks-install is not set, so Argus cannot install the hooks. "
            f"{ACTION}. {CHECK}. Refusal: {refusal}"
        )
    try:
        hooks = hooks_folder(repo)
    except (ConfigError, OSError) as exc:
        return 1, (
            "Needs You. Argus cannot run the configured git to find the hooks folder "
            f"({exc}). Action: set commands.git to a working git, then run --check "
            f"again. {CHECK}."
        )
    except UnicodeDecodeError as exc:
        return 1, (
            "Needs You. git names a hooks folder that is not UTF-8, so Argus did not "
            f"run the hook install command: {exc}. Action: set core.hooksPath to a "
            f"UTF-8 path, then run --check again. {CHECK}."
        )
    if hooks is None:
        return 1, (
            "Needs You. git does not name the hooks folder of the work checkout, so "
            "Argus cannot back it up and did not run the hook install command. Action: "
            "run `git rev-parse --git-path hooks` there to see why, then run --check "
            f"again. {CHECK}."
        )
    try:
        backup = back_up(hooks, run_dir)
    except OSError as exc:
        return 1, (
            f"Needs You. Argus could not back up the hooks folder {hooks}, so it did "
            f"not run the hook install command: {exc}. Action: fix what the message "
            f"names, then run --check again. {CHECK}."
        )
    kept = f"backup {backup}" if backup else "no earlier hooks folder to back up"
    try:
        # Its output is not used: reading it would wait for a child that keeps the
        # pipe open, and fail on text that is not UTF-8. Its own session puts what
        # it starts in one process group, which stops at the limit or an interrupt.
        with subprocess.Popen(  # noqa: S603 - the argument list from configuration
            install,
            cwd=repo,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        ) as proc:
            try:
                proc.wait(timeout=INSTALL_TIMEOUT_S)
            except BaseException:
                # macOS answers EPERM for a group that has already exited.
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(proc.pid, signal.SIGKILL)
                raise
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, (
            "Needs You. The hook install command could not run or did not finish: "
            f"{exc}; {kept}. Action: run it by hand to see why, then run --check "
            f"again. {CHECK}."
        )
    if proc.returncode != 0:
        return 1, (
            f"Needs You. The hook install command exited {proc.returncode}: "
            f"{' '.join(install)}; {kept}. Action: run it by hand to see why, then "
            f"run --check again. {CHECK}."
        )
    accepted, report = pre_run_report(pipeline, repo)
    if not accepted:
        return 1, (
            "Needs You. The hook install command ran, but the pre_run hook still "
            f"refuses: {first_line(report)}; {kept}. {ACTION}. {CHECK}."
        )
    return 0, (f"hooks: installed with {' '.join(install)} in {hooks}; {kept}")


def main(argv: list[str]) -> int:
    """Run the check for the configuration on the command line."""
    run_dir = Path(argv[1])
    rest = argv[2:]
    if len(rest) < 2 or rest[0] != "--repo":
        print("hooks: refused (the driver did not name the work checkout)")
        return 1
    repo = Path(rest[1])
    conventions.configure_from_cli(rest[2:])
    pipeline = Path(conventions.setting("pipeline"))
    install = conventions.setting("commands.hooks-install", None)
    status, line = ensure_hooks(run_dir, repo, pipeline, install or None)
    print(line)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv))
