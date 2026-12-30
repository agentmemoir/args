# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A run file read into a command substitution has its NUL bytes dropped first."""

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

DRIVER = Path(__file__).resolve().parents[1] / "src/argus/driver"

# Every driver library is sourced for real. Only what would reach tmux, the
# board or the notifier is stubbed. git itself is never stubbed. The xtrace
# proves that each capture ran.
SETUP = r"""
for lib in "$DRIVER"/lib-driver-*.sh; do . "$lib"; done
RUN_DIR="$ROOT/run"; LOG="$RUN_DIR/driver.log"; mkdir -p "$RUN_DIR"
CURRENT="$RUN_DIR/current"; HALT="$RUN_DIR/halted"; HALT_RECORD="$RUN_DIR/halted.json"
PIDFILE="$RUN_DIR/pid"; CLAIM="$RUN_DIR/claim"; GROUPFILE="$RUN_DIR/group"
RELEASE="$RUN_DIR/release-pending"; STALL="$RUN_DIR/stalled"
REPO="$ROOT/repo"; ARGUS="$DRIVER/.."; PHASE_MACHINE_ID=m; work_kind=phase; DRY_RUN=0
ARGUS_CONFIG_ARGS=(); BOARD_KIND_ARGS=(); GITSYNC_KIND_ARGS=()
ts() { printf fixture-time; }
notify() { printf '%s\n' "$1" >> "$ROOT/notified"; }
driver_lock_wait() { return 0; }
driver_lock_drop() { :; }
tmux_phase_window_alive() { return 1; }
tmux_session_exists() { return 1; }
tmux_phase_window_interrupt() { :; }
tmux_set_title() { :; }
wait_phase_window_gone() { :; }
exec 9>"$ROOT/xtrace"
BASH_XTRACEFD=9
set -x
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


def _log(root: Path) -> str:
    path = root / "run" / "driver.log"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _pid(root: Path) -> str:
    return (root / "run" / "pid").read_bytes().replace(b"\x00", b"").strip().decode()


# Each case: the shell body, the run files whose read must be traced, and the
# observable result that only the capture with its NUL bytes dropped can give.
CASES: dict[str, tuple[str, tuple[str, ...], Callable[[Path], bool]]] = {
    "check_stall": (
        r"""
printf '7\x00\n' > "$CURRENT"
phase_run_dir() { printf 'dir-of-%s' "$1"; }
phase_activity_mtime() { printf '%s' "$1" > "$ROOT/probe"; printf 0; }
check_stall
""",
        ("/run/current",),
        lambda root: (root / "probe").read_text() == "dir-of-7",
    ),
    "launchfault_due": (
        r"""
printf 'launch fault: x\x00y\n' > "$HALT"
printf '7 2 9 n\n' > "$RUN_DIR/launch-fault"
launchfault_due
""",
        ("/run/halted",),
        lambda root: "issue 7 no longer holds a claim" in _log(root),
    ),
    "log_changed": (
        r"""
printf 'same\x00\n' > "$RUN_DIR/log-last-k"
log_changed k same
""",
        ("/run/log-last-k",),
        lambda root: "same" not in _log(root),
    ),
    "report_issue_notices": (
        r"""
printf 'Needs You.\x00 x' > "$RUN_DIR/log-last-notice-k1"
report_issue_notices '{"notices": [{"key": "k1", "text": "Needs You. x"}]}'
""",
        ("/run/log-last-notice-k1",),
        lambda root: not (root / "notified").exists(),
    ),
    "run_repair_session": (
        r"""
mkdir -p "$ROOT/wt"
repair_worktree() { printf '%s' "$ROOT/wt"; }
base_sync_repair() { BASE_SYNC_STATE=failed; }
repair_refuse() { printf '%s' "$3" > "$ROOT/refused"; }
repair_owned() { return 0; }
printf 'base is behind\x00 origin\n' > "$RUN_DIR/repair-k.base"
run_repair_session k main feature/x phase:100010
""",
        ("/run/repair-k.base",),
        lambda root: (
            (root / "refused").read_text()
            == "the base check failed: base is behind origin"
        ),
    ),
    "confirm_pending_reviews": (
        r"""
pending_review_lines() { printf '7\tfeature/x\t\n'; }
DRIVER_STUB_COORDINATION=other
MERGE_CHECK_MAX=5
printf '{"state": "WAITING", "blockers": [ab\x00cd]}\n' > "$RUN_DIR/phase-published-7.json"
confirm_pending_reviews ""
""",
        ("/run/phase-published-7.json",),
        lambda root: "phase 7 still waits: abcd (branch: feature/x)" in _log(root),
    ),
    "stop": (
        r"""
printf '7\x00\n' > "$CURRENT"
claim_read_fields() { CLAIM_NUMBER=5; CLAIM_ID=rsv-1; CLAIM_GEN=3; return 0; }
board_assert_owner() { return 0; }
stop
""",
        ("/run/current",),
        lambda root: (root / "run" / "stopped-claim").read_text() == "7\n",
    ),
    "release": (
        r"""
printf '7\x00\n' > "$CURRENT"
printf '%s\x00\n' "$$" > "$PIDFILE"
claim_read_fields() { CLAIM_NUMBER=7; CLAIM_ID=rsv-1; CLAIM_GEN=1; return 0; }
board_assert_owner() { return 0; }
record_phase_reservation() { return 0; }
release
""",
        ("/run/current", "/run/pid"),
        lambda root: (
            f"phase process {_pid(root)} is still running with no window" in _log(root)
        ),
    ),
    "repair_tick": (
        r"""
mkdir -p "$ROOT/argus/gitsync"
printf 'import json\nprint(json.dumps({"action": "unreadable", "message": "the record is unreadable"}))\n' > "$ROOT/argus/gitsync/repair_cli.py"
ARGUS="$ROOT/argus"
REPAIR_PIPELINE="$RUN_DIR/pipeline.json"; printf '{}\n' > "$REPAIR_PIPELINE"
REPAIR_HOLD_LAUNCH=1
repair_remote_head() { printf 'abc123'; }
printf 'the record is unreadable\x00' > "$RUN_DIR/log-last-repair-record-7"
repair_tick '{"awaiting_review": [{"pull_request": "https://example.test/pull/7", "branch": "feature/x", "draft": false}]}'
""",
        ("/run/log-last-repair-record-7",),
        lambda root: not (root / "notified").exists(),
    ),
    "notify_coordination_outage": (
        r"""
OUTAGE_STALE_SEC=60
mkdir -p "$RUN_DIR/coordination-outage"
printf '1000\x00\n' > "$RUN_DIR/coordination-outage-first-seen"
notify_coordination_outage "no answer"
""",
        ("/run/coordination-outage-first-seen",),
        lambda root: (
            "treating it as a new outage" in _log(root) and (root / "notified").exists()
        ),
    ),
    "release_group": (
        r"""
printf '7\n' > "$CURRENT"
printf 'a\x00b\nc' > "$GROUPFILE"
claim_read_fields() { CLAIM_NUMBER=7; CLAIM_ID=rsv-1; CLAIM_GEN=1; return 0; }
board_assert_owner() { return 0; }
record_phase_reservation() { return 0; }
phase_worktree_path() { printf '%s' "$ROOT/wt"; }
gitsync_clean() { :; }
phase_worktree_close() { :; }
without_stderr() { return 1; }
with_stderr() { return 0; }
release
""",
        (),
        lambda root: "returned the group for phase 7 to the queue [ab c]" in _log(root),
    ),
    "repair_issue_reads": (
        r"""
REPAIR_PIPELINE="$RUN_DIR/pipeline.json"; printf '{}\n' > "$REPAIR_PIPELINE"
REPAIR_HOLD_LAUNCH=1
issue_review_snapshot() { printf '%s' '{"notices": [{"key": "k1", "text": "Needs You. x"}]}'; }
printf 'Needs You.\x00 x' > "$RUN_DIR/log-last-notice-k1"
repair_issue_reads
""",
        ("/run/log-last-notice-k1",),
        lambda root: not (root / "notified").exists(),
    ),
    "issue_completed_hold": (
        r"""
ISSUE_PR_VERDICT_CMD=verdict_none
verdict_none() { printf none; }
run_dir_of() { :; }
printf 'Needs You. Issue #7 finished its run with no pull request. Argus starts no new run for it. Action: remove the claim label to retry.\x00' > "$RUN_DIR/log-last-notice-completed-7"
issue_completed_hold 7 x.md
""",
        ("/run/log-last-notice-completed-7",),
        lambda root: not (root / "notified").exists(),
    ),
    "group_branch_of": (
        r"""
GROUPBRANCH="$RUN_DIR/group-branch"
printf 'feature/x\x00\n' > "$GROUPBRANCH"
name="$(group_branch_of)"
printf '%s' "$name" > "$ROOT/branch"
""",
        ("/run/group-branch",),
        lambda root: (root / "branch").read_text() == "feature/x",
    ),
    "resume_fence_renew": (
        r"""
run_file_write() { return 1; }
printf '{"a":1}\x00\n' > "$RUN_DIR/claim-renew-7.json"
resume_fence_renew 7 rsv-1 3
""",
        (),
        lambda root: (
            '{"a":1}' in _log(root) and "renewal of phase 7 refused" in _log(root)
        ),
    ),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_a_run_file_read_drops_nul_bytes_before_the_capture(
    tmp_path: Path, case: str
) -> None:
    body, reads, passed = CASES[case]
    result = _shell(tmp_path, body)
    trace = (tmp_path / "xtrace").read_text(encoding="utf-8")
    assert "null byte" not in result.stderr, result.stderr
    for read in reads:
        assert read in trace, trace
    assert passed(tmp_path), (result.stdout, result.stderr, _log(tmp_path))
