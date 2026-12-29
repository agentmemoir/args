# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A named pipe at a driver lock name is refused at once, never waited on.

A write-only open of a named pipe waits for a reader. The shell lock opens ran
that open before any check on the name, so a pipe at the lock name blocked the
driver. Each run here has a time limit, so a blocked open fails the test.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

DRIVER = Path(__file__).resolve().parents[1] / "src/argus/driver"
TIME_LIMIT_S = 10

PRELUDE = r"""
source "$1/lib-driver-log.sh"
source "$1/lib-driver-checkout.sh"
source "$1/lib-driver-drive.sh"
RUN_DIR="$2"; LOCK="$RUN_DIR/driver.lock"; PYTHON="$3"; REPO="$4"
log() { printf '%s\n' "$*"; }
"""

NOT_REGULAR = "is not a regular file; remove it and run again"


def _fifo(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(path)


def _run(body: str, run_dir: Path, repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "bash",
            "-c",
            PRELUDE + body,
            "named-pipe",
            str(DRIVER),
            str(run_dir),
            sys.executable,
            str(repo),
        ],
        capture_output=True,
        text=True,
        timeout=TIME_LIMIT_S,
        check=False,
    )


def test_driver_lock_take_refuses_a_named_pipe(tmp_path: Path) -> None:
    run_dir = tmp_path / "state"
    _fifo(run_dir / "driver.lock")
    run = _run("driver_lock_take && echo TOOK || echo REFUSED\n", run_dir, tmp_path)
    assert run.stdout.splitlines()[-1] == "REFUSED", run.stderr
    assert f"driver.lock in the run-state folder {NOT_REGULAR}" in run.stdout


def test_driver_lock_wait_refuses_a_named_pipe(tmp_path: Path) -> None:
    run_dir = tmp_path / "state"
    _fifo(run_dir / "driver.lock")
    run = _run("driver_lock_wait 3 && echo WON || echo REFUSED\n", run_dir, tmp_path)
    assert run.stdout.splitlines()[-1] == "REFUSED", run.stderr
    assert f"driver.lock in the run-state folder {NOT_REGULAR}" in run.stdout


def test_checkout_take_and_refusal_name_a_named_pipe(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    _fifo(repo / ".git" / "argus-driver-checkout.lock")
    run = _run(
        "driver_checkout_take || driver_checkout_refusal\n", tmp_path / "state", repo
    )
    assert run.stdout.splitlines()[-1] == (
        f"argus: lock file argus-driver-checkout.lock in the git directory {NOT_REGULAR}"
    ), run.stderr
