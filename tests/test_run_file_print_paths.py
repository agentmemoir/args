# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Driver commands print run file text as plain text, on each filtered path."""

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
# What a work selector writes to stderr before it refuses or reports.
SELECTOR_TEXT = b"selector \x1b]0;t\x07\xc2\x9b31m\r refused\n"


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


def _config(tmp_path: Path, glide: str | None = None) -> tuple[Path, Path]:
    document = copy.deepcopy(BASE)
    document.update({"repo-root": ".", "phases": {**PHASES_LOCAL, "repo": "project"}})
    document["commands"]["python"] = sys.executable
    if glide is not None:
        document["commands"]["glide"] = glide
    (tmp_path / "plans").mkdir()
    (tmp_path / "pipeline.yaml").write_text(
        "run_dir: runs/phase-{phase_number:06d}\n"
        "inputs:\n  phase_number: {type: int}\n  phase_file: {}\n"
    )
    config = write(tmp_path, json.dumps(document))
    state = tmp_path / "runs" / "state"
    state.mkdir(parents=True)
    return config, state


def _halt_record(state: Path, run_dir: Path) -> None:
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


def _env(tmp_path: Path, rc: int | None = None) -> dict[str, str]:
    """The driver's environment, with its self-tests answered at once.

    The self-test runs that `--check` makes take most of its time and check
    nothing these tests read. A work selector run that is not a self-test writes
    SELECTOR_TEXT and exits with rc, when rc is given. The hook is loaded only by
    the Python processes the driver starts in this environment.
    """
    site = tmp_path / "site"
    site.mkdir()
    selector = (
        f"    sys.stderr.buffer.write({SELECTOR_TEXT!r})\n"
        "    sys.stderr.flush()\n"
        f"    os._exit({rc})\n"
        if rc is not None
        else "    os._exit(0)\n"
    )
    (site / "sitecustomize.py").write_text(
        "import os, sys\n"
        "if any(a in ('self-test', '--self-test') for a in sys.argv):\n"
        "    os._exit(0)\n"
        "if any(a.endswith('next_phase.py') for a in sys.argv):\n" + selector
    )
    path = os.pathsep.join([str(site), os.environ.get("PYTHONPATH", "")])
    return {**os.environ, "PYTHONPATH": path}


def test_check_halt_line_is_plain_text(tmp_path: Path) -> None:
    config, state = _config(tmp_path)
    (state / "halted").write_bytes(b"halt " + CONTROLS + b"reason\n")
    assert "halt: halt " in _run(config, "--check", env=_env(tmp_path))


def test_check_halt_record_line_is_plain_text(tmp_path: Path) -> None:
    config, state = _config(tmp_path)
    _halt_record(state, tmp_path / "runs" / "phase-100010")
    assert "halt record: phase phase " in _run(config, "--check", env=_env(tmp_path))


def test_check_selector_refusal_is_plain_text(tmp_path: Path) -> None:
    config, _ = _config(tmp_path)
    text = _run(config, "--check", env=_env(tmp_path, 2))
    assert "work source command line: REFUSED" in text
    assert "  selector " in text


def test_check_selector_unexpected_output_is_plain_text(tmp_path: Path) -> None:
    config, _ = _config(tmp_path)
    text = _run(config, "--check", env=_env(tmp_path, 1))
    assert "work source command line: UNEXPECTED" in text
    assert "  selector " in text


def test_dry_run_selector_refusal_is_plain_text(tmp_path: Path) -> None:
    config, _ = _config(tmp_path, glide=sys.executable)
    (tmp_path / "project" / "plans").mkdir(parents=True)
    text = _run(config, "--dry-run", env=_env(tmp_path, 2))
    assert "selector " in text


def test_clear_halt_keeps_a_phase_with_a_run_as_plain_text(tmp_path: Path) -> None:
    config, state = _config(tmp_path)
    run_dir = tmp_path / "runs" / "phase-100010"
    run_dir.mkdir()
    (run_dir / "run.json").write_text("{}")
    _halt_record(state, run_dir)
    assert "has a run result or resume state" in _run(config, "--clear-halt")


def test_clear_halt_removes_a_phase_that_never_started_as_plain_text(
    tmp_path: Path,
) -> None:
    config, state = _config(tmp_path)
    _halt_record(state, tmp_path / "runs" / "phase-100010")
    assert "never started)" in _run(config, "--clear-halt")


def test_resume_refuses_a_claim_that_is_not_a_number_as_plain_text(
    tmp_path: Path,
) -> None:
    config, state = _config(tmp_path)
    (state / "stopped-claim").write_bytes(b"claim " + CONTROLS + b"end\n")
    assert "takes a phase number, not claim " in _run(config, "--resume")


def test_resume_refusal_names_the_record_as_plain_text(tmp_path: Path) -> None:
    config, state = _config(tmp_path)
    _halt_record(state, tmp_path / "runs" / "phase-100010")
    assert "resume refused: " in _run(config, "--resume")


def test_resume_reads_a_claim_with_a_nul_byte_without_a_bash_warning(
    tmp_path: Path,
) -> None:
    config, state = _config(tmp_path)
    (state / "stopped-claim").write_bytes(b"claim \x00 end\n")
    text = _run(config, "--resume")
    assert "takes a phase number, not claim  end" in text
    assert "null byte" not in text
