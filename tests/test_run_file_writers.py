# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A file in a run folder or the driver state folder is never written through a link."""

import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from args.atomic_file import LockRefused, append_inside
from args.board.remedy import RECORD_NAME, record_escalation
from args.gitsync.pr_signal_store import EVENTS_FILE, append_log
from args.gitsync.repair_refusal import save_snapshot

DRIVER = Path(__file__).resolve().parents[1] / "src/args/driver"

SETUP = """set -euo pipefail
for name in log checkout drive fence run select control halt-record; do
  . "$DRIVER/lib-driver-$name.sh"
done
. "$DRIVER/phase-tmux.sh"
ts() { printf fixture-time; }
notify() { :; }
DRY_RUN=0; REPO="$ROOT"; ARGS="$DRIVER/.."; PHASE_MACHINE_ID=m; work_kind=phase
RUN_DIR="$ROOT/run"; LOG="$RUN_DIR/driver.log"; LOCK="$RUN_DIR/args-driver.lock"
CLAIM="$RUN_DIR/claim"; HALT="$RUN_DIR/halted"; WORK_SOURCE_FLAGS=()
ARGS_CONFIG_ARGS=(); BOARD_KIND_ARGS=()
phase_run_dir() { printf '%s' "$RUN_DIR"; }
"""


def _shell(root: Path, body: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", SETUP + body],
        env={
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "PYTHON": sys.executable,
            "DRIVER": str(DRIVER),
            "ROOT": str(root),
        },
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _linked(root: Path, name: str) -> tuple[Path, Path]:
    outside = root / "outside.txt"
    outside.write_text("ORIGINAL\n", encoding="utf-8")
    run = root / "run"
    run.mkdir()
    (run / name).symlink_to(outside)
    return outside, run / name


BOARD = 'PYTHON=board; board() { echo out; echo err >&2; }; timeout() { "${@:2}"; }\n'
# The file name, the driver call that writes it, and the text it then holds.
SHELL_WRITERS = {
    "write": ("a", 'run_file_write "$RUN_DIR/a" echo new', "new\n"),
    "write-stderr": (
        "a",
        'run_file_write_stderr "$RUN_DIR/a" with_stderr printf x; '
        'run_file_write_stderr "$RUN_DIR/a" eval "echo new >&2"',
        "new\n",
    ),
    "append": (
        "a",
        'run_file_append "$RUN_DIR/a" echo 1; run_file_append "$RUN_DIR/a" echo 2',
        "1\n2\n",
    ),
    "log": ("driver.log", "log hello", "fixture-time hello\n"),
    "log-repeat": (
        "driver.log",
        'echo same >"$RUN_DIR/log-last-k"; log_changed k same',
        "",
    ),
    "log-key": ("log-last-k", "log_changed k line", "line\n"),
    "claim": (
        "claim",
        "board_assert_owner() { :; }; record_claim 7 r1 3",
        "7\tr1\t3\n",
    ),
    "fence": (
        "reservation.json",
        "record_phase_reservation 7 r1 3",
        '{\n  "phase": "7",\n  "machine_id": "m",\n'
        '  "reservation_id": "r1",\n  "generation": 3\n}\n',
    ),
    "assert-owner": (
        "assert-owner-7.json",
        BOARD + "board_assert_owner_cmd 7 r1 3",
        "out\nerr\n",
    ),
    "assert-owner-no-timer": (
        "assert-owner-7.json",
        BOARD
        + 'command() { case "$2" in *timeout) return 1 ;; esac; builtin command "$@"; }\n'
        + "board_assert_owner_cmd 7 r1 3",
        "out\nerr\n",
    ),
    "session-log": (
        "session-7.log",
        "tmux_window_id() { printf @1; }; TMUX_PHASE_WINDOW=phase SESSION=s\n"
        'TMUX_BIN=faketmux; faketmux() { [ "$1" != pipe-pane ] || echo text | sh -c "$5"; }\n'
        'tmux_phase_window_open true "$RUN_DIR/session-7.log"',
        "text\n",
    ),
}


@pytest.mark.parametrize("case", sorted(SHELL_WRITERS))
def test_a_shell_writer_replaces_a_link(tmp_path: Path, case: str) -> None:
    name, call, text = SHELL_WRITERS[case]
    outside, path = _linked(tmp_path, name)
    stamp = 1_000_000_000
    os.utime(outside, (stamp, stamp))
    done = _shell(tmp_path, call + "\n")
    assert done.returncode == 0, done.stderr
    assert outside.read_text(encoding="utf-8") == "ORIGINAL\n"
    assert outside.stat().st_mtime == stamp
    assert not path.is_symlink()
    assert path.read_text(encoding="utf-8") == text


def test_a_link_is_replaced_without_a_working_python(tmp_path: Path) -> None:
    outside, path = _linked(tmp_path, "a")
    done = _shell(tmp_path, 'PYTHON=false; run_file_write "$RUN_DIR/a" echo new\n')
    assert done.returncode == 0, done.stderr
    assert outside.read_text(encoding="utf-8") == "ORIGINAL\n"
    assert not path.is_symlink()
    assert path.read_text(encoding="utf-8") == "new\n"


def test_a_regular_file_a_beside_writer_puts_at_the_name_is_kept(
    tmp_path: Path, exec_dir: Path
) -> None:
    # A writer that runs alongside this one puts its own regular file at the
    # name in the moment between the two looks at it. That file stays.
    outside, path = _linked(tmp_path, "a")
    beside = exec_dir / "beside-writer"
    beside.write_text(
        "#!/bin/sh\n"
        'while [ $# -gt 0 ] && [ "$1" != -c ]; do shift; done\n'
        "# In the moment between the two looks at the name, the writer that runs\n"
        "alongside puts its own regular file there and answers as Python.\n"
        'printf "MINE\\n" >"$3.mine"\n'
        'mv -f "$3.mine" "$3"\n'
        f'exec {shlex.quote(str(sys.executable))} "$@"\n',
        encoding="utf-8",
    )
    beside.chmod(0o700)
    done = _shell(
        tmp_path,
        f'PYTHON={shlex.quote(str(beside))}; run_file_replace_link "$RUN_DIR/a"\n',
    )
    assert done.returncode == 0, done.stderr
    assert outside.read_text(encoding="utf-8") == "ORIGINAL\n"
    assert not path.is_symlink()
    assert path.read_text(encoding="utf-8") == "MINE\n"


# What the calls below need, and an rm that shows that a file would be removed.
MARKERS = """rm() { echo "rm-call $*"; }
board_assert_owner() { :; }
tmux_phase_window_alive() { return 1; }
tmux_session_exists() { return 1; }
CURRENT="$RUN_DIR/current"; DRY_RUN=1
RESUME_PHASE_FILE=""; RESUME_RUN_DIR=""; RESUME_FROM_TICK=0; RESUME_REFUSE_QUIET=0
"""
# The marker or record, and the driver call that writes it.
MARKER_WRITERS = {
    "stop": ("halted", "stop"),
    "stopped-claim": (
        "stopped-claim",
        "printf '7\\tr1\\t3\\n' >\"$CLAIM\"; stop",
    ),
    "resume-refuse": ("halted", "resume_refuse 7 reason"),
    "claim": ("claim", "record_claim 7 r1 3"),
}


@pytest.mark.parametrize("linked", [False, True])
@pytest.mark.parametrize("case", sorted(MARKER_WRITERS))
def test_a_marker_is_never_removed_before_it_is_written(
    tmp_path: Path, case: str, linked: bool
) -> None:
    name, call = MARKER_WRITERS[case]
    _, path = _linked(tmp_path, name)
    if not linked:
        path.unlink()
        path.write_text("old\n", encoding="utf-8")
        path.chmod(0o600)
    before = path.lstat()
    done = _shell(tmp_path, MARKERS + call + "\n")
    assert done.returncode == 0, done.stderr
    assert "rm-call" not in done.stdout
    assert path.read_text(encoding="utf-8") not in ("", "old\n", "ORIGINAL\n")
    assert not path.is_symlink()
    if not linked:
        after = path.stat()
        assert (after.st_ino, after.st_mode) == (before.st_ino, before.st_mode)


def test_an_append_inside_refuses_a_link_at_either_name(tmp_path: Path) -> None:
    folder, outside = tmp_path / "info", tmp_path / "outside.txt"
    folder.mkdir()
    outside.write_text("ORIGINAL\n", encoding="utf-8")

    exclude = folder / "exclude"
    append_inside(exclude, "/state\n")
    assert exclude.read_text(encoding="utf-8") == "/state\n"

    exclude.unlink()
    exclude.symlink_to(outside)
    with pytest.raises(LockRefused, match="info/exclude is a symbolic link"):
        append_inside(exclude, "/state\n")
    assert exclude.is_symlink()
    assert outside.read_text(encoding="utf-8") == "ORIGINAL\n"

    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "exclude").write_text("# shared\n", encoding="utf-8")
    shutil.rmtree(folder)
    folder.symlink_to(shared)
    with pytest.raises(LockRefused, match="info is a symbolic link"):
        append_inside(exclude, "/state\n")
    assert (shared / "exclude").read_text(encoding="utf-8") == "# shared\n"


def test_a_linked_driver_lock_refuses_clear_halt_and_not_a_stop(tmp_path: Path) -> None:
    outside, lock = _linked(tmp_path, "args-driver.lock")
    halt = lock.parent / "halted"
    linked = "args-driver.lock in the run-state folder is a symbolic link"
    done = _shell(tmp_path, MARKERS + "stop\n")
    assert done.returncode == 0, done.stderr
    assert linked in done.stdout
    assert halt.read_text(encoding="utf-8").startswith("stopped by operator")
    done = _shell(tmp_path, MARKERS + "release\n")
    assert linked in done.stdout
    assert "releasing without it" in done.stdout
    done = _shell(tmp_path, MARKERS + "clear_halt_cmd\n")
    assert done.returncode == 1, done.stderr
    assert halt.exists()
    assert lock.is_symlink()
    assert outside.read_text(encoding="utf-8") == "ORIGINAL\n"


@pytest.mark.parametrize("old", [None, "old\n"])
@pytest.mark.parametrize(("signal", "status"), [("HUP", 129), ("INT", 130)])
def test_a_second_signal_leaves_the_halt_marker(
    tmp_path: Path, signal: str, status: int, old: str | None
) -> None:
    halt = tmp_path / "run/halted"
    halt.parent.mkdir()
    if old is not None:
        halt.write_text(old, encoding="utf-8")
    # The time stamp is read while the marker is written, so the second signal
    # arrives there.
    done = _shell(
        tmp_path,
        "_STOPPED=0; CUR_PHASE=7; CUR_PHASE_FILE=7.md; RELEASE=$RUN_DIR/release\n"
        "CURRENT=$RUN_DIR/current; PIDFILE=$RUN_DIR/pid\n"
        "ts() { kill -TERM $$; printf fixture-time; }\n"
        "notify_phase() { trap -p TERM; }\n"
        "trap 'on_stop 129' HUP; trap 'on_stop 130' INT; trap 'on_stop 143' TERM\n"
        f"kill -{signal} $$\n",
    )
    assert done.returncode == status, done.stderr
    assert halt.read_text(encoding="utf-8") == (
        f"phase 7 stopped by signal (rc={status}) at fixture-time\n"
    )
    assert "on_stop 143" in done.stdout


def test_a_failed_command_leaves_no_old_content(tmp_path: Path) -> None:
    path = tmp_path / "run/a"
    path.parent.mkdir()
    path.write_text("old\n", encoding="utf-8")
    done = _shell(tmp_path, 'run_file_write "$RUN_DIR/a" false || echo "rc=$?"\n')
    assert done.stdout == "rc=1\n"
    assert path.read_text(encoding="utf-8") == ""


def test_the_command_keeps_its_status_shell_and_options(tmp_path: Path) -> None:
    (tmp_path / "run").mkdir()
    done = _shell(
        tmp_path,
        'step() { echo old >"$ROOT/plain"; echo new >"$ROOT/plain"; seen=1; return 7; }\n'
        'rc=0; run_file_write "$RUN_DIR/a" step || rc=$?\n'
        'echo "rc=$rc seen=$seen"; echo again >"$ROOT/plain"\n'
        'touch "$RUN_DIR/plain"\n'
        'run_file_write "$ROOT/absent/a" echo x || echo "rc=$?"\n',
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == "rc=7 seen=1\nrc=1\n"
    assert "No such file or directory" in done.stderr
    run = tmp_path / "run"
    assert (run / "a").stat().st_mode == (run / "plain").stat().st_mode


def _append(run: Path) -> None:
    append_log(run, EVENTS_FILE, [{"a": 1}])
    append_log(run, EVENTS_FILE, [{"a": 2}])


def _before(run: Path) -> None:
    save_snapshot(run / "none", run / "before.json")


def _escalation(run: Path) -> None:
    (run / "run.json").write_text('{"state": "remedy_escalated"}', encoding="utf-8")
    record_escalation(run, "7")


PYTHON_WRITERS: list[tuple[str, Callable[[Path], None]]] = [
    (EVENTS_FILE, _append),
    ("before.json", _before),
    (RECORD_NAME, _escalation),
]


@pytest.mark.parametrize(("name", "call"), PYTHON_WRITERS)
@pytest.mark.parametrize("dangling", [False, True])
def test_a_python_writer_replaces_a_link(
    tmp_path: Path, name: str, call: Callable[[Path], None], dangling: bool
) -> None:
    outside, path = _linked(tmp_path, name)
    if dangling:
        outside.unlink()
    call(path.parent)
    assert not path.is_symlink()
    assert path.is_file()
    if dangling:
        assert not outside.exists()
    else:
        assert outside.read_text(encoding="utf-8") == "ORIGINAL\n"


def test_an_append_keeps_the_rows_already_there(tmp_path: Path) -> None:
    _append(tmp_path)
    assert (tmp_path / EVENTS_FILE).read_text(encoding="utf-8") == (
        '{"a": 1}\n{"a": 2}\n'
    )
