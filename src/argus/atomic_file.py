# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Replace a small state file in one step."""

import secrets
from pathlib import Path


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
