# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""One-off driver commands print text from run files as plain text."""

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

from config_fixture import BASE, PHASES_LOCAL, write

DRIVER = Path(__file__).resolve().parents[1] / "src/argus/driver/phase-driver.sh"
# Controls of each kind, with the eight-bit introducer raw and encoded.
CONTROLS = b"\x1b]0;t\x07\x1b[2J\x1bPq\x1b\\\xc2\x9b31m\x9b31m\r\x08\x7f"
# The same kinds as text, for a value inside a JSON document.
TEXT = "\x1b]0;t\x07\x1b[2J\x9b31m\r\x7f"


def _run(config: Path, *args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["bash", str(DRIVER), "--config", str(config), *args],
        cwd=config.parent,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=120,
        check=False,
        env=env,
    )
    text = (result.stdout + result.stderr).decode("utf-8")
    assert [ch for ch in text if ch != "\n" and not ch.isprintable()] == [], (
        args,
        text,
    )
    return text


def _env(tmp_path: Path) -> dict[str, str]:
    """The driver's environment, with its self-tests and selector answered at once.

    `--check` runs the self-tests of the work selector and the board. They take
    most of its time on a loaded host and check nothing this test reads. The
    hook is loaded only by the Python processes the driver starts.
    """
    site = tmp_path / "site"
    site.mkdir()
    (site / "sitecustomize.py").write_text(
        "import os, sys\n"
        "if any(a in ('self-test', '--self-test') for a in sys.argv):\n"
        "    os._exit(0)\n"
        "if any(a.endswith('next_phase.py') for a in sys.argv):\n"
        "    os._exit(0)\n"
    )
    inherited = os.environ.get("PYTHONPATH")
    path = os.pathsep.join([str(site), inherited] if inherited else [str(site)])
    return {**os.environ, "PYTHONPATH": path}


def test_commands_print_run_file_text_as_plain_text(tmp_path: Path) -> None:
    document = copy.deepcopy(BASE)
    document.update({"repo-root": ".", "phases": {**PHASES_LOCAL, "repo": "project"}})
    document["commands"]["python"] = sys.executable
    (tmp_path / "plans").mkdir()
    (tmp_path / "pipeline.yaml").write_text(
        "run_dir: runs/phase-{phase_number:06d}\n"
        "inputs:\n  phase_number: {type: int}\n  phase_file: {}\n"
    )
    config = write(tmp_path, json.dumps(document))
    state = tmp_path / "runs" / "state"
    state.mkdir(parents=True)

    (state / "stopped-claim").write_bytes(b"claim " + CONTROLS + b"end\n")
    assert "takes a phase number, not claim " in _run(config, "--resume")
    (state / "stopped-claim").unlink()

    run_dir = tmp_path / "runs" / "phase-100010"
    run_dir.mkdir()
    (run_dir / "run.json").write_text("{}")
    (state / "halted").write_bytes(b"halt " + CONTROLS + b"reason\n")
    record: dict[str, object] = dict.fromkeys(
        ("marker", "reservation_id", "generation", "recorded_at", "source"), "x"
    )
    record.update(
        version=1,
        phase="phase " + TEXT + "number",
        phase_file="file",
        run_dir=str(run_dir),
        state="state " + TEXT + "name",
        rc=None,
    )
    (state / "halted.json").write_text(json.dumps(record))

    assert "halt record for phase phase " in _run(config, "--dry-run")
    assert "halt: halt " in _run(config, "--check", env=_env(tmp_path))
    assert "resume refused" in _run(config, "--resume")
    assert "has a run result or resume state" in _run(config, "--clear-halt")
