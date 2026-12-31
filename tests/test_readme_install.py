"""The README install commands, checked against the project version."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_readme_opens_with_the_current_release_install() -> None:
    """The first section is Install, with the uv and pip commands for this version."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    source = f"git+https://github.com/agentmemoir/args@v{project['project']['version']}"
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    first = re.split(r"^## ", text, flags=re.MULTILINE)[1]
    assert first.startswith("Install\n")
    assert f"uv tool install {source}\n" in first
    assert f"pip install {source}\n" in first
