# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The repository is ``agentmemoir/args``, and no file uses its old name.

The old name works only as a redirect, and GitHub drops the redirect once a new
repository takes that name, so a link that uses it would then lead elsewhere.
"""

from __future__ import annotations

import subprocess
import tomllib
from fnmatch import fnmatch
from pathlib import Path

from args import legacy

ROOT = Path(__file__).resolve().parents[1]
#: The only files that may still name the v0.1.0 command, package and state.
OLD_NAME_FILES = (
    "src/args/legacy.py",
    "src/args/driver/lib-driver-legacy.sh",
    "tests/test_legacy_*.py",
    "docs/upgrading-from-0.1.0.md",
    "CHANGELOG.md",
    "changelog.d/*",
    "*.gif",
    "*.jpg",
    "*.png",
    "*.webp",
)


def test_the_project_urls_name_the_repository() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    urls = project["project"]["urls"]
    assert urls["Homepage"] == urls["Source"] == "https://github.com/agentmemoir/args"


def test_only_the_listed_files_use_the_old_name() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout.decode()
    old = legacy.COMMAND
    found = [
        name
        for name in listed.split("\0")
        if (ROOT / name).is_file()
        and not any(fnmatch(name, allowed) for allowed in OLD_NAME_FILES)
        and (old in name.lower() or old.encode() in (ROOT / name).read_bytes().lower())
    ]
    assert found == []
