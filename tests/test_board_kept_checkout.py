# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A board commit the remote did not take stays readable after the sweep.

The push is refused, or it times out and no answer says whether the remote has it.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from argus import conventions
from argus.board import filecommit
from argus.board.core import WORKTREE_PREFIX, CoordinationUnavailable
from argus.board.git import _git
from argus.board.selftest_fixture import _git_test_repo
from argus.board.store import ReservationStore
from argus.board.worktree import (
    _detached_worktree,  # pyright: ignore[reportPrivateUsage]
    sweep_stale_worktrees,
)

KEPT = "refs/argus/coordination-kept"


@pytest.fixture
def refusing_board(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[ReservationStore, Path, Path]:
    """A board whose remote refuses every push, with its own temporary folder."""
    git = shutil.which("git")
    assert git is not None
    root = tmp_path / "root"
    temp = tmp_path / "temp"
    root.mkdir()
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    monkeypatch.setattr(
        conventions,
        "_settings",
        {
            "repo-root": root,
            "board.repo": tmp_path / "kept-client-1",
            "board.branch": "lease-board",
            "board.remote": "origin",
            "board.file": "coordination/phases.json",
            "commands.git": git,
        },
    )
    remote, clients = _git_test_repo(tmp_path, "kept")
    store = ReservationStore(root, private_repo=clients[0])
    store.migrate_board()
    assert _git(remote, "config", "receive.hideRefs", "refs/heads")[0] == 0
    return store, clients[0], temp


def _refused_reserve(store: ReservationStore, temp: Path) -> str:
    """Reserve against the refusing remote and give the kept checkout's commit."""
    with pytest.raises(CoordinationUnavailable, match="push failed"):
        store.reserve("100010", "machine-one")
    (kept,) = temp.glob(f"{WORKTREE_PREFIX}*")
    rc, commit, _ = _git(kept / "checkout", "rev-parse", "HEAD")
    assert rc == 0
    return commit


def test_a_kept_commit_is_readable_after_the_sweep(
    refusing_board: tuple[ReservationStore, Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    store, private, temp = refusing_board
    commit = _refused_reserve(store, temp)

    assert sweep_stale_worktrees(age_s=0, root=temp)[0] == 1
    # What git's own housekeeping does later: drop every commit nothing names.
    assert _git(private, "worktree", "prune")[0] == 0
    assert _git(private, "gc", "--quiet", "--prune=now")[0] == 0

    rc, _, err = _git(private, "cat-file", "-e", f"{commit}^{{commit}}")
    assert rc == 0, f"the kept commit is gone: {err}"
    assert "100010" in _git(private, "show", f"{commit}:coordination/phases.json")[1]
    named = re.search(rf"{KEPT}/[\w.-]+", capsys.readouterr().err)
    assert named is not None
    assert _git(private, "rev-parse", named.group())[1] == commit


def test_a_ref_that_cannot_be_saved_is_reported(
    refusing_board: tuple[ReservationStore, Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    store, private, temp = refusing_board
    # A ref at the folder's name stops git from creating any ref under it.
    assert _git(private, "update-ref", KEPT, "HEAD")[0] == 0

    _refused_reserve(store, temp)

    said = capsys.readouterr().err
    assert "could not be saved on a ref" in said
    assert f"{KEPT}/" not in said.split("could not be saved on a ref")[0]


def _claim(store: ReservationStore, _private: Path) -> None:
    store.reserve("100010", "machine-one")


def _add_a_note(store: ReservationStore, private: Path) -> None:
    def write(checkout: Path) -> bool:
        (checkout / "note.txt").write_text("note\n")
        return True

    filecommit.file_transaction(
        private, "origin", store.branch, ["note.txt"], write, "add a note"
    )


@pytest.mark.parametrize("transaction", [_claim, _add_a_note])
def test_a_commit_whose_push_times_out_is_readable_after_the_sweep(
    refusing_board: tuple[ReservationStore, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    transaction: Callable[[ReservationStore, Path], None],
) -> None:
    store, private, temp = refusing_board
    pushed: list[str] = []
    run: Callable[..., Any] = subprocess.run

    def push_times_out(command: list[str], **options: Any) -> Any:
        if "push" in command:
            checkout = command[command.index("-C") + 1]
            pushed.append(_git(checkout, "rev-parse", "HEAD")[1])
            raise subprocess.TimeoutExpired(command, options["timeout"])
        return run(command, **options)

    monkeypatch.setattr(subprocess, "run", push_times_out)

    with pytest.raises(CoordinationUnavailable, match="timed out"):
        transaction(store, private)

    named = re.search(rf"{KEPT}/[\w.-]+", capsys.readouterr().err)
    assert named is not None, "no ref is named for the commit"
    sweep_stale_worktrees(age_s=0, root=temp)
    assert _git(private, "worktree", "prune")[0] == 0
    assert _git(private, "gc", "--quiet", "--prune=now")[0] == 0
    (commit,) = pushed
    assert _git(private, "rev-parse", named.group())[1] == commit
    assert _git(private, "cat-file", "-e", f"{commit}^{{commit}}")[0] == 0


def test_a_forced_removal_leaves_the_record_of_another_worktree(
    refusing_board: tuple[ReservationStore, Path, Path], tmp_path: Path
) -> None:
    _store, private, _temp = refusing_board
    own = tmp_path / "own"
    assert _git(private, "worktree", "add", "--detach", str(own), "HEAD")[0] == 0
    shutil.rmtree(own)

    # An ordinary removal refuses a dirty checkout, so the forced one runs.
    with _detached_worktree(private, "HEAD") as checkout:
        (checkout.path / "dirt").write_text("x\n", encoding="utf-8")

    assert not checkout.path.exists()
    assert str(own.resolve()) in _git(private, "worktree", "list", "--porcelain")[1]
