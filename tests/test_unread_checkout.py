# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A checkout that git cannot read stops the destination check."""

import re
import subprocess
from pathlib import Path

import pytest

from argus import conventions
from argus.board.core import CoordinationUnavailable
from argus.board.git import _assert_private_boundary  # pyright: ignore[reportPrivateUsage]
from argus.gitsync.git import ReadFailed
from argus.gitsync.sync import separation_reason


def _checkout(path: Path) -> Path:
    """A checkout whose one remote no other checkout shares."""
    for args in (
        ("init", "-q", str(path)),
        (
            "-C",
            str(path),
            "remote",
            "add",
            "origin",
            f"https://host.example/{path.name}",
        ),
    ):
        subprocess.run(["git", *args], check=True, timeout=30)
    return path


def _unreadable_git(exec_dir: Path, checkout: Path) -> str:
    """A git that fails every command in ``checkout``."""
    stub = exec_dir / "git"
    stub.write_text(
        '#!/bin/sh\ncase " $* " in\n'
        f'*" -C {checkout} "*) echo "fatal: cannot read" >&2; exit 128 ;;\n'
        'esac\nexec git "$@"\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)
    return str(stub)


@pytest.mark.parametrize(
    ("key", "absent"),
    [("board.repo", "phases.repo"), ("phases.repo", "board.repo")],
)
def test_a_peer_checkout_git_cannot_read_stops_the_sync_check(
    tmp_path: Path,
    exec_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    absent: str,
) -> None:
    public = _checkout(tmp_path.resolve() / "public")
    peer = _checkout(tmp_path.resolve() / "peer")
    settings = {
        "commands.git": _unreadable_git(exec_dir, peer),
        "repo-root": str(public),
        "driver.runs": str(tmp_path / "runs"),
        key: str(peer),
        # A folder that is not there is left out, so the refusal names the peer.
        absent: str(public / "absent"),
    }
    monkeypatch.setattr(conventions, "_settings", settings)

    with pytest.raises(ReadFailed, match=re.escape(f"in {peer} ")):
        separation_reason(public)


def test_a_public_checkout_git_cannot_read_stops_the_board_check(
    tmp_path: Path, exec_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    public = _checkout(tmp_path.resolve() / "public")
    private = _checkout(tmp_path.resolve() / "private")
    stub = _unreadable_git(exec_dir, public)
    monkeypatch.setattr(conventions, "_settings", {"commands.git": stub})

    with pytest.raises(CoordinationUnavailable, match="cannot read the remote URLs"):
        _assert_private_boundary(public, private)
