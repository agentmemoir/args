# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""No git of the driver waits for ever on a remote or a credential prompt."""

import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from config_fixture import BASE, PHASES_LOCAL, write
from driver_maintenance_support import (
    DRIVER,
    REPAIR_WORKTREE,
    repair_checkout,
    shell,
)

# A git word, its global options, and a subcommand that asks a remote.
# ``remote_git`` is not a git word, so a bounded call does not match.
UNBOUNDED = re.compile(
    r'("\$CMD_GIT"|\$\{CMD_GIT:-git\}|(?<![\w$./{:-])git)'
    # The three forms of an option never start alike, so matching stays linear.
    r"( +-[Cc] +[^ ]+| +-[pP]| +--[\w=.-]+)*"
    r" +(fetch|pull|push|clone|ls-remote|remote +(update|show|prune)|submodule +update)\b"
)

# Never returns from a call that asks a remote; every other call is git's.
SILENT_REMOTE = """\
#!/bin/sh
for arg in "$@"; do
  case "$arg" in ls-remote|fetch|push) sleep 60 ;; esac
done
exec git "$@"
"""


def _stub(exec_dir: Path, text: str) -> Path:
    stub = exec_dir / "git-stub"
    stub.write_text(text, encoding="utf-8")
    stub.chmod(0o700)
    return stub


def test_every_remote_git_call_of_the_driver_has_a_time_limit() -> None:
    unbounded = [
        f"{path.name}: {line.strip()}"
        for path in sorted(DRIVER.glob("*.sh"))
        if "selftest" not in path.name
        for line in path.read_text("utf-8").replace("\\\n", " ").splitlines()
        if not line.lstrip().startswith("#") and UNBOUNDED.search(line)
    ]
    assert unbounded == []


def test_a_silent_remote_ends_the_tick_as_a_failed_read(
    tmp_path: Path, exec_dir: Path
) -> None:
    stub = _stub(exec_dir, SILENT_REMOTE)
    shell(
        tmp_path,
        f"""
CMD_GIT='{stub}'; ARGUS_REMOTE_GIT_TIMEOUT_S=1
REPAIR_PIPELINE="$TEST_ROOT/repair.yaml"; : >"$REPAIR_PIPELINE"
REPAIR_ATTEMPTS=1; REPAIR_WAIT=0; REPAIR_STOP=0; PENDING_PUBLISHED=0
# The tick runs under `||`, as drive calls it, so a failed call does not exit.
repair_tick "$(pending_review_snapshot)" || exit 1
log "stop=$REPAIR_STOP"
""",
    )
    events = (tmp_path / "events").read_text()
    assert "repair: could not read the head of feature/fixture" in events
    assert "stop=1" in events


def test_a_silent_remote_fails_the_rounds_fetch_and_push(
    tmp_path: Path, exec_dir: Path
) -> None:
    repo = repair_checkout(tmp_path, "/state\n")
    stub = _stub(exec_dir, SILENT_REMOTE)
    shell(
        tmp_path,
        REPAIR_WORKTREE
        + f"""
base_sync_repair() {{ BASE_SYNC_STATE=clean BASE_SYNC_NOTE=""; }}
glide_stub() {{ git commit -q --allow-empty -m repaired; }}
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
repair_worktree_add 7 feature/fixture
CMD_GIT='{stub}'; ARGUS_REMOTE_GIT_TIMEOUT_S=1; CMD_GLIDE=glide_stub
repair_worktree_add 8 feature/fixture || :
ARGUS_CONFIG_FILE=fixture.json REPAIR_PIPELINE=repair.yaml
( run_repair_session 7 task feature/fixture phase:100010 )
""",
    )
    events = (repo / "state/runs/.driver/events").read_text()
    assert "repair 8: could not fetch feature/fixture" in events
    assert "repair 7: could not push to feature/fixture" in events


def test_git_of_the_driver_cannot_ask_for_a_credential(
    tmp_path: Path, exec_dir: Path
) -> None:
    stub = _stub(
        exec_dir,
        '#!/bin/sh\necho "${GIT_TERMINAL_PROMPT-unset}" >>"$0.seen"\nexec git "$@"\n',
    )
    config = copy.deepcopy(BASE)
    config.update({"repo-root": ".", "phases": {**PHASES_LOCAL, "repo": "project"}})
    config["commands"].update({"python": sys.executable, "git": str(stub)})
    (tmp_path / "plans").mkdir()
    (tmp_path / "pipeline.yaml").write_text(
        "run_dir: runs/phase-{phase_number:06d}\n"
        "inputs:\n  phase_number: {type: int}\n  phase_file: {}\n"
    )
    path = write(tmp_path, json.dumps(config))
    env = {k: v for k, v in os.environ.items() if k != "GIT_TERMINAL_PROMPT"}
    result = subprocess.run(
        [
            "bash",
            str(DRIVER / "phase-driver.sh"),
            "--config",
            str(path),
            "--merge-check-only",
        ],
        cwd=tmp_path,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert set((exec_dir / "git-stub.seen").read_text().split()) == {"0"}
