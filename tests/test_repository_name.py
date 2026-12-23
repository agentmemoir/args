# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The repository is ``agentmemoir/args``, and no file uses its old name.

The old name works only as a redirect, and GitHub drops the redirect once a new
repository takes that name, so a link that uses it would then lead elsewhere.
"""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
#: Joined here so that this file does not match its own search.
OLD_NAME = "/".join(("agentmemoir", "argus")).encode()


def test_the_project_urls_name_the_repository() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    urls = project["project"]["urls"]
    assert urls["Homepage"] == urls["Source"] == "https://github.com/agentmemoir/args"


def test_no_published_file_uses_the_old_repository_name() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout.decode()
    files = [ROOT / name for name in listed.split("\0") if name]
    found = [
        str(path.relative_to(ROOT))
        for path in files
        if path.is_file() and OLD_NAME in path.read_bytes()
    ]
    assert found == []
