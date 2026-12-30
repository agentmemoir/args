# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The driver refuses to start without the kept-worktree library."""

import shutil
import subprocess
from pathlib import Path

from driver_maintenance_support import DRIVER


def test_a_missing_repair_library_is_a_broken_install(tmp_path: Path) -> None:
    driver = tmp_path / "driver"
    shutil.copytree(DRIVER, driver, ignore=shutil.ignore_patterns("__pycache__"))
    (driver / "lib-driver-repair-keep.sh").unlink()
    result = subprocess.run(
        ["bash", str(driver / "phase-driver.sh"), "--check"],
        cwd=tmp_path,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 3, result.stderr
    assert "lib-driver-repair-keep.sh: this driver is broken" in result.stderr
