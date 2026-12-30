# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A lock name that is not a regular file is refused with one line, and never waited on.

A named pipe makes a write-only open wait for a reader. A folder makes the open fail
with bash's own error line, which names the host path. Both must print the refusal
line instead, and each run has a time limit, so a blocked open fails the test.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

DRIVER = Path(__file__).resolve().parents[1] / "src/args/driver"
TIME_LIMIT_S = 10

PRELUDE = r"""
source "$1/lib-driver-log.sh"
source "$1/lib-driver-checkout.sh"
source "$1/lib-driver-drive.sh"
RUN_DIR="$2"; LOCK="$RUN_DIR/args-driver.lock"; PYTHON="$3"; REPO="$4"
log() { printf '%s\n' "$*"; }
"""

NOT_REGULAR = "is not a regular file; remove it and run again"
KINDS = pytest.mark.parametrize("kind", ["fifo", "folder"])


def _entry(path: Path, kind: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "fifo":
        os.mkfifo(path)
    else:
        path.mkdir()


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


@KINDS
def test_driver_lock_take_refuses_a_non_regular_name(tmp_path: Path, kind: str) -> None:
    run_dir = tmp_path / "state"
    _entry(run_dir / "args-driver.lock", kind)
    run = _run("driver_lock_take && echo TOOK || echo REFUSED\n", run_dir, tmp_path)
    assert run.stdout.splitlines()[-1] == "REFUSED", run.stderr
    assert f"args-driver.lock in the run-state folder {NOT_REGULAR}" in run.stdout
    assert run.stderr == ""


@KINDS
def test_driver_lock_wait_refuses_a_non_regular_name(tmp_path: Path, kind: str) -> None:
    run_dir = tmp_path / "state"
    _entry(run_dir / "args-driver.lock", kind)
    run = _run("driver_lock_wait 3 && echo WON || echo REFUSED\n", run_dir, tmp_path)
    assert run.stdout.splitlines()[-1] == "REFUSED", run.stderr
    assert f"args-driver.lock in the run-state folder {NOT_REGULAR}" in run.stdout
    assert run.stderr == ""


@KINDS
def test_checkout_take_and_refusal_name_a_non_regular_lock(
    tmp_path: Path, kind: str
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    _entry(repo / ".git" / "args-driver-checkout.lock", kind)
    run = _run(
        "driver_checkout_take || driver_checkout_refusal\n", tmp_path / "state", repo
    )
    assert run.stdout.splitlines()[-1] == (
        f"args: lock file args-driver-checkout.lock in the git directory {NOT_REGULAR}"
    ), run.stderr
    assert run.stderr == ""
