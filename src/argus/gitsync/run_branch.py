# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A run's commit and push stay on the run's own branch.

A run with no worktree is worked from the main checkout, which is the operator's
and may be on any branch with edits and commits of its own. The command line asks
here before a mode commits or pushes for a run, so no caller checks for itself.
"""

import argparse
from pathlib import Path
from typing import Any

from argus import conventions
from argus.gitsync.git import ConfigError, current_branch
from argus.gitsync.issue_paths import issue_number
from argus.gitsync.paths import group_branch, phase_branch
from argus.gitsync.runstate import runstate_repo
from argus.phases.group import ReservationGroupError, declared_group_members


def _is_run_branch(root: Path, kind: str, number: str, branch: str) -> bool:
    if kind == "issue":
        return branch.startswith(f"issue/{issue_number(number)}-")
    document = conventions.resolve_phase_file(root, int(number))
    if document is None:
        return False
    try:
        members = declared_group_members(document, int(number))
    except ReservationGroupError:
        return False
    if members:
        return branch == group_branch(root, members, document.parent)
    return branch == phase_branch(document.name)


def off_run_branch(args: argparse.Namespace) -> dict[str, Any] | None:
    """The result for a mode that must not act here, or ``None`` when it may."""
    # A mode with no number names no run; a bad one is the mode's own refusal.
    if args.mode not in ("checkpoint", "publish", "clean"):
        return None
    number = str(args.phase)
    if not number.isdigit():
        return None
    root = Path(args.root).resolve()
    # Cleanup writes in this checkout only when the run state is kept in it.
    if args.mode == "clean" and (
        args.kind == "issue" or runstate_repo(root, number) != root
    ):
        return None
    branch = current_branch(root)
    if _is_run_branch(root, args.kind, number, branch):
        return None
    why = (
        f"{root} is on {branch or 'no branch'}, which is not the branch of "
        f"{args.kind} {number}; nothing was committed or pushed"
    )
    if args.mode == "publish":
        raise ConfigError(why)
    return {
        "ok": True,
        "mode": args.mode,
        "repo": str(root),
        "action": "not-the-run-branch",
        "warning": why,
    }
