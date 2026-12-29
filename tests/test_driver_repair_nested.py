# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A repair worktree that may hold a nested repository is moved aside (issue #475)."""

from pathlib import Path

import pytest

from driver_maintenance_support import REPAIR_WORKTREE, repair_checkout, shell

# A repair worktree whose branch records the submodule `sub`, which holds the
# submodule `inner`. Neither is initialized yet.
ROUND = (
    REPAIR_WORKTREE
    + """
notify() { echo "NOTIFY $*"; }
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=protocol.file.allow GIT_CONFIG_VALUE_0=always
lib="$TEST_ROOT/lib"
git init -q "$TEST_ROOT/leaf"
git -C "$TEST_ROOT/leaf" commit -q --allow-empty -m leaf
git init -q "$lib"
git -C "$lib" submodule --quiet add "file://$TEST_ROOT/leaf" inner
git -C "$lib" commit -qm one
git -C "$REPO" submodule --quiet add "file://$lib" sub
mkdir "$REPO/docs" "$REPO/build"
echo a >"$REPO/docs/a"
echo a >"$REPO/build/a"
git -C "$REPO" add docs
git -C "$REPO" add -f build
git -C "$REPO" commit -qm sub
git -C "$REPO" push -q origin HEAD:refs/heads/feature/fixture
git -C "$lib" commit -q --allow-empty -m tip
repair_worktree_add 7 feature/fixture
wt="$RUN_DIR/repair-worktree-7"
"""
)


def _run(tmp_path: Path, script: str) -> str:
    repair_checkout(tmp_path, "/state\nignored/\nbuild/\n")
    return shell(tmp_path, ROUND + script)


@pytest.mark.parametrize(
    ("work", "inside"),
    [
        pytest.param(
            'git -C "$wt" submodule --quiet update --init --depth 1',
            "sub/.git",
            id="shallow-submodule-below-its-tip",
        ),
        pytest.param('git init -q "$wt/new"', "new/.git", id="new-repository"),
        pytest.param(
            'git init -q "$wt/build"', "build/.git", id="tracked-folder-matching-ignore"
        ),
        pytest.param(
            'rmdir "$wt/sub" && git clone -q "file://$lib" "$wt/sub"\n'
            'git -C "$wt/sub" checkout -q HEAD~\n'
            'git -C "$wt/sub" submodule --quiet update --init',
            "sub/.git/modules/inner",
            id="submodule-with-its-own-git-folder",
        ),
        pytest.param(
            'git -C "$wt" submodule --quiet update --init\n'
            'git -C "$wt" submodule --quiet deinit -f sub',
            "sub",
            id="deinitialized-submodule",
        ),
        pytest.param('echo work >"$wt/sub/new"', "sub/new", id="file-without-checkout"),
        pytest.param(
            'mkdir -p "$wt/ignored/locked" && chmod 000 "$wt/ignored/locked"',
            "ignored/locked",
            id="folder-that-cannot-be-listed",
        ),
    ],
)
def test_a_held_worktree_is_moved_and_frees_the_round(
    tmp_path: Path, work: str, inside: str
) -> None:
    out = _run(
        tmp_path,
        work
        + f"""
repair_worktree_remove "$wt" || true
[ -e "$wt" ] || echo free
kept=("$RUN_DIR"/repair-kept-7-*)
chmod 700 "${{kept[0]}}/ignored/locked" 2>/dev/null || true
[ -e "${{kept[0]}}/{inside}" ] && echo kept
repair_worktree_add 7 feature/fixture && echo added
""",
    )
    assert out.count("NOTIFY") == 1
    assert "git worktree remove --force" in out and "repair-kept-7-" in out
    assert out.split()[-3:] == ["free", "kept", "added"]


def test_a_commit_in_a_repository_inside_a_tracked_folder_is_kept(
    tmp_path: Path,
) -> None:
    out = _run(
        tmp_path,
        """
git init -q "$wt/docs"
git -C "$wt/docs" commit -q --allow-empty -m only-here
repair_worktree_remove "$wt" || true
git -C "$RUN_DIR"/repair-kept-7-*/docs log -1 --format=%s
""",
    )
    assert out.splitlines()[-1] == "only-here"


def test_a_kept_submodule_does_not_act_on_the_next_round(tmp_path: Path) -> None:
    out = _run(
        tmp_path,
        """
git -C "$wt" submodule --quiet update --init --recursive
repair_worktree_remove "$wt" || true
repair_worktree_add 7 feature/fixture
kept=("$RUN_DIR"/repair-kept-7-*)
for sub in sub sub/inner; do
  [ "$(git -C "${kept[0]}/$sub" rev-parse --show-toplevel)" -ef "${kept[0]}/$sub" ] && echo own
done
""",
    )
    assert out.split()[-2:] == ["own", "own"]


@pytest.mark.parametrize(
    ("cause", "moved"),
    [
        pytest.param('git init -q "$wt/new"', True, id="moved"),
        # Git's repair also fails for this other worktree, which stays broken.
        pytest.param(
            'git -C "$REPO" worktree add -q --detach "$TEST_ROOT/other"\n'
            'rm "$TEST_ROOT/other/.git" && mkdir "$TEST_ROOT/other/.git"\n'
            'git init -q "$wt/new"',
            True,
            id="moved-beside-a-broken-worktree",
        ),
        pytest.param('rm "$wt/.git"', False, id="no-git-file"),
        pytest.param(
            """
git init -q "$wt/new"
no_repair() { case "$*" in *"worktree repair"*) return 1 ;; esac; git "$@"; }
CMD_GIT=no_repair
""",
            False,
            id="repair-fails",
        ),
        pytest.param(
            """
git -C "$wt" commit -q --allow-empty -m unpushed
no_ref() { case "$*" in *update-ref*) return 1 ;; esac; git "$@"; }
CMD_GIT=no_ref
""",
            True,
            id="backup-ref-fails",
        ),
    ],
)
def test_a_kept_worktree_is_reported_once(
    tmp_path: Path, cause: str, moved: bool
) -> None:
    out = _run(
        tmp_path,
        cause
        + """
repair_worktree_prune
repair_worktree_prune
[ -e "$wt" ] && echo stayed || echo gone
compgen -G "$RUN_DIR/repair-kept-7-*" >/dev/null && echo aside || echo none
""",
    )
    assert out.count("NOTIFY Repair 7:") == 1
    assert out.split()[-2:] == (["gone", "aside"] if moved else ["stayed", "none"])


def test_an_unpushed_commit_of_a_moved_worktree_gets_one_ref(tmp_path: Path) -> None:
    out = _run(
        tmp_path,
        """
git -C "$wt" commit -q --allow-empty -m unpushed
git init -q "$wt/new"
repair_worktree_prune
repair_worktree_prune
git -C "$REPO" worktree remove --force "$RUN_DIR"/repair-kept-7-*
git -C "$REPO" for-each-ref --format='%(refname) %(subject)' refs/argus/repair-backup
""",
    )
    ref, subject = out.splitlines()[-1].split()
    assert subject == "unpushed"
    assert out.count("NOTIFY") == 1 and f"is saved as {ref} " in out
    assert "commits made in a submodule" in out


@pytest.mark.parametrize(
    "cause",
    [
        pytest.param('git init -q "$wt/new"', id="pushed-head"),
        pytest.param(
            'git -C "$wt" commit -q --allow-empty -m unpushed && rm "$wt/.git"',
            id="stays-in-place",
        ),
    ],
)
def test_no_ref_is_made_without_a_move_or_an_unpushed_commit(
    tmp_path: Path, cause: str
) -> None:
    out = _run(
        tmp_path,
        cause
        + """
repair_worktree_prune
git -C "$REPO" for-each-ref refs/argus/repair-backup
""",
    )
    assert out.count("NOTIFY") == 1 and "repair-backup" not in out


@pytest.mark.parametrize(
    "work",
    [
        pytest.param(":", id="no-submodule-checkout"),
        pytest.param('git init -q "$wt/ignored/new"', id="ignored-repository"),
    ],
)
def test_a_worktree_with_nothing_nested_is_removed(tmp_path: Path, work: str) -> None:
    out = _run(
        tmp_path,
        work
        + """
repair_worktree_remove "$wt" || true
compgen -G "$RUN_DIR/repair-kept-7-*" >/dev/null || [ -e "$wt" ] || echo removed
""",
    )
    assert "NOTIFY" not in out
    assert out.split()[-1] == "removed"
