# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""What a v0.1.0 install left behind: worktrees, comments, variables and crontab."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from args import legacy, schedule_check
from args.worktree_record import RECORD_NAME, home_checkout
from issues_fixture import comment_row, fixture_update
from no_change_fixture import Case
from no_change_fixture import case as case  # noqa: F401
from test_issue_tick import git
from test_phase_worktree import project, worktree

DRIVER = Path(__file__).resolve().parents[1] / "src/args/driver"


def _shell(script: str, **env: str) -> str:
    done = subprocess.run(
        ["bash", "-u", "-c", script, "bash", str(DRIVER)],
        env={"PATH": os.environ["PATH"], **env},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_a_halted_v010_worktree_is_resumed_and_closed_in_place(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    new = Path(worktree(config, "open"))
    old = root.resolve() / legacy.WORKTREES / new.name
    old.parent.mkdir()
    git(root, "worktree", "move", str(new), str(old))
    gitdir = Path(git(old, "rev-parse", "--absolute-git-dir").strip())
    (gitdir / RECORD_NAME).rename(gitdir / legacy.WORKTREE_RECORD)
    (old / "loose.txt").write_text("not committed\n", encoding="utf-8")
    # Publication finds the main checkout, and resume takes the same folder.
    assert home_checkout(old) == root.resolve()
    assert worktree(config, "path") == str(old)
    assert worktree(config, "open") == str(old)
    assert not new.exists()
    (old / "loose.txt").unlink()
    assert worktree(config, "close") == ""
    assert not old.exists()


def test_a_v010_no_change_comment_counts_as_posted(case: Case) -> None:
    fixture_update(case.github, mode="close-failure")
    case.tick()
    first = case.closes()[0]
    body = first[first.index("--comment") + 1]
    assert "<!-- args-no-change:" in body
    old = body.replace("args-no-change", legacy.NO_CHANGE_MARKER)
    fixture_update(case.github, pages=[[comment_row(1, old)]], mode=None)
    case.pass_time(3600)
    case.tick()
    assert len(case.closes()) == 2 and "--comment" not in case.closes()[1]


@pytest.mark.parametrize(
    "name", ["FENCE_TIMEOUT_S", "REMOTE_GIT_TIMEOUT_S", "JOB_RETRIES"]
)
def test_a_v010_variable_applies_only_when_the_new_one_is_unset(name: str) -> None:
    # The order of phase-driver.sh: the fallback comes before any default.
    script = (
        '. "$1/lib-driver-lockfree.sh"; . "$1/lib-driver-fence.sh"\n'
        f'printf %s "$ARGS_{name}"'
    )
    old = f"{legacy.COMMAND.upper()}_{name}"
    assert _shell(script, **{old: "7"}) == "7"
    assert _shell(script, **{old: "7", f"ARGS_{name}": "9"}) == "9"


def test_stage_processes_get_the_four_variables_under_both_names() -> None:
    out = _shell(
        '. "$1/lib-driver-legacy.sh"\n'
        "driver_legacy_stage_run cfg.json /bin/git env\n"
        "driver_legacy_env_pairs ISSUES_REPO owner/repo\n"
    )
    old = legacy.COMMAND.upper()
    for name, value in (("CONFIG_FILE", "cfg.json"), ("GIT", "/bin/git")):
        assert f"ARGS_{name}={value}\n" in out and f"{old}_{name}={value}\n" in out
    assert out.endswith(f" ARGS_ISSUES_REPO=owner/repo {old}_ISSUES_REPO=owner/repo")


def test_a_crontab_line_of_the_removed_command_is_no_schedule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "config.json"
    old = f"*/5 * * * * /opt/{legacy.COMMAND} --config {config}\n"
    new = f"*/5 * * * * /opt/{legacy.COMMAND}/bin/args --config {config}\n"
    assert not schedule_check.runs_config(old, config)
    assert schedule_check.runs_config(new, config)
    monkeypatch.setattr(schedule_check, "read_crontab", lambda: ("read", old))
    said = schedule_check.report(config, tmp_path, "/opt/args")
    assert said.startswith("Needs You.") and f"/opt/args --config {config}" in said
