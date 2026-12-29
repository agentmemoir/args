# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The idle pane shows text from run files as plain text."""

import copy
import json
import os
import signal
import subprocess
import time
from pathlib import Path

from config_fixture import BASE, write

SCRIPT = Path(__file__).resolve().parents[1] / "src/argus/driver/phase-tmux-idle.sh"
# A failure bound, not a speed claim.
DEADLINE = 15.0
# The sequences the script writes itself: clear, bold, reset, the two banners.
OWN = (b"\x1b[H\x1b[2J", b"\x1b[1m", b"\x1b[0m", b"\x1b[1;41;97m", b"\x1b[1;32m")
# Controls of each kind, with the eight-bit introducer raw and encoded.
CONTROLS = b"\x1b]0;t\x07\x1b[2J\x1bPq\x1b\\\xc2\x9b31m\x9b31m\r\x08\x7f\x00"


def _first_screen(config: Path, out: Path, wanted: bytes) -> bytes:
    hidden = ("TERM", "TMUX", "TMUX_PANE")
    env = {k: v for k, v in os.environ.items() if k not in hidden}
    with out.open("wb") as screen:
        watcher = subprocess.Popen(
            ["bash", str(SCRIPT), "--config", str(config)],
            stdout=screen,
            stderr=subprocess.STDOUT,
            env=env,
            start_new_session=True,
        )
    try:
        end = time.monotonic() + DEADLINE
        while wanted not in out.read_bytes() and time.monotonic() < end:
            time.sleep(0.05)
    finally:
        os.killpg(watcher.pid, signal.SIGKILL)
        watcher.wait(timeout=DEADLINE)
    return out.read_bytes()


def test_run_file_text_reaches_the_pane_as_plain_text(tmp_path: Path) -> None:
    (tmp_path / "project").mkdir()
    document = copy.deepcopy(BASE)
    document["tmux"]["refresh"] = 60
    config = write(tmp_path, json.dumps(document))
    state = tmp_path / "runs" / "state"
    state.mkdir(parents=True)
    (state / "halted").write_bytes(b"halt " + CONTROLS + b"reason\n")
    (state / "stalled").write_bytes(b"stall " + CONTROLS + b"note\n")
    (state / "current").write_bytes(b"cur " + CONTROLS + b"phase\n")
    (state / "driver.log").write_bytes(
        b"t0 HALTED " + CONTROLS + b"result\n"
        b"t1 first " + CONTROLS + b"line\n"
        b"t2 caf\xc3\xa9 last-line\n"
    )

    screen = _first_screen(config, tmp_path / "idle.out", b"last-line\n\n")

    for sequence in OWN:
        screen = screen.replace(sequence, b"")
    text = screen.decode("utf-8")
    assert [ch for ch in text if ch != "\n" and not ch.isprintable()] == []
    lines = text.splitlines()
    for start, end in (
        ("  reason: halt ", "reason"),
        ("  phase now:     cur ", "phase"),
        ("  last result:   HALTED ", "result"),
        ("  stalled:       stall ", "note"),
        ("t1 first ", "line"),
        ("t2 café ", "last-line"),
    ):
        assert any(x.startswith(start) and x.rstrip().endswith(end) for x in lines), (
            start,
            text,
        )


def test_run_file_nul_bytes_give_no_bash_warning(tmp_path: Path) -> None:
    (tmp_path / "project").mkdir()
    document = copy.deepcopy(BASE)
    document["tmux"]["refresh"] = 60
    config = write(tmp_path, json.dumps(document))
    state = tmp_path / "runs" / "state"
    state.mkdir(parents=True)
    # The last result is the last matching log line, and it holds a NUL byte.
    (state / "driver.log").write_bytes(b"t0 HALTED nul\x00byte result\nt2 last-line\n")

    screen = _first_screen(config, tmp_path / "idle.out", b"last-line\n\n")

    assert b"null byte" not in screen
    assert b"  last result:   HALTED nulbyte result\n" in screen
