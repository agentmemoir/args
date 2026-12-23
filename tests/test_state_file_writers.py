# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A state file is replaced in one step and never written through a link."""

import os
import secrets
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from argus.atomic_file import replace_text
from argus.board.files import save_reservation_file
from argus.board.state import _write_state_file
from argus.gitsync.pending_limit import _save  # pyright: ignore[reportPrivateUsage]
from argus.gitsync.repair_round import save_record

DRIVER = Path(__file__).resolve().parents[1] / "src/argus/driver"

RESERVATION = {"issue": 1, "machine_id": "m", "reservation_id": "r", "generation": 1}


def _reservation(path: Path) -> None:
    save_reservation_file(path, RESERVATION)


def _board(path: Path) -> None:
    _write_state_file(path, {"version": 1})


def _repair(path: Path) -> None:
    save_record(path, {"attempts": []})


def _pending(path: Path) -> None:
    _save(path, {"head": "a"})


@pytest.mark.parametrize("write", [_reservation, _board, _repair, _pending])
@pytest.mark.parametrize("planted", ["state.json.tmp", "state.tmp"])
def test_a_link_beside_the_state_file_is_not_written_through(
    tmp_path: Path, write: Callable[[Path], None], planted: str
) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("ORIGINAL", encoding="utf-8")
    run = tmp_path / "run"
    run.mkdir()
    (run / planted).symlink_to(outside)
    write(run / "state.json")
    assert outside.read_text(encoding="utf-8") == "ORIGINAL"
    assert not (run / "state.json").is_symlink()
    assert sorted(p.name for p in run.iterdir()) == ["state.json", planted]
    # The mode is the one any new file gets, and not the private one of mkstemp.
    plain = run / "plain"
    plain.touch()
    assert (run / "state.json").stat().st_mode == plain.stat().st_mode


def test_a_temporary_name_that_exists_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("ORIGINAL", encoding="utf-8")

    def fixed(_size: int) -> str:
        return "aa"

    monkeypatch.setattr(secrets, "token_hex", fixed)
    (tmp_path / "state.json.aa.tmp").symlink_to(outside)
    with pytest.raises(FileExistsError):
        replace_text(tmp_path / "state.json", "new")
    assert outside.read_text(encoding="utf-8") == "ORIGINAL"


def test_a_failed_write_keeps_the_old_file_and_no_other(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    replace_text(path, "old")
    with pytest.raises(UnicodeEncodeError):
        replace_text(path, chr(0xD800))
    assert path.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]


SHELL = """
for name in log run halt-record job abandon; do . "$DRIVER/lib-driver-$name.sh"; done
log() { printf '%s\\n' "$*"; }; ts() { printf fixture-time; }
run_dir_of() { printf '%s' "$ROOT/run"; }
ARGUS="$DRIVER/.."; RUN_DIR="$ROOT/run"; HALT="$RUN_DIR/halted"; CLAIM="$RUN_DIR/claim"
HALT_RECORD="$RUN_DIR/halted.json"; mkdir -p "$RUN_DIR"
# The writer below reads the same two numbers after RANDOM is seeded again.
RANDOM=7; next="$$.$RANDOM$RANDOM"; RANDOM=7
ln -s "$ROOT/outside.txt" "$RUN_DIR/$TARGET.tmp.$$"
[ "$PLANT" = 0 ] || ln -s "$ROOT/outside.txt" "$RUN_DIR/$TARGET.tmp.$next"
"""
SHELL_WRITERS = [
    ("failed.json", "failed.json", "failure_residue_write 7 rel failed 1 3"),
    ("halted.json", "halted.json", 'halt_record_write 7 rel "$RUN_DIR" failed 1 tick'),
    (
        "abandoned.json",
        "abandoned.json.pending",
        'abandon_residue_write 7 rel "$RUN_DIR" failed reason r1 4',
    ),
]


@pytest.mark.parametrize(("target", "result", "call"), SHELL_WRITERS)
@pytest.mark.parametrize("plant", ["0", "1"])
def test_the_driver_writers_do_not_follow_a_link(
    tmp_path: Path, target: str, result: str, call: str, plant: str
) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("ORIGINAL", encoding="utf-8")
    done = subprocess.run(
        ["bash", "-c", f"{SHELL}{call}\n"],
        env={
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "PYTHON": sys.executable,
            "DRIVER": str(DRIVER),
            "ROOT": str(tmp_path),
            "TARGET": target,
            "PLANT": plant,
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert outside.read_text(encoding="utf-8") == "ORIGINAL", done.stderr
    written = tmp_path / "run" / result
    if plant == "0":
        assert written.is_file(), done.stderr
        assert not written.is_symlink()
    else:
        assert "FileExistsError" in done.stderr
        assert not written.exists()
