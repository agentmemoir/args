# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A run worktree that holds files in a submodule folder with no checkout is kept."""

from pathlib import Path

import pytest

from test_issue_tick import checkout, git
from test_phase_worktree import project, worktree

KEPT = "it holds files in a submodule folder that has no checkout"
UNREADABLE = "it holds a submodule folder with no checkout that cannot be read"


def add_submodule(tmp_path: Path, root: Path, name: str) -> None:
    """Commit a submodule called ``name`` to the main checkout and push it."""
    checkout(tmp_path / "lib.git", tmp_path / "lib", {"lib.txt": "lib\n"})
    git(
        root,
        "-c",
        "protocol.file.allow=always",
        "submodule",
        "add",
        "-q",
        str(tmp_path / "lib.git"),
        name,
    )
    git(root, "commit", "-q", "-m", "add a submodule")
    git(root, "push", "-q")


@pytest.mark.parametrize("name", ["sub", "sübmodule"])
def test_a_file_in_a_submodule_folder_with_no_checkout_keeps_the_worktree(
    tmp_path: Path, exec_dir: Path, name: str
) -> None:
    root, config = project(tmp_path, exec_dir)
    add_submodule(tmp_path, root, name)
    tree = Path(worktree(config, "open"))
    assert list((tree / name).iterdir()) == []
    (tree / name / "f").write_text("not committed\n", encoding="utf-8")
    assert git(tree, "status", "--porcelain", "--untracked-files=all") == ""
    assert worktree(config, "close").startswith(KEPT)
    assert (tree / name / "f").read_text(encoding="utf-8") == "not committed\n"


def test_an_empty_submodule_folder_with_no_checkout_is_still_removed(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    add_submodule(tmp_path, root, "sub")
    tree = Path(worktree(config, "open"))
    assert worktree(config, "close") == ""
    assert not tree.exists()


def test_an_unreadable_submodule_folder_keeps_the_worktree(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    add_submodule(tmp_path, root, "sub")
    tree = Path(worktree(config, "open"))
    (tree / "sub" / "f").write_text("not committed\n", encoding="utf-8")
    (tree / "sub").chmod(0o000)
    try:
        reason = worktree(config, "close")
    finally:
        (tree / "sub").chmod(0o755)
    assert reason.startswith(UNREADABLE)
    assert (tree / "sub" / "f").read_text(encoding="utf-8") == "not committed\n"
