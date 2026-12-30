# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Disk questions where an error is not an empty answer."""

import os
from collections.abc import Sequence
from pathlib import Path


def require_listable(folder: str | Path, patterns: Sequence[str]) -> None:
    """Raise OSError for a folder that a glob of ``patterns`` could not list.

    glob skips such a folder in silence. A missing folder, or a file in its
    place, holds nothing and is no error."""
    depth = max((len(Path(pattern).parts) for pattern in patterns), default=0)
    if any("**" in pattern for pattern in patterns):
        depth = 0

    def refuse(error: OSError) -> None:
        if not isinstance(error, (FileNotFoundError, NotADirectoryError)):
            raise error

    for at, folders, _ in os.walk(folder, onerror=refuse):
        if depth and len(Path(at).relative_to(folder).parts) + 1 >= depth:
            folders.clear()


def has_no_git_entry(folder: Path) -> bool:
    """True only when ``folder`` surely has no ``.git`` entry of its own."""
    try:
        (folder / ".git").lstat()
    except FileNotFoundError:
        return True
    except OSError:
        pass  # cannot tell, so it may be a checkout
    return False


def outside_every_checkout(folder: Path) -> bool:
    """True only when no ``.git`` entry is at or above ``folder``."""
    return all(has_no_git_entry(at) for at in (folder, *folder.parents))


def surely_no_checkout(folder: Path) -> bool:
    """True only when ``folder`` is missing or outside every checkout."""
    try:
        folder.stat()
    except FileNotFoundError:
        return True
    except OSError:
        pass  # cannot tell, so ask for the entry
    return outside_every_checkout(folder)
