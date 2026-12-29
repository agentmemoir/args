# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A commit the remote refused stays readable after the sweep removes its checkout."""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

import pytest

from argus import conventions
from argus.board.core import WORKTREE_PREFIX, CoordinationUnavailable
from argus.board.git import _git
from argus.board.selftest_fixture import _git_test_repo
from argus.board.store import ReservationStore
from argus.board.worktree import sweep_stale_worktrees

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
