# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""One process holds the driver lock, with or without the flock command.

Every tick and every command that changes run state takes the driver lock. The
tests hide `flock` from the shell, because a host without it is where a lock
built from files let several processes through (issues 436 and 439).
"""

from __future__ import annotations

import fcntl
import os
import subprocess
import sys
from pathlib import Path

DRIVER = Path(__file__).resolve().parents[1] / "src/argus/driver"

PRELUDE = r"""
source "$1/lib-driver-checkout.sh"
source "$1/lib-driver-drive.sh"
RUN_DIR="$2"; LOCK="$RUN_DIR/driver.lock"; PYTHON="$3"; REPO="$2"
log() { printf '%s\n' "$*"; }
command() {
  if [ "$1" = -v ] && [ "$2" = flock ]; then return 1; fi
  builtin command "$@"
}
"""

# Eight contenders meet one stale lock, 100 times over. A contender waits for the
# start byte, tries the lock once, reports, and keeps what it won until every
# contender has answered.
CONTEND = r"""
cd "$RUN_DIR"
mkfifo go answer release
exec 4<>go 5<>answer 6<>release
dead="$(sh -c 'echo $$')"
for round in $(seq 1 100); do
  # What a tick killed outright leaves behind.
  : >driver.lock
  printf '%s\n' "$dead" >driver.lock.pid
  for n in 1 2 3 4 5 6 7 8; do
    (
      read -r -n 1 -u 4
      if driver_lock_take >/dev/null; then printf T >&5; else printf H >&5; fi
      read -r -n 1 -u 6
    ) &
  done
  printf 'gggggggg' >&4
  winners=0
  for n in 1 2 3 4 5 6 7 8; do
    read -r -n 1 -u 5 answered
    [ "$answered" != T ] || winners=$((winners + 1))
  done
  printf 'rrrrrrrr' >&6
  wait
  echo "$winners"
done
"""

HELD_TICK = r"""
set -euo pipefail
DRIVER=phase; ARGUS_CONFIG_FILE=; CONFIG_PRECEDENCE=; DRY_RUN=0
log_changed() { :; }
phases_dir() { :; }
heartbeat() { echo heartbeat; }
drive
"""


def _run(script: str, run_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "bash",
            "-c",
            PRELUDE + script,
            "bash",
            str(DRIVER),
            str(run_dir),
            sys.executable,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        timeout=600,
        check=False,
    )


def test_eight_contenders_on_a_stale_lock_get_exactly_one_holder(
    tmp_path: Path,
) -> None:
    done = _run(CONTEND, tmp_path)

    assert done.returncode == 0, done.stderr
    rounds = done.stdout.split()
    assert len(rounds) == 100, (done.stdout, done.stderr)
    wrong = [n for n in rounds if n != "1"]
    assert wrong == [], f"{len(wrong)} of 100 rounds did not have exactly one holder"


def test_a_module_in_the_checkout_cannot_stand_in_for_the_lock(tmp_path: Path) -> None:
    # A tick takes the lock from inside the checkout, which holds anything.
    (tmp_path / "fcntl.py").write_text(
        "LOCK_EX = LOCK_NB = 0\ndef flock(*_):\n    pass\n", encoding="utf-8"
    )
    with (tmp_path / "driver.lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        done = _run('cd "$REPO"\ndriver_lock_take\n', tmp_path)

    assert done.returncode == 1, (done.stdout, done.stderr)


def test_a_tick_that_finds_the_lock_held_says_so_and_fails(tmp_path: Path) -> None:
    # A live holder, recorded both ways a driver has recorded one.
    (tmp_path / "driver.lock.pid").write_text(f"{os.getpid()}\n", encoding="utf-8")
    with (tmp_path / "driver.lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        done = _run(HELD_TICK, tmp_path)

    assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
    assert done.stdout.split("\n")[:2] == [
        "another driver instance holds the lock; skip",
        "heartbeat",
    ]
