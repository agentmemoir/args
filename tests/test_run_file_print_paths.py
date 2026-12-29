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


def test_resume_refusal_is_plain_text(tmp_path: Path) -> None:
    text = _sourced(
        '. "$LIBS/lib-driver-run-file.sh"\n'
        '. "$LIBS/lib-driver-resume.sh"\n'
        "driver_lock_take() { return 0; }\n"
        "tmux_busy() { return 1; }\n"
        "driver_orphan_check() { return 0; }\n"
        "_drive_resume() {\n"
        "  RESUME_REFUSAL=\"$(printf 'no phase file for %s\\033[2J' 9)\"\n"
        "  return 1\n"
        "}\n"
        'HALT_RECORD="$PWD/halted.json"\n'
        ': > "$HALT_RECORD"\n'
        'RUN_DIR="$PWD/run"\n'
        'resume_cmd ""\n',
        tmp_path,
    )
    assert "argus: resume refused: no phase file for 9 " in text


def test_resume_reads_a_claim_with_a_nul_byte_without_a_bash_warning(
    tmp_path: Path,
) -> None:
    config, state = _config(tmp_path)
    (state / "stopped-claim").write_bytes(b"claim \x00 end\n")
    text = _run(config, "--resume")
    assert "takes a phase number, not claim  end" in text
    assert "null byte" not in text


def _sourced(script: str, tmp_path: Path) -> str:
    """Run a bash snippet that sources driver libraries, in the cron locale."""
    env = {**os.environ, "LIBS": str(DRIVER.parent), "PYTHON": sys.executable}
    env["LC_ALL"] = "C"
    result = subprocess.run(
        ["bash", "-c", "say() { :; }\n" + script],
        cwd=tmp_path,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=120,
        check=False,
        env=env,
    )
    text = (result.stdout + result.stderr).decode("utf-8")
    assert [ch for ch in text if ch != "\n" and not ch.isprintable()] == [], (
        script,
        text,
    )
    return text


def test_record_claim_without_a_fence_is_plain_text(tmp_path: Path) -> None:
    text = _sourced(
        '. "$LIBS/lib-driver-run.sh"\n'
        'RUN_DIR="$PWD/run"\n'
        'CLAIM="$RUN_DIR/claim"\n'
        'record_claim "$(printf \'7\\033[2J\')" "" "" || true\n',
        tmp_path,
    )
    assert "did not provide a full claim fence for phase 7" in text


def test_record_claim_refused_by_the_board_is_plain_text(tmp_path: Path) -> None:
    text = _sourced(
        '. "$LIBS/lib-driver-run.sh"\n'
        'RUN_DIR="$PWD/run"\n'
        "board_assert_owner() { return 1; }\n"
        "record_claim \"$(printf '8\\033]0;t\\007')\" r g || true\n",
        tmp_path,
    )
    assert "does not confirm the claim for phase 8" in text


def test_resume_issue_without_a_task_file_is_plain_text(tmp_path: Path) -> None:
    text = _sourced(
        '. "$LIBS/lib-driver-run-file.sh"\n'
        '. "$LIBS/lib-driver-resume.sh"\n'
        "halt_record_read() {\n"
        "  HALT_REC_PHASE=\"$(printf '9\\033[2J')\"\n"
        '  HALT_REC_PHASE_FILE=""\n'
        "  return 0\n"
        "}\n"
        "resume_phase_file_of() { return 1; }\n"
        "work_kind=issue\n"
        "PHASE_FILE_INPUT=phase_file\n"
        'HALT_RECORD="$PWD/halted.json"\n'
        'RUN_DIR="$PWD/run"\n'
        '_drive_resume "" || true\n',
        tmp_path,
    )
    assert "argus resume: issue 9 " in text


def test_resume_stage_line_is_plain_text(tmp_path: Path) -> None:
    text = _sourced(
        '. "$LIBS/lib-driver-run-file.sh"\n'
        '. "$LIBS/lib-driver-resume.sh"\n'
        "driver_lock_take() { return 0; }\n"
        "tmux_busy() { return 1; }\n"
        "driver_orphan_check() { return 0; }\n"
        "_drive_resume() {\n"
        "  number=5\n"
        "  RESUME_STAGE=\"$(printf 'run\\033[2J')\"\n"
        "  return 0\n"
        "}\n"
        'HALT_RECORD="$PWD/halted.json"\n'
        ': > "$HALT_RECORD"\n'
        'RUN_DIR="$PWD/run"\n'
        'mkdir -p "$RUN_DIR"\n'
        'resume_cmd ""\n',
        tmp_path,
    )
    assert "resumed phase 5 at stage run " in text


def test_abandon_reads_a_stopped_claim_with_a_nul_byte_without_a_bash_warning(
    tmp_path: Path,
) -> None:
    run = tmp_path / "run"
    (run / "phase-5").mkdir(parents=True)
    (run / "stopped-claim").write_bytes(b"5\x00\n")
    text = _sourced(
        '. "$LIBS/lib-driver-abandon.sh"\n'
        'RUN_DIR="$PWD/run"; CLAIM="$RUN_DIR/claim"; HALT_RECORD="$RUN_DIR/halted.json"\n'
        "driver_lock_take() { return 0; }\n"
        "tmux_busy() { return 1; }\n"
        "driver_orphan_check() { return 0; }\n"
        "resume_phase_file_of() { return 0; }\n"
        'phase_run_dir() { printf "%s" "$RUN_DIR/phase-5"; }\n'
        'phase_state() { printf "halted"; }\n'
        "claim_read_fields() { return 1; }\n"
        'abandon_board_reason() { printf "terminal"; }\n'
        "abandon_residue_write() { return 0; }\n"
        "abandon_residue_commit() { return 0; }\n"
        "halt_record_read() { return 1; }\n"
        "phase_worktree_close() { return 0; }\n"
        "log() { :; }\n"
        "abandon_cmd 5\n",
        tmp_path,
    )
    assert "null byte" not in text
    assert "abandoned phase 5" in text
    assert not (run / "stopped-claim").exists()


def test_tick_reads_a_halt_marker_with_a_nul_byte_without_a_bash_warning(
    tmp_path: Path,
) -> None:
    (tmp_path / "halted").write_bytes(b"halt\x00reason\n")
    text = _sourced(
        '. "$LIBS/lib-driver-drive.sh"\n'
        'REPO="$PWD"; HALT="$PWD/halted"\n'
        "driver_lock_take() { return 0; }\n"
        "tmux_busy() { return 1; }\n"
        "driver_orphan_check() { return 0; }\n"
        "reconcile_pending_reviews() { return 0; }\n"
        "launchfault_due() { return 0; }\n"
        'log_changed() { printf "%s\\n" "$*"; }\n'
        "_drive || true\n",
        tmp_path,
    )
    assert "null byte" not in text
    assert "halted (haltreason );" in text
