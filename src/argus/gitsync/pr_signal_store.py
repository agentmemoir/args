# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The phase run folder's files for pull request signals: the last snapshot and two logs."""

import fcntl
import json
import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from argus.atomic_file import LockRefused, holds_name, open_append, open_lock

SNAPSHOT_FILE = "pr-signals.json"
EVENTS_FILE = "pr-signal-events.jsonl"
WRITES_FILE = "pr-signal-writes.jsonl"
LOCK_FILE = "pr-signals.lock"


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def read_snapshot(run_dir: Path) -> dict[str, Any] | None:
    """The last recorded snapshot, or None when none is readable."""
    try:
        data: Any = json.loads((run_dir / SNAPSHOT_FILE).read_text())
    except (OSError, ValueError):
        return None
    return cast("dict[str, Any]", data) if isinstance(data, dict) else None


def write_snapshot(run_dir: Path, snapshot: dict[str, Any]) -> None:
    """Replace the recorded snapshot in one step, so a reader never sees half of it."""
    path = run_dir / SNAPSHOT_FILE
    fd, name = tempfile.mkstemp(dir=run_dir, prefix=path.name + ".", suffix=".tmp")
    temp = Path(name)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def snapshot_lock(run_dir: Path) -> Generator[None, None, None]:
    """Hold the run folder's lock while a reader changes the signal files.

    Raises:
        LockRefused: The lock name is a link, or left the locked file.
    """
    path = run_dir / LOCK_FILE
    shown = f"{run_dir.name}/{LOCK_FILE}"
    with open_lock(path, shown) as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            if not holds_name(handle, path):
                raise LockRefused(f"lock file {shown} changed while it was locked")
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def append_log(run_dir: Path, name: str, rows: list[dict[str, Any]]) -> None:
    """Append one JSON line per row to a log in the run folder."""
    if not rows:
        return
    with open_append(run_dir / name) as log:
        for row in rows:
            log.write(json.dumps(row, sort_keys=True) + "\n")
