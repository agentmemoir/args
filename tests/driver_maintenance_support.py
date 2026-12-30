# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Shared shell harness for driver maintenance tests."""

import os
import subprocess
import sys
from pathlib import Path

DRIVER = Path(__file__).resolve().parents[1] / "src/argus/driver"


def make_checkout(root: Path) -> None:
    """Make ``root`` the git checkout a driver run has, on its base branch."""
    if (root / ".git").exists():
        return
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    who = ["-c", "user.name=fixture", "-c", "user.email=fixture@example.test"]
    for args in (
        ["init", "-q", "-b", "main"],
        ["commit", "-qm", "base", "--allow-empty"],
    ):
        subprocess.run(["git", *who, *args], cwd=root, env=env, check=True, timeout=30)


def shell(tmp_path: Path, body: str) -> str:
    script = """
set -euo pipefail
for name in lib-driver-checkout lib-driver-drive lib-driver-control lib-driver-select lib-driver-group lib-driver-resume \
    lib-driver-select-flow lib-driver-issues lib-driver-config lib-driver-run lib-driver-fence \
    lib-driver-repair lib-driver-launchfault; do
  . "$TEST_DRIVER/$name.sh"
done
if [ -f "$TEST_DRIVER/lib-driver-maintenance.sh" ]; then
  . "$TEST_DRIVER/lib-driver-maintenance.sh"
fi
PYTHON="$TEST_PYTHON"
ARGUS="$TEST_DRIVER/.."
REPO="$TEST_ROOT"; RUN_DIR="$TEST_ROOT"
HALT="$RUN_DIR/halted"; HALT_RECORD="$RUN_DIR/halted.json"
CLAIM="$RUN_DIR/claim"; CURRENT="$RUN_DIR/current"
PIDFILE="$RUN_DIR/pid"; STALL="$RUN_DIR/stall"; LOCK="$RUN_DIR/lock"
GROUPFILE="$RUN_DIR/group"; GROUPBRANCH="$RUN_DIR/group-branch"
DRY_RUN=0; MERGE_CHECK_MAX=5; work_kind=phase; WORK_SOURCE=phases
ARGUS_CONFIG_ARGS=(--config fixture.json); GITSYNC_KIND_ARGS=(); WORK_SOURCE_FLAGS=()
PHASE_MACHINE_ID=fixture; SESSION=fixture
log() { printf '%s\\n' "$*" >>"$RUN_DIR/events"; }
log_changed() { shift; log "$*"; }
ts() { printf fixture-time; }
notify() { :; }
tmux_busy() { return 1; }
tmux_phase_window_alive() { return 1; }
tmux_session_exists() { return 1; }
tmux_set_title() { :; }
claim_renew() { :; }
# The shell harness has no board. A test that asserts a fence refusal overrides
# this with its own stub; every other stop in these cases is an owned one.
board_assert_owner() { return 0; }
# tests/test_pr_owner.py drives the real owner check.
repair_owned() { return 0; }
prune() { :; }
repair_due() { return 1; }
work_preflight() { return 0; }
_drive_choose_selection() { log SELECT; _DRIVE_RC=0; }
_drive_cut_branch() { log BRANCH; }
_drive_launch() { log LAUNCH; }
tidy_published_checkout() { log TIDY; }
# The run's worktree has its own tests; the steps here work in the checkout.
phase_worktree_open() { PHASE_WORKTREE="$REPO"; }
pending_review_snapshot() {
  printf '{"awaiting_review":[{"phase":"100010","branch":"feature/fixture","pull_request":"https://example.test/pull/1"}]}'
}
gate_group_pull_request() { log GATE; }
watch_signals_pull_request() { log SIGNALS; }
python_transport() {
  case "$1" in
    */gitsync/main.py)
      if [ "$PUBLICATION" = merged ]; then
        log PUBLISH
        printf '{"state":"PUBLISHED"}'
      else
        printf '{"state":"BLOCKED"}'
      fi
      ;;
    *) "$TEST_PYTHON" "$@" ;;
  esac
}
PYTHON=python_transport
PUBLICATION=open
"""
    result = subprocess.run(
        ["bash", "-c", script + body],
        cwd=tmp_path,
        env={
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "TEST_DRIVER": str(DRIVER),
            "TEST_ROOT": str(tmp_path),
            "TEST_PYTHON": sys.executable,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        },
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def git(*args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
    )


def repair_checkout(tmp_path: Path, ignore: str) -> Path:
    origin, repo = tmp_path / "origin.git", tmp_path / "repo"
    git("init", "-q", "--bare", str(origin))
    git("clone", "-q", str(origin), str(repo))
    (repo / ".gitignore").write_text(ignore, encoding="utf-8")
    git("-C", str(repo), "add", ".gitignore")
    git("-C", str(repo), "commit", "-qm", "base")
    git("-C", str(repo), "push", "-q", "origin", "HEAD:refs/heads/feature/fixture")
    (repo / "state/runs/.driver").mkdir(parents=True)
    return repo


REPAIR_WORKTREE = """
REPO="$TEST_ROOT/repo"; WF="$REPO/state/runs"; RUN_DIR="$WF/.driver"; CMD_GIT=git
notify() { log "NOTIFY $*"; }
"""
