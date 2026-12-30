# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The record that ties one run's git worktree to its main checkout.

phase_worktree.py makes the worktree and writes the record into its git folder.
Every tool that resolves a configured path reads it, because a worktree reaches
the data folders of the main checkout through links.
"""

import json
from pathlib import Path

from args import legacy

# The record Args writes into the git folder of a worktree it made for one run.
RECORD_NAME = "args-phase-worktree.json"


def read_record(path: str | Path) -> dict[str, str] | None:
    """The record of the run worktree at ``path``, or None when it is none."""
    try:
        pointer = (Path(path) / ".git").read_text(encoding="utf-8")
        gitdir = Path(path) / pointer.removeprefix("gitdir:").strip()
        found = gitdir / RECORD_NAME
        if not found.exists():
            found = gitdir / legacy.WORKTREE_RECORD
        text = found.read_text(encoding="utf-8")
        record = json.loads(text)
        return {"home": str(record["home"]), "config": str(record["config"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def enclosing_worktree(path: str | Path) -> tuple[Path, dict[str, str]] | None:
    """The run worktree that holds ``path``, with its record, or None."""
    current = Path(path).resolve()
    for folder in (current, *current.parents):
        if (folder / ".git").exists():
            record = read_record(folder)
            return (folder, record) if record else None
    return None


def home_checkout(repo: str | Path) -> Path:
    """The main checkout behind ``repo``: itself, unless it is a run worktree."""
    record = read_record(repo)
    return Path(record["home"]) if record else Path(repo).resolve()


def checkout_relative(path: Path, repo: str | Path) -> Path:
    """``path`` relative to the checkout ``repo``, or to its main checkout.

    A resolved data path lies in the main checkout while ``repo`` may be the
    worktree. Raises ValueError when ``path`` is in neither.
    """
    root = Path(repo).resolve()
    if path.is_relative_to(root):
        return path.relative_to(root)
    return path.relative_to(home_checkout(root))


def worktree_override(configured: str | Path) -> dict[str, Path]:
    """The ``repo-root`` override for a tool that runs inside a run worktree.

    A stage runs inside its worktree and may call a tool without naming a
    checkout; the ``configured`` one is then the main checkout, which a run must
    not touch. Empty when the working folder is in no worktree of it.
    """
    found = enclosing_worktree(Path.cwd())
    if found and str(Path(configured).resolve()) == found[1]["home"]:
        return {"repo-root": found[0]}
    return {}
