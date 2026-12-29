# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A run worktree is made or removed only on a whole read (#487)."""

import json
import subprocess
import sys
from pathlib import Path

from test_issue_tick import ROOT
from test_phase_worktree import PIPELINE, project, run, worktree


def _worktree_cli(
    config: Path, action: str, *flags: str
) -> subprocess.CompletedProcess[str]:
    return run(
        config,
        sys.executable,
        "-P",
        str(ROOT / "src/argus/phase_worktree.py"),
        action,
        "--config",
        str(config),
        "--root",
        str(config.parent / "root"),
        *flags,
    )


def test_closing_keeps_a_worktree_that_git_cannot_read_whole(
    tmp_path: Path, exec_dir: Path
) -> None:
    _root, config = project(tmp_path, exec_dir)
    tree = Path(worktree(config, "open"))
    locked = tree / "locked"
    locked.mkdir()
    (locked / "new.txt").write_text("left over\n", encoding="utf-8")
    locked.chmod(0)
    try:
        done = _worktree_cli(config, "close", "--phase", "100001")
    finally:
        locked.chmod(0o700)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "could not open directory 'locked/'" in done.stderr
    assert (tree / "a.txt").exists()


def test_an_issue_run_with_run_state_in_the_checkout_gets_no_worktree(
    tmp_path: Path, exec_dir: Path
) -> None:
    """An issue has no phase file, so the required file input needs its task file."""
    root, config = project(tmp_path, exec_dir)
    flow = root / "data/flow.yaml"
    flow.write_text(PIPELINE.replace("data/runs/", "runs/"), encoding="utf-8")
    tasks = root / "data/tasks"
    tasks.mkdir()
    (tasks / "issue-000007.md").write_text("# Task\n", encoding="utf-8")
    document = json.loads(config.read_text(encoding="utf-8"))
    document["driver"]["provider"] = "issues"
    document["board"]["issues-file"] = "coordination/issues.json"
    document["commands"]["gh"] = "gh"
    document["issues"] = {
        "repo": "example/project",
        "label-groups": {
            "type": {"labels": ["bug"], "cardinality": "one"},
            "difficulty": {"labels": ["difficulty:easy"], "cardinality": "one"},
        },
        "difficulty-order": ["difficulty:easy"],
        "preference": "easiest",
        "task-dir": str(tasks),
    }
    config.write_text(json.dumps(document), encoding="utf-8")
    done = _worktree_cli(config, "open", "--kind", "issue", "--phase", "7")
    assert done.stdout.strip() == str(root.resolve()), done.stdout + done.stderr
    assert "no worktree is used" in done.stderr
    assert not (root / ".argus-worktrees").exists()
