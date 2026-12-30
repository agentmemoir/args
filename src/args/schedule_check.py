#!/usr/bin/env python3
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Whether a tick schedule runs this configuration. Read only: Args never edits a crontab.

The readiness check runs this as `schedule_check.py <config> <run-state folder>
<args entry>`. It reads the current user's crontab with `crontab -l` and looks for
an active line that runs the configuration. When none does, it prints one Needs You
line with the exact line to install and the check that proves it worked. An
unreadable crontab is reported as unknown, never as a healthy schedule.

The result is printed, not turned into a failed check: the readiness report of a
machine without a schedule is still a true report, and only a person can install
the line.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from args import _bootstrap as _bootstrap  # noqa: F401 - register the package

from args import legacy

CRON_TIMES = "*/5 * * * *"
CRONTAB_TIMEOUT_S = 30


def read_crontab() -> tuple[str, str]:
    """Return (state, text): `read` with the text, `none`, or `unknown` with a reason."""
    try:
        done = subprocess.run(  # noqa: S603 - a fixed argument list
            ["crontab", "-l"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            stdin=subprocess.DEVNULL,
            timeout=CRONTAB_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return "unknown", f"crontab could not be run ({exc})"
    if done.returncode == 0:
        return "read", done.stdout
    if "no crontab" in (done.stderr or "").lower():
        return "none", ""
    return "unknown", f"crontab -l exited {done.returncode}"


def _old_command(before: list[str]) -> bool:
    """Whether the command of these leading words is the v0.1.0 one."""
    names = (Path(word).name for word in reversed(before))
    found = next((name for name in names if name in (legacy.COMMAND, "args")), None)
    return found == legacy.COMMAND


def runs_config(text: str, config: Path) -> bool:
    """Whether an active line in `text` names `config` after --config.

    A line that runs it through the v0.1.0 command does not count: it is gone.
    """
    wanted = config.resolve()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        for index, token in enumerate(tokens):
            value = None
            if token == "--config" and index + 1 < len(tokens):
                value = tokens[index + 1]
            elif token.startswith("--config="):
                value = token.partition("=")[2]
            if (
                value is not None
                and Path(value).resolve() == wanted
                and not _old_command(tokens[:index])
            ):
                return True
    return False


def exact_line(config: Path, run_dir: Path, entry: str) -> str:
    """The one crontab line that runs a tick for `config`, with absolute paths.

    When `flock` is installed the line gives it only a regular file or a missing
    name at the cron lock. `flock` opens the name before it locks it: a symbolic
    link would make it create and lock the file the link names, and a named pipe would
    make it wait for a writer. For any other name the line runs the tick without
    `flock`, and the tick refuses the name and raises the notice.
    """
    command = f"{entry} --config {config.resolve()}"
    if shutil.which("flock"):
        lock = run_dir.resolve() / "cron.lock"
        guard = f"[ ! -L {lock} ] && {{ [ -f {lock} ] || [ ! -e {lock} ]; }}"
        command = f"{guard} || exec {command}; flock -n {lock} {command}"
    return f"{CRON_TIMES} {command}"


def report(config: Path, run_dir: Path, entry: str) -> str:
    """The one line the readiness report prints for the schedule."""
    state, text = read_crontab()
    if state == "unknown":
        return (
            f"schedule: unknown ({text}); Args cannot tell whether a tick runs. "
            "action: make crontab -l readable for this user, then run --check again"
        )
    if state == "read" and runs_config(text, config):
        return "schedule: present (a crontab line runs this configuration)"
    line = exact_line(config, run_dir, entry)
    check = f"crontab -l | grep -F -- '--config {config.resolve()}'"
    return (
        "Needs You. No crontab line runs this configuration, so no tick starts. "
        f"Action: add this line with crontab -e: {line} "
        f"Check: {check} prints the line, then run --check again."
    )


def main(argv: list[str]) -> int:
    """Print the schedule line for the configuration named on the command line."""
    if len(argv) < 4 or not argv[1] or not argv[3]:
        print("schedule: unknown (no configuration file or entry point to name)")
        return 0
    print(report(Path(argv[1]), Path(argv[2]), argv[3]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
