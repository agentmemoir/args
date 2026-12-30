# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The v0.1.0 names on the board: the fetch lock and the backup branch."""

from __future__ import annotations

import fcntl
from pathlib import Path

import pytest

from args import legacy
from args.board import fetch_lock
from args.board.backup import board_never_created
from args.board.core import CoordinationUnavailable
from args.board.git import _git
from args.board.selftest_fixture import _git_test_repo
from args.board.state import _empty_state
from args.board.store import ReservationStore
from test_board_branch import (
    BACKUP,
    BRANCH,
    _configure,  # pyright: ignore[reportPrivateUsage]
    _ref_commit,  # pyright: ignore[reportPrivateUsage]
    git_exe,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)

OLD_BACKUP = f"{BRANCH}{legacy.BACKUP_SUFFIX}"


def _free(path: Path) -> bool:
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


def test_a_fetch_holds_the_old_lock_and_the_new_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def git_dir(*_args: object) -> tuple[int, str, str]:
        return 0, ".git", ""

    monkeypatch.setattr(fetch_lock, "_git", git_dir)
    (tmp_path / ".git").mkdir()
    old = tmp_path / ".git" / legacy.BOARD_FETCH_LOCK
    new = tmp_path / ".git" / fetch_lock.FETCH_LOCK_NAME
    with fetch_lock.fetch_serialized(tmp_path):
        assert not _free(old) and not _free(new)
    assert _free(old) and _free(new)
    # A v0.1.0 fetch holds only the old name, and that is enough to refuse.
    with old.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        with (
            pytest.raises(CoordinationUnavailable, match="holds the board fetch"),
            fetch_lock.fetch_serialized(tmp_path, wait=False),
        ):
            pytest.fail("the fetch ran beside a v0.1.0 fetch")


def _lost_board(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git: str, name: str
) -> tuple[ReservationStore, Path, Path, str]:
    """A board with one claim, whose branch and new backup are gone.

    Only the v0.1.0 backup is left, as a v0.1.0 install had written it.
    """
    project = _configure(tmp_path, monkeypatch, git, f"{name}-client-1")
    remote, clients = _git_test_repo(tmp_path, name, initial_state=_empty_state())
    store = ReservationStore(project)
    assert store.migrate_board() is True
    store.reserve(100020, "server-01")
    commit = _ref_commit(remote, f"refs/heads/{BRANCH}")
    assert commit is not None
    assert _git(remote, "update-ref", f"refs/heads/{OLD_BACKUP}", commit)[0] == 0
    for gone in (BRANCH, BACKUP):
        assert _git(remote, "update-ref", "-d", f"refs/heads/{gone}")[0] == 0
    return store, remote, clients[0], commit


def test_a_reseed_from_only_the_old_backup_keeps_the_claims(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_exe: str,  # noqa: F811
) -> None:
    store, remote, _client, _commit = _lost_board(
        tmp_path, monkeypatch, git_exe, "old-backup"
    )
    # The board is not an empty one while the old backup is there.
    assert not board_never_created(store.private, "origin", BRANCH)
    assert store.migrate_board() is True
    assert "100020" in store.read()[0]["phases"]
    # A peer on v0.1.0 keeps a current backup: each write advances both.
    store.reserve(100021, "server-01")
    head = _ref_commit(remote, f"refs/heads/{BRANCH}")
    assert _ref_commit(remote, f"refs/heads/{BACKUP}") == head
    assert _ref_commit(remote, f"refs/heads/{OLD_BACKUP}") == head


def test_a_configured_backup_name_leaves_the_old_backup_alone(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_exe: str,  # noqa: F811
) -> None:
    project = _configure(
        tmp_path, monkeypatch, git_exe, "kept-client-1", backup_branch="kept"
    )
    remote, _clients = _git_test_repo(tmp_path, "kept", initial_state=_empty_state())
    seed = _ref_commit(remote, "refs/heads/master")
    assert seed is not None
    assert _git(remote, "update-ref", f"refs/heads/{OLD_BACKUP}", seed)[0] == 0
    store = ReservationStore(project)
    store.migrate_board()
    store.reserve(100022, "server-01")
    assert _ref_commit(remote, f"refs/heads/{OLD_BACKUP}") == seed


def _commit_on(client: Path, remote_branch: str, *parents: str) -> str:
    """Put a commit with the given parents on the remote branch."""
    flags = [flag for parent in parents for flag in ("-p", parent)]
    rc, commit, err = _git(client, "commit-tree", "HEAD^{tree}", "-m", "x", *flags)
    assert rc == 0, err
    push = (
        "push",
        "-q",
        "-f",
        "origin",
        f"{commit.strip()}:refs/heads/{remote_branch}",
    )
    assert _git(client, *push)[0] == 0
    return commit.strip()


@pytest.mark.parametrize("newer", [OLD_BACKUP, BACKUP])
def test_a_reseed_takes_the_backup_that_contains_the_other(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_exe: str,  # noqa: F811
    newer: str,
) -> None:
    store, remote, client, commit = _lost_board(
        tmp_path, monkeypatch, git_exe, "contains"
    )
    assert _git(client, "fetch", "-q", "origin", OLD_BACKUP)[0] == 0
    for name in (BACKUP, OLD_BACKUP):
        assert (
            _git(client, "push", "-q", "origin", f"{commit}:refs/heads/{name}")[0] == 0
        )
    ahead = _commit_on(client, newer, commit)
    assert store.migrate_board() is True
    assert _ref_commit(remote, f"refs/heads/{BRANCH}") == ahead


def test_backups_that_diverged_stop_the_reseed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_exe: str,  # noqa: F811
) -> None:
    store, remote, client, _commit = _lost_board(
        tmp_path, monkeypatch, git_exe, "diverged"
    )
    assert _git(client, "fetch", "-q", "origin", OLD_BACKUP)[0] == 0
    _commit_on(client, BACKUP)
    with pytest.raises(CoordinationUnavailable, match="do not contain each other"):
        store.migrate_board()
    assert _ref_commit(remote, f"refs/heads/{BRANCH}") is None
