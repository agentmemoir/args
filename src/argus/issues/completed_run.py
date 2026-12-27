# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Whether an issue has an Argus pull request, for the driver's run gates."""

import unicodedata
from pathlib import Path

from argus.board.files import reservation_file
from argus.gitsync.git import (
    ConfigError,
    current_branch,
    default_remote,
    git,
    git_toplevel,
)
from argus.gitsync.issue_paths import issue_branch
from argus.issues.client import IssueClient
from argus.issues.evidence import Evidence
from argus.issues.pulls import history
from argus.phase_worktree import worktree_path
from argus.phases.runstate import state_in
from argus.redact import redact_secrets


def pull_request_verdict(number: int, task_name: str) -> str:
    """``pull_request`` when an Argus pull request exists for the issue.

    The issue branch and any suffixed branch count, in every state: open, closed,
    or merged. ``none`` means no pull request exists. A failed read raises.
    """
    client = IssueClient()
    pulls = client.pull_requests_on(issue_branch(number, task_name))
    return "pull_request" if pulls or history(client).get(number) else "none"


def owned(number: int) -> bool:
    """True when an open or merged Argus pull request owns the issue.

    The same rule selection uses. A failed read raises, so the caller resumes nothing.
    """
    return Evidence(IssueClient()).owns(number)


NO_CHANGE_FILE = "no-change.txt"
REASON_CAP = 200


def finished_unchecked(repo: Path, number: int) -> bool:
    """Whether the run completed with no checked no-change file, so no close waits."""
    run = reservation_file(repo, number, kind="issue").parent
    return state_in(run) == "completed" and not (run / NO_CHANGE_FILE).exists()


def _git_text(repo: Path, *args: str) -> str | None:
    """Stdout of one git command in the checkout, or None when it fails or cannot run."""
    try:
        rc, out, _ = git(repo, *args)
    except ConfigError:
        return None
    return out if rc == 0 else None


def _default_remote(repo: Path) -> str | None:
    try:
        return default_remote(repo)
    except ConfigError:
        return None


def _run_tree(home: Path, run_dir: Path, number: int, branch: str) -> Path | None:
    """The checkout that can still hold the run's uncommitted work, or None.

    The run's worktree while it stays: one that was removed was clean. Without it, the
    main checkout counts when it keeps the run state, as in the layout with no worktree,
    or stands on the run's branch.
    """
    worktree = worktree_path(home, number, "issue")
    if (worktree / ".git").is_file():
        return worktree
    state_checkout = git_toplevel(run_dir)
    if state_checkout in (None, home.resolve()) or current_branch(home) == branch:
        return home
    return None


def checked_no_change_reason(
    repo: Path, run_dir: Path, number: int, task_name: str
) -> str:
    """The agent's one-line reason, only when Argus confirms zero commits and a clean tree.

    Returns "" when the file is missing or unreadable, when the reason is empty or
    holds a secret-looking span, or when a check fails or cannot run. The scan reads
    the whole text with control characters gone, so neither the cap nor one of those
    characters can split a span. The reason stays the agent's claim.
    """
    branch = issue_branch(number, task_name)
    try:
        text = (run_dir / NO_CHANGE_FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    remote = _default_remote(repo)
    base = (
        None
        if remote is None
        else _git_text(repo, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    )
    if base is None:
        return ""
    ahead = _git_text(repo, "rev-list", "--count", f"{base.strip()}..{branch}")
    tree = _run_tree(repo, run_dir, number, branch)
    dirty = "" if tree is None else _git_text(tree, "status", "--porcelain")
    if ahead is None or ahead.strip() != "0":
        return ""
    if dirty is None or dirty.strip():
        return ""
    joined = "".join(ch for ch in text if unicodedata.category(ch)[0] != "C")
    if redact_secrets(joined) != joined:
        return ""
    cleaned = "".join(" " if unicodedata.category(ch)[0] == "C" else ch for ch in text)
    line = " ".join(cleaned.split())
    return line[:REASON_CAP].rstrip() + ("..." if len(line) > REASON_CAP else "")
