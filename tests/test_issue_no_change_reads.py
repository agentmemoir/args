# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""What the no-change check reads: the base remote and the run's checkout."""

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from argus import conventions
from argus.gitsync import git as gitsync_git
from argus.issues.completed_run import checked_no_change_reason
from test_issue_no_change_notice import (
    BRANCH,
    OLD_TEXT,
    REASON,
    TASK,
    _config,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _hold,  # pyright: ignore[reportPrivateUsage]
    _run_folder,  # pyright: ignore[reportPrivateUsage]
    _worktree_run,  # pyright: ignore[reportPrivateUsage]
    checkout,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    git_settings,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)


@pytest.mark.parametrize(
    ("base_remote", "fork_remote"), [("origin", "fork"), ("upstream", "origin")]
)
def test_the_branch_of_the_main_checkout_does_not_pick_the_base_remote(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
    base_remote: str,
    fork_remote: str,
) -> None:
    fork, seed = tmp_path / "fork.git", tmp_path / "seed"
    _git(tmp_path, "clone", "-q", "--bare", str(tmp_path / "origin.git"), str(fork))
    _git(seed, "commit", "-q", "--allow-empty", "-m", "the base moves on")
    _git(seed, "push", "-q", str(tmp_path / "origin.git"), "main")
    _git(checkout, "checkout", "-q", "main")
    _git(checkout, "pull", "-q")
    _git(checkout, "branch", "-f", BRANCH, "main")
    if base_remote != "origin":
        _git(checkout, "remote", "rename", "origin", base_remote)
    _git(checkout, "remote", "add", "-f", fork_remote, str(fork))
    _git(checkout, "remote", "set-head", fork_remote, "main")
    _git(checkout, "checkout", "-q", "-b", "other", f"{fork_remote}/main")
    run = _run_folder(tmp_path, f"{REASON}\n")
    assert checked_no_change_reason(checkout, run, 315, TASK) == REASON


@pytest.mark.parametrize("switch", [["--detach"], ["-b", "elsewhere"]])
def test_an_unpushed_commit_off_the_issue_branch_refuses_the_reason(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
    switch: list[str],
) -> None:
    run, tree = _worktree_run(checkout, tmp_path)
    _git(tree, "checkout", "-q", *switch)
    _git(tree, "commit", "-q", "--allow-empty", "-m", "work")
    assert checked_no_change_reason(checkout, run, 315, TASK) == ""


@pytest.mark.parametrize(
    ("read", "cannot_run"),
    [
        (["rev-parse", "--show-toplevel"], True),
        (["rev-parse", "--show-toplevel"], False),
        (["rev-parse", "--abbrev-ref", "HEAD"], False),
    ],
    ids=["toplevel-cannot-run", "toplevel-fails", "branch-fails"],
)
def test_a_checkout_read_that_cannot_answer_gives_no_reason(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    read: list[str],
    cannot_run: bool,
) -> None:
    run, tree = _worktree_run(checkout, tmp_path)
    _git(checkout, "worktree", "remove", str(tree))
    if "--show-toplevel" in read:
        # Where the run worked is unknown, so this edit must be seen.
        (checkout / "scratch.txt").write_text("left over\n", encoding="utf-8")
    real: Callable[..., Any] = subprocess.run

    def answer(args: list[str], **kwargs: Any) -> Any:
        if args[3:] != read:
            return real(args, **kwargs)
        if cannot_run:
            raise OSError(5, "Input/output error")
        return subprocess.CompletedProcess(args, 128, "", "fatal")

    monkeypatch.setattr(gitsync_git.subprocess, "run", answer)
    assert checked_no_change_reason(checkout, run, 315, TASK) == ""


def test_an_unreadable_pipeline_file_does_not_hide_an_edit_in_the_main_checkout(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    _git(checkout, "checkout", "-q", "main")
    (checkout / ".git/info/exclude").write_text("/run/\n", encoding="utf-8")
    run = _run_folder(checkout, f"{REASON}\n")
    (checkout / "scratch.txt").write_text("left over\n", encoding="utf-8")
    conventions.configure_from_cli(["--config", str(_config(checkout, run, tmp_path))])
    (tmp_path / "pipeline.yaml").write_text("[", encoding="utf-8")
    assert checked_no_change_reason(checkout, run, 315, TASK) == ""


def test_a_run_state_in_no_work_tree_reads_the_main_checkout(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    _git(checkout, "checkout", "-q", "main")
    (checkout / "scratch.txt").write_text("left over\n", encoding="utf-8")
    run = _run_folder(tmp_path, f"{REASON}\n")
    assert checked_no_change_reason(checkout, run, 315, TASK) == ""


def test_a_worktree_that_cannot_be_read_gives_no_reason(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    run, tree = _worktree_run(checkout, tmp_path)
    (tree / "scratch.txt").write_text("left over\n", encoding="utf-8")
    (tree / ".git").unlink()
    (tree / ".git").symlink_to(".git")
    assert checked_no_change_reason(checkout, run, 315, TASK) == ""


def test_a_folder_that_git_cannot_read_gives_no_reason(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    """git status exits 0 and leaves out what it could not read."""
    locked = checkout / "locked"
    locked.mkdir()
    (locked / "new.txt").write_text("left over\n", encoding="utf-8")
    mode = locked.stat().st_mode
    locked.chmod(0)
    run = _run_folder(tmp_path, f"{REASON}\n")
    try:
        assert checked_no_change_reason(checkout, run, 315, TASK) == ""
    finally:
        locked.chmod(mode)


def test_an_edit_counts_when_the_configured_run_state_checkout_is_the_main_one(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    _git(checkout, "checkout", "-q", "main")
    (checkout / ".git/info/exclude").write_text("/vault/\n", encoding="utf-8")
    _git(tmp_path, "init", "-q", str(checkout / "vault"))
    run = _run_folder(checkout / "vault", f"{REASON}\n")
    (checkout / "scratch.txt").write_text("left over\n", encoding="utf-8")
    notes = _hold(checkout, run, "none", tmp_path, runstate={"repo": str(checkout)})
    assert notes == [OLD_TEXT]


def test_an_untracked_file_that_git_hides_refuses_the_reason(
    checkout: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    _git(checkout, "config", "status.showUntrackedFiles", "no")
    (checkout / "scratch.txt").write_text("left over\n", encoding="utf-8")
    run = _run_folder(tmp_path, f"{REASON}\n")
    assert checked_no_change_reason(checkout, run, 315, TASK) == ""
