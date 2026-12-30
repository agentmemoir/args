# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The driver self-test fixture builds its checkout from the driver code without bytecode.

The parallel self-test jobs import the driver code from the live tree, so they write
__pycache__ files into it while a fixture copies it. A bytecode file that is renamed
between the copy listing it and reading it made the copy fail, and every case of that
job was lost. The fixture copies the driver code without bytecode, so an unreadable
bytecode file in the live tree never reaches the copy.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_LIB = ROOT / "src/argus/driver/lib-selftest-fixture.sh"

SCRIPT = r"""
set -euo pipefail
source "$1"
selftest_fixture_root "$2" "$3"
"""


def test_fixture_copy_skips_bytecode_it_cannot_read(tmp_path: Path) -> None:
    # A copy of the driver code with a bytecode file the copy cannot read, the state
    # a concurrent job leaves behind when its write races the copy.
    live = tmp_path / "live-argus"
    shutil.copytree(
        ROOT / "src/argus", live, ignore=shutil.ignore_patterns("__pycache__")
    )
    cache = live / "board" / "__pycache__"
    cache.mkdir()
    stale = cache / "branch.cpython-314.pyc.126575070579120"
    stale.write_bytes(b"not bytecode")
    stale.chmod(0)
    base = tmp_path / "base"
    root = tmp_path / "root"
    env = {
        **os.environ,
        "ARGUS": str(live),
        "BOARD_DIR": "board-data",
        "PYTHON": sys.executable,
        "PHASE_MACHINE_ID": "argus-selftest",
        "PHASE_COORDINATION_BRANCH": "argus-coordination",
    }
    done = subprocess.run(
        ["bash", "-c", SCRIPT, "bash", str(FIXTURE_LIB), str(root), str(base)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    copied = root / "board-data" / "argus"
    assert (copied / "board" / "reservations.py").is_file()
    # The fixture's own reservation step imports from the copy and writes bytecode
    # there, so the test checks the file it was given, not the whole folder.
    assert not (copied / "board" / "__pycache__" / stale.name).exists(), (
        "the stale bytecode file was copied into the fixture"
    )


# A stand-in for tar on the copy's PATH. The archive goes to stdout here, so the
# stand-in can add the cache folder while tar is still walking the tree: a pipe holds
# far less than the driver code, so tar cannot finish the root folder until the
# stand-in has read the rest.
SHIM_TAR = """#!/bin/sh
exec "$SHIM_PYTHON" "$SHIM_SCRIPT" "$@"
"""

SHIM_PY = """
import os, shutil, subprocess, sys

REAL = os.environ["REAL_TAR"]
args = sys.argv[1:]
if "-cf" not in args:
    os.execv(REAL, [REAL, *args])
at = args.index("-cf") + 1
target = args[at]
args[at] = "-"
tar = subprocess.Popen([REAL, *args], stdout=subprocess.PIPE)
head = tar.stdout.read(10240)
os.mkdir(os.path.join(os.environ["CACHE_IN"], "__pycache__"))
with open(target, "wb") as out:
    out.write(head)
    shutil.copyfileobj(tar.stdout, out)
sys.exit(tar.wait())
"""


def test_fixture_copy_survives_a_cache_folder_added_during_the_copy(
    tmp_path: Path, exec_dir: Path
) -> None:
    # GNU tar fails an archive when a folder gains an entry before tar
    # finishes reading it (a changed-folder error). A parallel job's cache folder
    # does that to the folder it sits in, so the copy must not read a folder at all.
    live = tmp_path / "live-argus"
    shutil.copytree(
        ROOT / "src/argus", live, ignore=shutil.ignore_patterns("__pycache__")
    )
    shim = exec_dir / "tar-shim"
    shim.mkdir()
    (shim / "tar").write_text(SHIM_TAR, encoding="utf-8")
    (shim / "tar").chmod(0o755)
    (shim / "shim.py").write_text(SHIM_PY, encoding="utf-8")
    root = tmp_path / "root"
    env = {
        **os.environ,
        "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}",
        "REAL_TAR": shutil.which("tar") or "tar",
        "SHIM_PYTHON": sys.executable,
        "SHIM_SCRIPT": str(shim / "shim.py"),
        "CACHE_IN": str(live),
        "ARGUS": str(live),
        "BOARD_DIR": "board-data",
        "PYTHON": sys.executable,
        "PHASE_MACHINE_ID": "argus-selftest",
        "PHASE_COORDINATION_BRANCH": "argus-coordination",
    }
    done = subprocess.run(
        [
            "bash",
            "-c",
            SCRIPT,
            "bash",
            str(FIXTURE_LIB),
            str(root),
            str(tmp_path / "base"),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert (root / "board-data" / "argus" / "board" / "reservations.py").is_file()
