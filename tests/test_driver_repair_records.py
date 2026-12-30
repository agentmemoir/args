# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A repair worktree goes without the records of worktrees that Argus did not make."""

from pathlib import Path

from driver_maintenance_support import REPAIR_WORKTREE, repair_checkout, shell


def test_a_removal_leaves_the_record_of_another_worktree(tmp_path: Path) -> None:
    repair_checkout(tmp_path, "/state\n")
    # The first removal fails while the folder is there, so the second path runs.
    out = shell(
        tmp_path,
        REPAIR_WORKTREE
        + """
git -C "$REPO" worktree add -q --detach "$TEST_ROOT/own"
rm -rf "$TEST_ROOT/own"
repair_worktree_add 7 feature/fixture
wt="$RUN_DIR/repair-worktree-7"
flaky_git() {
  case "$*" in *"worktree remove"*) [ ! -d "${@: -1}" ] || return 1 ;; esac
  git "$@"
}
CMD_GIT=flaky_git
repair_worktree_remove "$wt"
git -C "$REPO" worktree list --porcelain | grep '^worktree '
CMD_GIT=git
# A record whose folder is gone does not stop the next round at its path.
repair_worktree_add 7 feature/fixture && rm -rf "$wt"
repair_worktree_add 7 feature/fixture && [ -e "$wt/.git" ] && echo added
""",
    )
    listed = [line for line in out.splitlines() if line.startswith("worktree ")]
    assert [line.rsplit("/", 1)[1] for line in listed] == ["repo", "own"], out
    assert out.split()[-1] == "added", out
