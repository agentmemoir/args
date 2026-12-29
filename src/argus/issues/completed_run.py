# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Whether an issue has an Argus pull request, for the driver's run gates."""

import unicodedata
from pathlib import Path
from stat import S_ISREG

from argus import conventions
from argus.board.files import reservation_file
from argus.gitsync.git import ConfigError, git, git_toplevel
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
    """Stdout of one git command in the checkout, or None when it is not a whole read.

    git can exit 0 and leave out what it only warns it could not read.
    """
    try:
        rc, out, err = git(repo, *args)
    except ConfigError:
        return None
    return out if rc == 0 and not err else None


def _base_remote(repo: Path) -> str | None:
    """The remote the base comes from, whatever the main checkout has checked out.

    The one remote whose default branch a local branch of that name tracks, then
    origin, then the only remote.
    """
    remotes = _git_text(repo, "remote")
    heads = _git_text(repo, "for-each-ref", "--format=%(symref)", "refs/remotes")
    tracked = _git_text(
        repo,
        "for-each-ref",
        "--format=refs/remotes/%(upstream:remotename)/%(refname:lstrip=2)",
        "refs/heads",
    )
    if remotes is None or heads is None or tracked is None:
        return None
    names = remotes.split()
    shared = set(heads.split()) & set(tracked.split())
    used = [n for n in names if any(r.startswith(f"refs/remotes/{n}/") for r in shared)]
    if len(used) == 1:
        return used[0]
    if "origin" in names:
        return "origin"
    return names[0] if len(names) == 1 else None


def _mode(path: Path) -> int:
    """The file mode, 0 when nothing is there. Raises OSError when it cannot be read."""
    try:
        return path.stat().st_mode
    except FileNotFoundError:
        return 0


def _runs_elsewhere(home: Path, run_dir: Path) -> bool:
    """Whether the run state is known to lie outside the main checkout.

    False on any doubt, so the main checkout is read.
    """
    try:
        owner = conventions.runstate_repo(home) or git_toplevel(run_dir)
    except (ConfigError, OSError, ValueError):
        return False
    return owner is not None and owner != home


def _tree_is_clean(
    repo: Path, run_dir: Path, number: int, branch: str, base: str
) -> bool:
    """Whether the run's checkout holds no unpushed commit and no change.

    The checkout is the run's worktree while it stays: one that was removed was clean.
    Without it the main checkout is read, unless the run state is known to lie elsewhere
    and the main checkout stands on another branch. A failed read of it is False.
    """
    home = repo.resolve()
    try:
        tree = worktree_path(home, number, "issue")
        if not S_ISREG(_mode(tree / ".git")):
            if _runs_elsewhere(home, run_dir):
                here = _git_text(home, "rev-parse", "--abbrev-ref", "HEAD")
                if here != branch:
                    return here is not None
            tree = home
    except OSError:
        return False
    unpushed = _git_text(
        tree, "rev-list", "--count", "HEAD", "--not", "--remotes", base
    )
    # A configuration that hides untracked files must not hide the run's work.
    dirty = _git_text(tree, "status", "--porcelain", "--untracked-files=all")
    return unpushed is not None and unpushed.strip() == "0" and dirty == ""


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
    remote = _base_remote(repo)
    base = (
        None
        if remote is None
        else _git_text(repo, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    )
    if base is None:
        return ""
    ahead = _git_text(repo, "rev-list", "--count", f"{base.strip()}..{branch}")
    if ahead is None or ahead.strip() != "0":
        return ""
    if not _tree_is_clean(repo, run_dir, number, branch, base.strip()):
        return ""
    joined = "".join(ch for ch in text if unicodedata.category(ch)[0] != "C")
    if redact_secrets(joined) != joined:
        return ""
    cleaned = "".join(" " if unicodedata.category(ch)[0] == "C" else ch for ch in text)
    line = " ".join(cleaned.split())
    return line[:REASON_CAP].rstrip() + ("..." if len(line) > REASON_CAP else "")
