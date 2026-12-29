# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Replace a state file, add to a log, or open a lock file, never through a link."""

import errno
import os
import secrets
import stat
from pathlib import Path
from typing import TextIO

_APPEND_FLAGS = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW
# For a lock file, and for a file whose last byte is read. Read and write, so the
# open of a named pipe returns at once and the check on its type can refuse it.
_REGULAR_FLAGS = os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW


class LockRefused(RuntimeError):
    """A lock file that must not be used. The text names it and says why."""


def _require_regular(descriptor: int, refusal: str) -> None:
    """Close ``descriptor`` and refuse unless it is a regular file."""
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        raise LockRefused(refusal)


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
        LockRefused: The name is a symbolic link, whose target is not opened or
            created, or what is there is not a regular file.
    """
    try:
        descriptor = os.open(path, _REGULAR_FLAGS, 0o666)
    except OSError as exc:
        if exc.errno != errno.ELOOP:
            raise
        raise LockRefused(
            f"lock file {shown} is a symbolic link; remove it and run again"
        ) from None
    _require_regular(
        descriptor, f"lock file {shown} is not a regular file; remove it and run again"
    )
    return os.fdopen(descriptor, "a", encoding="utf-8")


def append_inside(path: Path, line: str) -> None:
    """Append one line to the regular file at ``path``, never through a link.

    A last line with no newline is ended first, so the new line stays its own.

    The folder is opened before the file inside it, and each open refuses a
    symbolic link, so a link at either name is never followed: nothing is read,
    created or written through one.

    Raises:
        LockRefused: The folder or the file is a symbolic link, or the file is
            not a regular file. The text names what refused, without a host path.
    """
    try:
        folder = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        if not path.parent.is_symlink():
            raise
        raise LockRefused(
            f"{path.parent.name} is a symbolic link, which Argus does not write through"
        ) from exc
    try:
        try:
            descriptor = os.open(path.name, _REGULAR_FLAGS, 0o666, dir_fd=folder)
        except OSError as exc:
            if exc.errno != errno.ELOOP:
                raise
            raise LockRefused(
                f"{path.parent.name}/{path.name} is a symbolic link, "
                "which Argus does not write through"
            ) from None
    finally:
        os.close(folder)
    _require_regular(
        descriptor, f"{path.parent.name}/{path.name} is not a regular file"
    )
    size = os.fstat(descriptor).st_size
    if size and os.pread(descriptor, 1, size - 1) != b"\n":
        line = f"\n{line}"
    with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
        handle.write(line)


def holds_name(handle: TextIO, path: Path) -> bool:
    """Whether the open file is still the one at ``path``; a link never is."""
    try:
        return os.path.samestat(os.fstat(handle.fileno()), path.lstat())
    except FileNotFoundError:
        return False
