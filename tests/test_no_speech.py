# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""No driver shell and no test can reach the macOS speech command, `say`."""

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# `say` where a shell reads a command name.
SAY_COMMAND = re.compile(r"(^\s*|[;&|({]\s*|\b(then|do|else)\s+)say(\s|\(|$)")
# A test environment whose PATH drops the inherited one, and the silent stub with it.
FIXED_PATH = re.compile(r'"PATH":\s*"')


def test_say_on_the_path_of_a_test_is_the_silent_stub() -> None:
    assert shutil.which("say") == str(ROOT / "tests/quiet-bin/say")


def test_no_test_replaces_the_path_that_holds_the_stub() -> None:
    fixed = [
        path.name
        for path in sorted((ROOT / "tests").glob("*.py"))
        if FIXED_PATH.search(path.read_text(encoding="utf-8"))
    ]

    assert fixed == []


def test_no_driver_shell_names_a_command_say() -> None:
    calls = [
        f"{path.name}:{number}"
        for path in sorted((ROOT / "src/argus").rglob("*.sh"))
        for number, line in enumerate(path.read_text("utf-8").splitlines(), 1)
        if not line.lstrip().startswith("#") and SAY_COMMAND.search(line)
    ]

    assert calls == []
