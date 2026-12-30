# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A repair worktree that may hold a nested repository is kept in place (issue #475)."""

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
def test_a_held_worktree_stays_and_the_round_gets_a_new_folder(
    tmp_path: Path, work: str, inside: str
) -> None:
    out = _run(
        tmp_path,
        work
        + f"""
repair_worktree_remove "$wt" || true
chmod 700 "$wt/ignored/locked" 2>/dev/null || true
[ -e "$wt/{inside}" ] && echo kept
repair_worktree_add 7 feature/fixture && [ -e "$wt.2/.git" ] && echo added
""",
    )
    assert out.count("NOTIFY") == 1
    assert "git worktree remove -f -f" in out
    assert out.split()[-2:] == ["kept", "added"]


@pytest.mark.parametrize(
    ("work", "read"),
    [
        pytest.param(
            'git -C "$wt" worktree add -q --detach "$wt/linked"\n'
            'git -C "$wt/linked" commit -q --allow-empty -m only-here',
            "linked",
            id="detached-linked-worktree",
        ),
        pytest.param(
            'git init -q "$wt/docs"\n'
            'git -C "$wt/docs" commit -q --allow-empty -m only-here',
            "docs",
            id="repository-inside-a-tracked-folder",
        ),
    ],
)
def test_a_commit_inside_a_kept_worktree_stays_readable(
    tmp_path: Path, work: str, read: str
) -> None:
    out = _run(
        tmp_path,
        work
        + f"""
repair_worktree_remove "$wt" || true
git -C "$REPO" worktree prune --expire=now
git -C "$wt/{read}" log -1 --format=%s
""",
    )
    assert out.splitlines()[-1] == "only-here"


def test_a_kept_submodule_still_works_beside_the_next_round(tmp_path: Path) -> None:
    out = _run(
        tmp_path,
        """
git -C "$wt" submodule --quiet update --init --recursive
repair_worktree_remove "$wt" || true
git -C "$REPO" worktree prune --expire=now
repair_worktree_add 7 feature/fixture
for sub in sub sub/inner; do
  git -C "$wt/$sub" log -1 --format=%s
  [ "$(git -C "$wt/$sub" rev-parse --show-toplevel)" -ef "$wt/$sub" ] && echo own
done
""",
    )
    assert out.split()[-4:] == ["one", "own", "leaf", "own"]


def test_a_kept_name_is_never_used_again(tmp_path: Path) -> None:
    out = _run(
        tmp_path,
        """
for round in 1 2; do
  next="$(repair_worktree 7)"
  git init -q "$next/new"
  repair_worktree_remove "$next" || true
  repair_worktree_add 7 feature/fixture
done
rm -rf "$wt" && git -C "$REPO" worktree prune --expire=now
next="$(repair_worktree 7)"
basename "$next"
""",
    )
    assert out.split()[-1] == "repair-worktree-7.3"
    assert out.count("NOTIFY Repair 7:") == 2


def test_the_launch_and_the_session_use_the_same_new_folder(tmp_path: Path) -> None:
    out = _run(
        tmp_path,
        """
git init -q "$wt/new"
repair_worktree_remove "$wt" || true
SELF=driver
glide_has_run_root() { return 0; }
tmux_session_ensure() { return 0; }
tmux_phase_window_open() { return 1; }
repair_launch 7 task feature/fixture head phase:100010 || true
[ -e "$wt/new" ] && [ ! -e "$wt.2" ] && echo cleared
repair_worktree_add 7 feature/fixture
base_sync_repair() { BASE_SYNC_STATE=clean BASE_SYNC_NOTE=""; }
terminal_state_of_file() { :; }
fake_glide() { basename "$PWD"; }
CMD_GLIDE=fake_glide REPAIR_PIPELINE=pipeline PIDFILE="$TEST_ROOT/pid"
ARGUS_CONFIG_FILE=config.json
(run_repair_session 7 task feature/fixture phase:100010)
[ -e "$wt/new" ] && [ ! -e "$wt.2" ] && echo removed
""",
    )
    assert out.split()[-3:] == ["cleared", "repair-worktree-7.2", "removed"]


@pytest.mark.parametrize(
    "cause",
    [
        pytest.param('git init -q "$wt/new"', id="nested-repository"),
        pytest.param('rm "$wt/.git"', id="no-git-file"),
        pytest.param(
            """
git -C "$wt" commit -q --allow-empty -m unpushed
no_ref() { case "$*" in *update-ref*) return 1 ;; esac; git "$@"; }
CMD_GIT=no_ref
""",
            id="backup-ref-fails",
        ),
    ],
)
def test_a_kept_worktree_is_reported_once(tmp_path: Path, cause: str) -> None:
    out = _run(
        tmp_path,
        cause
        + """
repair_worktree_prune
repair_worktree_prune
[ -e "$wt" ] && echo stayed
""",
    )
    assert out.count("NOTIFY Repair 7:") == 1
    assert out.split()[-1] == "stayed"


@pytest.mark.parametrize(
    "cause",
    [
        pytest.param('git init -q "$wt/new"', id="with-git"),
        pytest.param('rm "$wt/.git"', id="no-git-file"),
    ],
)
def test_an_unpushed_commit_of_a_kept_worktree_gets_one_ref(
    tmp_path: Path, cause: str
) -> None:
    out = _run(
        tmp_path,
        'git -C "$wt" commit -q --allow-empty -m unpushed\n'
        + cause
        + """
repair_worktree_prune
repair_worktree_prune
git -C "$REPO" worktree prune --expire=now
git -C "$REPO" for-each-ref --format='%(refname) %(subject)' refs/argus/repair-backup
""",
    )
    ref, subject = out.splitlines()[-1].split()
    assert subject == "unpushed"
    assert out.count("NOTIFY") == 1 and f"is saved as {ref} " in out


def test_a_kept_worktree_with_a_pushed_head_gets_no_ref(tmp_path: Path) -> None:
    out = _run(
        tmp_path,
        """
git init -q "$wt/new"
repair_worktree_prune
git -C "$REPO" for-each-ref refs/argus/repair-backup
""",
    )
    assert out.count("NOTIFY") == 1 and "repair-backup" not in out


def test_a_kept_folder_with_no_git_entry_keeps_its_git_directory(
    tmp_path: Path,
) -> None:
    out = _run(
        tmp_path,
        """
git -C "$wt" submodule --quiet update --init
git -C "$wt/sub" commit -q --allow-empty -m only-here
gitdir="$(git -C "$wt" rev-parse --absolute-git-dir)"
rm "$wt/.git"
repair_worktree_prune
git -C "$REPO" worktree prune --expire=now
git -C "$REPO" gc -q
[ -e "$gitdir/HEAD" ] && [ -e "$gitdir/index" ] && [ -d "$gitdir/logs" ] && echo whole
git --git-dir="$gitdir/modules/sub" log -1 --format=%s
""",
    )
    assert out.splitlines()[-2:] == ["whole", "only-here"]


@pytest.mark.parametrize(
    "cause",
    [
        pytest.param('git -C "$wt" submodule --quiet update --init', id="submodule"),
        pytest.param('rm "$wt/.git"', id="no-git-file"),
        pytest.param(
            'rm "$wt/.git" && git -C "$REPO" worktree prune --expire=now',
            id="not-registered",
        ),
    ],
)
def test_the_steps_in_the_notice_remove_a_kept_worktree(
    tmp_path: Path, cause: str
) -> None:
    out = _run(
        tmp_path,
        cause
        + """
notice="$(repair_worktree_remove "$wt" || true)"
case "$notice" in *"delete that folder"*) rm -rf "$wt" ;; esac
command="${notice##*run \\'}"
(cd "$REPO" && ${command%%\\'*}) && echo ran
[ -e "$wt" ] || echo gone
git -C "$REPO" worktree list --porcelain | grep -c '^worktree '
""",
    )
    assert out.split()[-3:] == ["ran", "gone", "1"]


def test_a_lock_that_fails_is_said_in_the_notice(tmp_path: Path) -> None:
    out = _run(
        tmp_path,
        """
git init -q "$wt/new"
no_lock() { case "$*" in *"worktree lock"*) return 1 ;; esac; git "$@"; }
CMD_GIT=no_lock
repair_worktree_prune
""",
    )
    assert out.count("NOTIFY") == 1 and "Git could not lock it" in out


@pytest.mark.parametrize(
    "work",
    [
        pytest.param(":", id="no-submodule-checkout"),
        pytest.param('git init -q "$wt/ignored/new"', id="ignored-repository"),
        pytest.param('git -C "$REPO" worktree lock "$wt"', id="locked-by-the-run"),
    ],
)
def test_a_worktree_with_nothing_nested_is_removed(tmp_path: Path, work: str) -> None:
    out = _run(
        tmp_path,
        work
        + """
repair_worktree_remove "$wt" || true
[ -e "$wt" ] || [ -e "$RUN_DIR/repair-kept-7" ] || echo removed
repair_worktree_add 7 feature/fixture && echo added
""",
    )
    assert "NOTIFY" not in out
    assert out.split()[-2:] == ["removed", "added"]
