# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A failed hooks backup leaves no folder behind, also with read-only folders."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from argus import hooks_setup


@pytest.mark.parametrize("locked", [".", "sub"])
def test_a_failed_copy_of_a_read_only_folder_leaves_no_folder(
    tmp_path: Path, locked: str
) -> None:
    hooks = tmp_path / "hooks"
    (hooks / "sub").mkdir(parents=True)
    outside = tmp_path / "shared"
    outside.mkdir()
    (hooks / "linked").symlink_to(outside)
    (hooks / locked / "hook").write_text("", encoding="utf-8")  # keeps the copy full
    os.mkfifo(hooks / locked / "pipe")  # a pipe cannot be copied
    read_only = [outside, hooks / locked]
    for folder in read_only:
        folder.chmod(folder.stat().st_mode & ~0o222)
    try:
        with pytest.raises(OSError):
            hooks_setup.back_up(hooks, tmp_path)

        assert list((tmp_path / "hooks-backup").iterdir()) == []
        assert not outside.stat().st_mode & 0o222
    finally:
        for folder in read_only:
            folder.chmod(folder.stat().st_mode | stat.S_IWUSR)
