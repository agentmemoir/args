# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A repair worktree with work in a nested repository is kept (issue #475)."""

from pathlib import Path

import pytest

from driver_maintenance_support import REPAIR_WORKTREE, repair_checkout, shell

# A repair worktree whose branch records the submodule `sub`, checked out clean.
ROUND = (
    REPAIR_WORKTREE
    + """
notify() { echo "NOTIFY $*"; }
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=protocol.file.allow GIT_CONFIG_VALUE_0=always
lib="$TEST_ROOT/lib"
git init -q "$lib"
echo one >"$lib/f"
git -C "$lib" add f
git -C "$lib" commit -qm one
git -C "$REPO" submodule --quiet add "$lib" sub
git -C "$REPO" commit -qm sub
git -C "$REPO" push -q origin HEAD:refs/heads/feature/fixture
repair_worktree_add 7 feature/fixture
wt="$RUN_DIR/repair-worktree-7"
git -C "$wt" submodule --quiet update --init
push_round() {
  git -C "$wt" commit -qam round
  git -C "$wt" push -q origin HEAD:refs/heads/feature/fixture
}
new_repository() {
  git init -q "$wt/$1"
  echo work >"$wt/$1/f"
  git -C "$wt/$1" add f
  git -C "$wt/$1" commit -qm work
}
side_commit() { git -C "$wt/sub" commit-tree 'HEAD^{tree}' -p HEAD -m work; }
"""
)


def _remove(tmp_path: Path, work: str) -> str:
    repair_checkout(tmp_path, "/state\nignored/\n")
    return shell(
        tmp_path,
        ROUND
        + work
        + """
repair_worktree_remove "$wt" || true
[ -e "$wt" ] && echo kept || echo removed
""",
    )


@pytest.mark.parametrize(
    "work",
    [
        pytest.param("new_repository new", id="new-repository"),
        pytest.param(
            'new_repository new && git -C "$wt" add new && push_round',
            id="new-repository-recorded",
        ),
        pytest.param('echo two >"$wt/sub/f"', id="submodule-edit"),
        pytest.param(
            'git -C "$wt/sub" config status.showUntrackedFiles no\n'
            'echo work >"$wt/sub/new"',
            id="submodule-new-file",
        ),
        pytest.param(
            'git -C "$wt/sub" commit -q --allow-empty -m work', id="submodule-commit"
        ),
        pytest.param(
            'git -C "$wt/sub" commit -q --allow-empty -m work && push_round',
            id="submodule-commit-recorded",
        ),
        pytest.param(
            'git -C "$wt/sub" branch side "$(side_commit)"', id="submodule-branch"
        ),
        pytest.param(
            'echo two >"$wt/sub/f" && git -C "$wt/sub" stash -q', id="submodule-stash"
        ),
        pytest.param(
            'git -C "$wt/sub" branch side "$(side_commit)"\n'
            'git -C "$wt" submodule --quiet deinit -f sub',
            id="deinit-with-commit",
        ),
        pytest.param(
            'git -C "$wt" submodule --quiet deinit -f sub\necho work >"$wt/sub/new"',
            id="file-without-checkout",
        ),
    ],
)
def test_nested_work_keeps_the_worktree(tmp_path: Path, work: str) -> None:
    out = _remove(tmp_path, work)
    assert "NOTIFY Repair 7:" in out and "nested Git repository" in out
    assert out.split()[-1] == "kept"


@pytest.mark.parametrize(
    "work",
    [
        pytest.param(":", id="clean-submodule"),
        pytest.param(
            'git -C "$wt" submodule --quiet deinit -f sub', id="no-submodule-checkout"
        ),
        pytest.param('git -C "$wt" rm -q sub && push_round', id="submodule-removed"),
        pytest.param(
            """
git -C "$lib" commit -q --allow-empty -m tagged
git -C "$lib" tag v2
git -C "$lib" reset -q --hard HEAD~
git -C "$wt/sub" fetch -q origin tag v2
git -C "$wt/sub" checkout -q v2
push_round
""",
            id="commit-only-a-tag-holds",
        ),
        pytest.param("new_repository ignored/new", id="ignored-repository"),
    ],
)
def test_a_worktree_with_no_nested_work_is_removed(tmp_path: Path, work: str) -> None:
    out = _remove(tmp_path, work)
    assert "NOTIFY" not in out
    assert out.split()[-1] == "removed"
