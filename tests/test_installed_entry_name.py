# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The installed console script names itself for the readiness report."""

import os
import sys
from pathlib import Path

import pytest

from args import cli


def test_the_installed_command_exports_its_own_path(
    exec_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = exec_dir / "args"
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    script.chmod(0o755)
    runs: list[list[str]] = []
    monkeypatch.setattr(sys, "argv", [str(script), "--check"])

    def _record(_file: str, argv: list[str]) -> None:
        runs.append(list(argv))

    monkeypatch.setattr(os, "execvp", _record)
    monkeypatch.delenv("ARGS_ENTRY", raising=False)
    try:
        cli.main()
        assert os.environ.get("ARGS_ENTRY") == str(script.resolve())
        assert runs and runs[0][0] == "bash"
        assert runs[0][-1] == "--check"
    finally:
        os.environ.pop("ARGS_ENTRY", None)
