# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""One process holds the driver lock, with or without the flock command.

Every tick and every command that changes run state takes the driver lock. The
tests hide `flock` from the shell, because a host without it is where a lock
built from files let several processes through (issues 436 and 439). A program
the driver starts must not keep that lock after the driver is gone (issue 445).
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

import pytest

DRIVER = Path(__file__).resolve().parents[1] / "src/args/driver"

PRELUDE = r"""
source "$1/lib-driver-checkout.sh"
source "$1/lib-driver-drive.sh"
RUN_DIR="$2"; LOCK="$RUN_DIR/args-driver.lock"; PYTHON="$3"; REPO="$2"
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
  : >args-driver.lock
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
DRIVER=phase; ARGS_CONFIG_FILE=; CONFIG_PRECEDENCE=; DRY_RUN=0
log_changed() { :; }
phases_dir() { :; }
heartbeat() { echo heartbeat; }
drive
"""


# What a git or hermes call can leave behind: `git maintenance run --auto
# --detach`, a credential cache daemon, a hook's child. The stub stands in for both
# programs and records its child, so the test can stop it.
LEAVES_A_CHILD = """\
#!/bin/sh
sleep 60 >/dev/null 2>&1 </dev/null &
echo $! >>"$0.children"
"""

# A tick holds the driver lock, and here the cron and checkout descriptors too,
# while it calls git or hermes through the driver's own functions.
LEAVING_TICK = r"""
set -euo pipefail
source "$1/lib-driver-notify.sh"
source "$1/lib-driver-repair.sh"
CMD_GIT="$4"; CMD_HERMES="$4"; PROFILE=fixture; WF=/elsewhere; ARGS="$1/.."
LOG="$RUN_DIR/driver.log"
exec 3>"$RUN_DIR/cron.lock" 8>"$RUN_DIR/checkout.lock"
driver_flock 3; driver_flock 8
driver_lock_take
"""

CLEAR_HALT = r"""
source "$1/lib-driver-halt-record.sh"
HALT="$RUN_DIR/halted"; STALL="$RUN_DIR/stall"; HALT_RECORD="$RUN_DIR/halted.json"
clear_halt_cmd
"""

# One command word that runs git or hermes, and what must stand before it.
CALL = re.compile(
    r'("\$CMD_GIT"|\$\{CMD_GIT:-git\}|"\$CMD_HERMES"|(?<![\w$./{:-])git) -'
)
CLOSED = re.compile(r"(?<![\w-])lockfree (g?timeout \d+ )?$")


def _run(script: str, run_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "bash",
            "-c",
            PRELUDE + script,
            "bash",
            str(DRIVER),
            str(run_dir),
            sys.executable,
            *args,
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


# The flock a take wins is followed at once by another file landing on the lock's
# name, so the file that was locked is no longer the one at the name.
SWAP_FLOCK = r"""
set -euo pipefail
swaps=1
driver_flock() {
  if ! "$PYTHON" -I -c 'import fcntl, sys; fcntl.flock(int(sys.argv[1]), fcntl.LOCK_EX | fcntl.LOCK_NB)' "$1" 2>/dev/null; then
    return 1
  fi
  [ "$swaps" -gt 0 ] || return 0
  swaps=0
  printf 'second\n' >"$LOCK.second"
  mv -f "$LOCK.second" "$LOCK"
}
"""

SWAP_MID_WAIT = (
    SWAP_FLOCK
    + r"""
driver_lock_wait
"$PYTHON" -I -c 'import os, sys
held = os.fstat(9)
named = os.lstat(sys.argv[1])
raise SystemExit(0 if (held.st_dev, held.st_ino) == (named.st_dev, named.st_ino) else 1)' \
  "$LOCK" || echo "the lock is not on the file at the name"
if ( driver_lock_take >/dev/null 2>&1 ); then echo "a second driver took the lock"; fi
"""
)

SAY = 'log_print() { printf "%s\\n" "$*"; }\nnotify() { :; }\n'
LINKED = (
    "args: lock file args-driver.lock in the run-state folder is a symbolic link; "
    "remove it and run again\n"
)


def test_a_wait_that_wins_a_file_the_name_has_left_takes_the_named_file(
    tmp_path: Path,
) -> None:
    (tmp_path / "args-driver.lock").write_text("first\n", encoding="utf-8")
    done = _run(SWAP_MID_WAIT, tmp_path)

    assert done.returncode == 0, (done.stdout, done.stderr)
    assert done.stdout == "", (done.stdout, done.stderr)


def test_a_take_that_wins_a_file_the_name_has_left_does_not_go_on(
    tmp_path: Path,
) -> None:
    (tmp_path / "args-driver.lock").write_text("first\n", encoding="utf-8")
    done = _run(SWAP_FLOCK + "driver_lock_take || echo refused\n", tmp_path)

    assert done.stdout.splitlines() == [
        "the driver lock file changed while it was locked; skip",
        "refused",
    ], (done.stdout, done.stderr)
    assert (tmp_path / "args-driver.lock").read_text(encoding="utf-8") == "second\n"


@pytest.mark.parametrize("dangling", [False, True])
@pytest.mark.parametrize("call", ["driver_lock_take", "driver_lock_wait"])
def test_a_link_at_the_lock_name_is_refused_and_nothing_is_made_at_its_target(
    tmp_path: Path, call: str, dangling: bool
) -> None:
    outside = tmp_path / "outside.txt"
    if not dangling:
        outside.write_text("ORIGINAL\n", encoding="utf-8")
    lock = tmp_path / "args-driver.lock"
    lock.symlink_to(outside)

    done = _run(SAY + call, tmp_path)

    assert (done.returncode, done.stdout, done.stderr) == (1, LINKED, "")
    assert lock.is_symlink()
    if dangling:
        assert not outside.exists()
    else:
        assert outside.read_text(encoding="utf-8") == "ORIGINAL\n"


def test_a_live_lock_is_not_replaced_when_its_name_becomes_a_link(
    tmp_path: Path,
) -> None:
    lock = tmp_path / "args-driver.lock"
    with lock.open("w") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX)
        lock.replace(tmp_path / "moved.lock")
        lock.symlink_to(tmp_path / "outside.txt")
        done = _run(SAY + "driver_lock_take\n", tmp_path)

    assert (done.returncode, done.stdout) == (1, LINKED), done.stderr
    assert lock.is_symlink()
    assert not (tmp_path / "outside.txt").exists()


def test_a_module_in_the_checkout_cannot_stand_in_for_the_lock(tmp_path: Path) -> None:
    # A tick takes the lock from inside the checkout, which holds anything.
    (tmp_path / "fcntl.py").write_text(
        "LOCK_EX = LOCK_NB = 0\ndef flock(*_):\n    pass\n", encoding="utf-8"
    )
    with (tmp_path / "args-driver.lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        done = _run('cd "$REPO"\ndriver_lock_take\n', tmp_path)

    assert done.returncode == 1, (done.stdout, done.stderr)


def test_a_tick_that_finds_the_lock_held_says_so_and_fails(tmp_path: Path) -> None:
    # A live holder, recorded both ways a driver has recorded one.
    (tmp_path / "driver.lock.pid").write_text(f"{os.getpid()}\n", encoding="utf-8")
    with (tmp_path / "args-driver.lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        done = _run(HELD_TICK, tmp_path)

    assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
    assert done.stdout.split("\n")[:2] == [
        "another driver instance holds the lock; skip",
        "heartbeat",
    ]


def _is_free(lock: Path) -> bool:
    """True when a new open file description can take the lock right now."""
    with lock.open(encoding="utf-8") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


@pytest.mark.parametrize(
    "call",
    [
        "driver_checkout_lock || :",
        "repair_remote_head feature/x",
        "repair_worktree_add key feature/x",
        "send_one target notice",
    ],
)
def test_a_child_left_by_a_git_or_hermes_call_keeps_no_lock(
    tmp_path: Path, exec_dir: Path, call: str
) -> None:
    stub = exec_dir / "stub"
    stub.write_text(LEAVES_A_CHILD, encoding="utf-8")
    stub.chmod(0o700)
    children = exec_dir / "stub.children"
    try:
        tick = _run(LEAVING_TICK + call, tmp_path, str(stub))
        assert tick.returncode == 0, (tick.stdout, tick.stderr)
        assert children.read_text().split(), "no child was left, so nothing is proved"

        again = _run("driver_lock_take\n", tmp_path)

        assert again.returncode == 0, (again.stdout, again.stderr)
        assert _is_free(tmp_path / "cron.lock")
        assert _is_free(tmp_path / "checkout.lock")
    finally:
        for pid in children.read_text().split() if children.exists() else []:
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pid), signal.SIGKILL)


def test_every_git_and_hermes_call_of_the_driver_closes_the_locks() -> None:
    open_calls = [
        f"{path.name}:{number}: {line.strip()}"
        for path in sorted(DRIVER.glob("*.sh"))
        if "selftest" not in path.name
        for number, line in enumerate(path.read_text("utf-8").splitlines(), 1)
        for call in CALL.finditer(line)
        if not line.lstrip().startswith("#") and not CLOSED.search(line[: call.start()])
    ]
    assert open_calls == []


def test_clear_halt_changes_nothing_while_another_process_holds_the_lock(
    tmp_path: Path,
) -> None:
    halted = tmp_path / "halted"
    halted.write_text("stopped\n", encoding="utf-8")
    with (tmp_path / "args-driver.lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        refused = _run(CLEAR_HALT, tmp_path)

    assert refused.returncode == 1, (refused.stdout, refused.stderr)
    assert "holds the lock" in refused.stderr
    assert halted.exists()

    cleared = _run(CLEAR_HALT, tmp_path)

    assert cleared.returncode == 0, cleared.stderr
    assert not halted.exists()
