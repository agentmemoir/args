# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The audit playbook's named searches match code that uses a single quote."""

import re
import subprocess
from pathlib import Path

import pytest

PLAYBOOK = Path(__file__).resolve().parents[1] / "docs/auditing-args-defensive.md"


@pytest.mark.parametrize(
    ("search", "line"),
    [("shell", "bash '-c' \"$run\""), ("write", "open(path, 'w')")],
)
def test_a_named_search_matches_a_single_quote(
    tmp_path: Path, search: str, line: str
) -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")
    function = re.search(r"^find_at\(\) \{.*?^\}$", text, re.MULTILINE | re.DOTALL)
    assert function is not None
    source = tmp_path / "src/argus/sample.sh"
    source.parent.mkdir(parents=True)
    source.write_text(line + "\n", encoding="utf-8")
    git = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t"]
    for command in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "sample"]):
        subprocess.run([*git, *command], check=True, timeout=60)

    found = subprocess.run(
        ["bash", "-c", function.group() + '\nfind_at HEAD "$1"', "bash", search],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert found.stdout == f"src/argus/sample.sh:1:{line}\n", found.stderr
