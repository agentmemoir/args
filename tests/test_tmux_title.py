# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The terminal title is plain text, whatever characters it holds."""

import os
import pty
import select
import shlex
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from argus.exec_tempdir import exec_tempdir

DRIVER = Path(__file__).resolve().parents[1] / "src/argus/driver"
SESSION = "ar-title"


def _read_until(fd: int, wanted: bytes, seconds: float = 20.0) -> bytes:
    seen = b""
    deadline = time.monotonic() + seconds
    while wanted not in seen and time.monotonic() < deadline:
        if select.select([fd], [], [], 0.1)[0]:
            seen += os.read(fd, 65536)
    return seen


def test_a_title_reaches_the_terminal_as_literal_text(tmp_path: Path) -> None:
    binary = shutil.which("tmux")
    if binary is None:
        pytest.skip("tmux is needed to expand the title")
    ran = tmp_path / "ran"
    title = f"HALTED - #(touch {ran}) #{{session_name}} 50%Y \x1b]0;x\x07 \x9b31m end"
    shown = f"HALTED - #(touch {ran}) #{{session_name}} 50%Y  ]0;x   31m end"
    scratch = exec_tempdir(purpose="a tmux server socket")
    tmux = [binary, "-S", str(Path(scratch.name) / "s"), "-f", "/dev/null"]
    env = {k: v for k, v in os.environ.items() if k != "TMUX"} | {"TERM": "xterm"}
    # The locale cron gives the driver.
    env["LC_ALL"] = "C"
    script = (
        f'SESSION={SESSION}; . "$1"; TMUX_BIN=private\n'
        f'private() {{ {shlex.join(tmux)} "$@"; }}\n'
        "private new-session -d -s $SESSION cat || exit 3\n"
        'private set-option -t $SESSION set-titles on; tmux_set_title "$2"\n'
    )
    master, terminal = pty.openpty()
    client = None
    try:
        subprocess.run(
            ["bash", "-c", script, "bash", str(DRIVER / "phase-tmux.sh"), title],
            env=env,
            check=True,
            timeout=30,
        )
        client = subprocess.Popen(
            [*tmux, "attach-session", "-t", SESSION],
            stdin=terminal,
            stdout=terminal,
            stderr=terminal,
            env=env,
            start_new_session=True,
        )
        seen = _read_until(master, b" end")
        assert shown.encode() in seen, seen
        assert not ran.exists()
    finally:
        subprocess.run([*tmux, "kill-server"], env=env, timeout=30, check=False)
        if client is not None:
            client.wait(timeout=30)
        os.close(terminal)
        os.close(master)
        scratch.cleanup()
