# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A lock or append opens only a regular file, and an append keeps lines apart."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from argus.atomic_file import append_inside


def test_an_append_inside_ends_a_last_line_that_has_no_newline(tmp_path: Path) -> None:
    exclude = tmp_path / "exclude"
    exclude.write_text("*.log", encoding="utf-8")

    append_inside(exclude, "/state\n")
    append_inside(exclude, "/runs\n")

    assert exclude.read_text(encoding="utf-8") == "*.log\n/state\n/runs\n"


# A process of its own, so an open that waits on the pipe fails at its deadline.
@pytest.mark.parametrize(
    "call",
    [
        "atomic_file.open_lock(path, 'name')",
        "atomic_file.append_inside(path, 'line\\n')",
    ],
)
def test_a_named_pipe_is_refused_without_waiting(tmp_path: Path, call: str) -> None:
    pipe = tmp_path / "name.lock"
    os.mkfifo(pipe)
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from argus import atomic_file\n"
        "path = Path(sys.argv[1])\n"
        "try:\n"
        f"    {call}\n"
        "except atomic_file.LockRefused as exc:\n"
        "    print(exc)\n"
    )

    done = subprocess.run(  # noqa: S603 - argv list, no shell
        [sys.executable, "-c", code, str(pipe)],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert "is not a regular file" in done.stdout
