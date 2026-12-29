# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A repair worktree goes only when its state was read whole (issue #474)."""

from pathlib import Path

import pytest

from driver_maintenance_support import REPAIR_WORKTREE, repair_checkout, shell

ROUND = (
    REPAIR_WORKTREE
    + """
notify() { echo "NOTIFY $*"; }
repair_worktree_add 7 feature/fixture
wt="$RUN_DIR/repair-worktree-7"
"""
)


def test_new_files_git_is_set_to_hide_are_saved(tmp_path: Path) -> None:
    repair_checkout(tmp_path, "/state\n")
    out = shell(
        tmp_path,
        ROUND
        + """
git -C "$REPO" config status.showUntrackedFiles no
echo work >"$wt/new.txt"
repair_worktree_remove "$wt"
ref="$(git -C "$REPO" for-each-ref --format='%(refname)' refs/argus/repair-backup)"
git -C "$REPO" show "$ref:new.txt" || echo lost
""",
    )
    assert out.splitlines()[-1] == "work"


@pytest.mark.parametrize(
    "unread",
    [
        pytest.param(
            'echo junk >"$(git -C "$wt" rev-parse --path-format=absolute --git-path index)"',
            id="status-fails",
        ),
        pytest.param('chmod 000 "$wt/work"', id="status-only-warns"),
        pytest.param('git -C "$wt" checkout -q --orphan unborn', id="head-fails"),
        # Git would answer for the checkout around the folder.
        pytest.param('rm "$wt/.git"', id="not-a-worktree"),
    ],
)
def test_an_unread_worktree_is_kept(tmp_path: Path, unread: str) -> None:
    repair_checkout(tmp_path, "/state\n")
    out = shell(
        tmp_path,
        ROUND
        + f"""
mkdir "$wt/work" && echo work >"$wt/work/new.txt"
{unread}
repair_worktree_remove "$wt" || echo refused
chmod 700 "$wt/work" 2>/dev/null || true
[ -f "$wt/work/new.txt" ] && echo kept || echo lost
""",
    )
    assert "NOTIFY Repair 7: Argus could not read" in out
    assert out.split()[-2:] == ["refused", "kept"]


def test_a_clean_pushed_worktree_is_still_removed(tmp_path: Path) -> None:
    repair_checkout(tmp_path, "/state\n")
    out = shell(
        tmp_path,
        ROUND
        + """
git -C "$wt" -c user.name=t -c user.email=t@t commit -q --allow-empty -m edit
git -C "$wt" push -q origin HEAD:refs/heads/feature/fixture
repair_worktree_remove "$wt"
[ -e "$wt" ] || echo removed
""",
    )
    assert out.split() == ["removed"]
