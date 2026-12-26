# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Replace a state file, add to a log, or open a lock file, never through a link."""

import errno
import os
import secrets
from pathlib import Path
from typing import TextIO

_APPEND_FLAGS = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW


class LockRefused(RuntimeError):
    """A lock file that must not be used. The text names it and says why."""


def replace_text(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` whole, so a reader never sees half of it.

    The temporary file beside it has a random name, and mode "x" creates it or
    fails, so a file or a link that is already in the folder is never written
    through. ``open`` also gives the file the mode of any new file, where
    ``tempfile.mkstemp`` would leave a state file only its owner can read.
    """
    temporary = path.with_name(f"{path.name}.{secrets.token_hex(8)}.tmp")
    handle = temporary.open("x", encoding="utf-8")
    try:
        with handle:
            handle.write(text)
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def open_append(path: Path) -> TextIO:
    """Open ``path`` to add to its end; a link there is replaced by a new file."""
    try:
        descriptor = os.open(path, _APPEND_FLAGS, 0o666)
    except OSError as exc:
        if exc.errno != errno.ELOOP:
            raise
        path.unlink(missing_ok=True)
        descriptor = os.open(path, _APPEND_FLAGS, 0o666)
    return os.fdopen(descriptor, "a", encoding="utf-8")


def open_lock(path: Path, shown: str) -> TextIO:
    """Open ``path`` to lock it. A lock file is never replaced or written through.

    ``shown`` names the lock without a host path.

    Raises:
        LockRefused: The name is a symbolic link. Its target is not opened or created.
    """
    try:
        descriptor = os.open(path, _APPEND_FLAGS, 0o666)
    except OSError as exc:
        if exc.errno != errno.ELOOP:
            raise
        raise LockRefused(
            f"lock file {shown} is a symbolic link; remove it and run again"
        ) from None
    return os.fdopen(descriptor, "a", encoding="utf-8")


def holds_name(handle: TextIO, path: Path) -> bool:
    """Whether the open file is still the one at ``path``; a link never is."""
    try:
        return os.path.samestat(os.fstat(handle.fileno()), path.lstat())
    except FileNotFoundError:
        return False
