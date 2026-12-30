# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The refs that mirror the board branch, so a lost board can be restored."""

import sys
from pathlib import Path

from args import conventions, legacy
from args.board.branch import _board_branch_exists
from args.board.core import (
    FETCH_TIMEOUT_S,
    CoordinationUnavailable,
    _safe_detail,
    _validate_branch,
)
from args.board.fetch_lock import fetch_serialized
from args.board.git import _git


def _branch_confirmed_absent(private: str | Path, remote: str, branch: str) -> bool:
    """Whether the remote answered and holds no board branch.

    ``ls-remote --exit-code`` answers 0 when the branch is there, and 2 when the
    remote answered with no such branch. Any other answer means the remote could
    not be asked. Only the second counts, so an unreachable board is never read
    as an empty one.
    """
    rc, _out, _err = _git(
        private,
        "ls-remote",
        "--exit-code",
        "--heads",
        remote,
        branch,
        timeout=FETCH_TIMEOUT_S,
    )
    return rc == 2


def board_never_created(private: str | Path, remote: str, branch: str) -> bool:
    """Whether the board was never created: no board branch and no backup either.

    A backup ref means the board existed and was deleted. That is a broken board,
    which must not read as an empty one and let a launch proceed while claims may
    still be held on the backup, so it stays a failure.
    """
    return all(
        _branch_confirmed_absent(private, remote, name)
        for name in (branch, _backup_branch(branch), _old_backup_branch(branch))
    )


def _backup_branch(branch: str) -> str:
    """The ref that mirrors the board branch, so a lost board can be restored.

    The board's only durable copy used to be the board branch itself, so
    deleting that branch deleted the board. Every board write advances this
    second ref, and a reseed reads it before it falls back to the integration
    branch. A configured ``board.backup-branch`` names it; otherwise the board
    branch's own name plus ``--args-backup``. The doubled hyphen keeps the
    name clear of a repository's ordinary branches.
    """
    configured = conventions.setting("board.backup-branch", None)
    if configured:
        return _validate_branch(configured)
    return f"{branch}--args-backup"


def _old_backup_branch(branch: str) -> str:
    """The default backup name of a v0.1.0 install."""
    return f"{branch}{legacy.BACKUP_SUFFIX}"


def _backup_source(private: str | Path, remote: str, branch: str) -> str | None:
    """The commit a reseed restores, or ``None`` when the remote has no backup.

    A v0.1.0 install wrote its own backup name. With both, the one that contains
    the other holds the newer board. Two that diverged are not guessed between.
    """
    names = dict.fromkeys((_backup_branch(branch), _old_backup_branch(branch)))
    found = {
        name: commit
        for name in names
        if (commit := _backup_commit(private, remote, name)) is not None
    }
    for commit in found.values():
        if all(
            _git(private, "merge-base", "--is-ancestor", other, commit)[0] == 0
            for other in found.values()
        ):
            return commit
    if found:
        raise CoordinationUnavailable(
            f"cannot seed coordination branch {branch!r}: the backups "
            f"{' and '.join(map(repr, found))} do not contain each other. Restore "
            f"{branch!r} by hand from the one that holds the claims."
        )
    return None


def _backup_commit(private: str | Path, remote: str, backup: str) -> str | None:
    """One backup ref's commit, or ``None`` when the remote does not hold it."""
    if not _board_branch_exists(private, remote, backup):
        return None
    remote_ref = f"refs/remotes/{remote}/{backup}"
    rc, _out, err = _git(
        private,
        "fetch",
        "--quiet",
        remote,
        f"+refs/heads/{backup}:{remote_ref}",
        timeout=FETCH_TIMEOUT_S,
    )
    if rc != 0:
        raise CoordinationUnavailable(
            f"cannot fetch coordination backup {backup!r}: {_safe_detail(err)}"
        )
    rc, commit, err = _git(private, "rev-parse", "--verify", remote_ref)
    if rc != 0 or not commit.strip():
        raise CoordinationUnavailable(
            f"cannot resolve coordination backup {backup!r}: "
            f"{_safe_detail(err or commit)}"
        )
    return commit.strip()


def _push_backup(private: str | Path, remote: str, branch: str, commit: str) -> None:
    """Advance the board's backup ref, or report why it could not.

    The board write has already succeeded, so a backup problem is reported to
    stderr and never raised: a stale backup must not fail the write it was
    meant to protect. The push is not forced, so a ref that exists but is not
    this board's backup is left untouched rather than overwritten.

    While the v0.1.0 default backup exists and no name is configured, it advances
    too, so a peer on v0.1.0 keeps a current backup.
    """
    _push_backup_ref(private, remote, _backup_branch(branch), commit)
    old = _old_backup_branch(branch)
    if conventions.setting("board.backup-branch", None):
        return
    try:
        held = _board_branch_exists(private, remote, old)
    except CoordinationUnavailable as exc:
        print(
            f"coordination backup ref {old!r} was not advanced: "
            f"{_safe_detail(str(exc))}",
            file=sys.stderr,
        )
        return
    if held:
        _push_backup_ref(private, remote, old, commit)


def _push_backup_ref(
    private: str | Path, remote: str, backup: str, commit: str
) -> None:
    try:
        rc, out, err = _git(
            private,
            "push",
            remote,
            f"{commit}:refs/heads/{backup}",
            timeout=FETCH_TIMEOUT_S,
        )
    except CoordinationUnavailable as exc:
        # A timeout or a missing git binary leaves ``_git`` by raising rather
        # than by returning a non-zero code. The board write already succeeded,
        # so the backup problem is reported here too and never propagates.
        print(
            f"coordination backup ref {backup!r} was not advanced: "
            f"{_safe_detail(str(exc))}",
            file=sys.stderr,
        )
        return
    if rc != 0:
        print(
            f"coordination backup ref {backup!r} was not advanced: "
            f"{_safe_detail(out or err)}",
            file=sys.stderr,
        )


def _backfill_backup(private: str | Path, remote: str, branch: str) -> None:
    """Give an existing board branch a backup ref if it has none yet.

    A board created before the backup existed gains one on its next explicit
    migration, rather than waiting for the next write.
    """
    backup = _backup_branch(branch)
    if _board_branch_exists(private, remote, backup):
        return
    remote_ref = f"refs/remotes/{remote}/{branch}"
    with fetch_serialized(private):
        rc, _out, _err = _git(
            private,
            "fetch",
            "--quiet",
            remote,
            f"+refs/heads/{branch}:{remote_ref}",
            timeout=FETCH_TIMEOUT_S,
        )
    if rc != 0:
        return
    rc, commit, _err = _git(private, "rev-parse", "--verify", remote_ref)
    if rc == 0 and commit.strip():
        _push_backup(private, remote, branch, commit.strip())


__all__ = [
    "_backfill_backup",
    "_backup_branch",
    "_backup_source",
    "_push_backup",
    "board_never_created",
]
