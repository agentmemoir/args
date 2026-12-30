# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The per-checkout lock that makes board fetches and pushes take turns."""

import fcntl
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from args import legacy
from args.atomic_file import LockRefused, holds_name, open_lock
from args.board.core import FETCH_TIMEOUT_S, CoordinationUnavailable
from args.board.git import _git

# A fetch and any other write to the board's remote-tracking reference race on one
# reference lock. A fetch reads the old value first, and a board push moves the
# reference after the remote has the new commit, so git refuses the fetch with "cannot
# lock ref". One lock per board checkout covers each fetch, the read of its reference,
# and each board push. A lock that stays busy past the fetch timeout fails closed.
FETCH_LOCK_NAME = "args-board-fetch.lock"
FETCH_LOCK_POLL_S = 0.05


def _fetch_lock_file(private: str | Path) -> Path:
    """The lock file in the board checkout's git directory, shared by its worktrees."""
    rc, out, _err = _git(private, "rev-parse", "--git-common-dir")
    if rc != 0 or not out.strip():
        raise CoordinationUnavailable("the board checkout has no git directory to lock")
    return Path(private, out.strip(), FETCH_LOCK_NAME)


@contextmanager
def _locked(lock_path: Path, deadline: float) -> Generator[None]:
    """Hold one lock file of the board checkout, waiting until the deadline for it."""
    shown = f"{lock_path.name} in the board's git directory"
    try:
        opened = open_lock(lock_path, shown)
    except LockRefused as exc:
        raise CoordinationUnavailable(str(exc)) from None
    with opened as handle:
        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise CoordinationUnavailable(
                        "another process holds the board fetch lock; no fetch was made"
                    ) from None
                time.sleep(FETCH_LOCK_POLL_S)
        try:
            if not holds_name(handle, lock_path):
                raise CoordinationUnavailable(
                    f"lock file {shown} changed while it was locked; no fetch was made"
                )
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def fetch_serialized(private: str | Path, *, wait: bool = True) -> Generator[None]:
    """Hold the checkout's fetch lock, waiting at most one fetch timeout for it.

    With wait=False the lock is tried once. A caller that must not queue behind a
    running fetch, such as a stop, then fails closed at once.

    A v0.1.0 install takes the old lock name, so that one is taken first and both
    are held.
    """
    lock_path = _fetch_lock_file(private)
    deadline = time.monotonic() + (FETCH_TIMEOUT_S if wait else 0.0)
    old = lock_path.with_name(legacy.BOARD_FETCH_LOCK)
    with _locked(old, deadline), _locked(lock_path, deadline):
        yield
