# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A run's commit and push stay off a checkout that is not on the run's branch."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from argus import conventions
from argus.board.reservations import ReservationStore
from argus.gitsync import main
from argus.gitsync.git import git
from argus.gitsync.issue_modes import mode_issue_branch
from argus.gitsync.run_branch import off_run_branch
from driver_publication_fixture import PHASE, DriverPublication
from driver_publication_fixture import (
    driver_publication_fixture as driver_publication_fixture,  # noqa: F401
)
from test_issue_publication_fixture import Publication
from test_issue_publication_fixture import (
    publication_fixture as publication_fixture,  # noqa: F401
)
from test_issue_tick import (
    ROOT,
    tmux_dir,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)
from test_issue_tick import git as plain_git
from test_phase_worktree import NAME, PIPELINE, argus, project, run
from test_phase_worktree import PHASE as SHARED
from test_session_claim import add_phase

OPERATOR = "operator/work"


def _keep_settings(_args: object, **_flags: object) -> None:
    return None


def _operator_work(root: Path) -> str:
    """Put the checkout on the operator's branch, with a commit and an edit."""
    assert git(root, "checkout", "-qb", OPERATOR)[0] == 0
    (root / "tracked.txt").write_text("base\n", encoding="utf-8")
    assert git(root, "add", "tracked.txt")[0] == 0
    assert git(root, "commit", "-qm", "operator commit")[0] == 0
    (root / "tracked.txt").write_text("operator edit\n", encoding="utf-8")
    return git(root, "rev-parse", "HEAD")[1]


def _untouched(root: Path, head: str) -> None:
    assert git(root, "rev-parse", "HEAD")[1] == head
    assert (root / "tracked.txt").read_text(encoding="utf-8") == "operator edit\n"
    assert git(root, "ls-remote", "origin", f"refs/heads/{OPERATOR}")[1] == ""


def test_release_leaves_the_operators_branch_and_edits_alone(
    driver_publication: DriverPublication,
) -> None:
    fixture, number = driver_publication, 100448
    add_phase(fixture, number, "handoff")
    token = ReservationStore(fixture.root).reserve(number, "server-01")
    (fixture.state / "claim").write_text(
        f"{number}\t{token['reservation_id']}\t{token['generation']}\n"
    )
    (fixture.state / "current").write_text(f"{number}\n")
    (fixture.private / "runs" / f"phase-{number}").mkdir()
    head = _operator_work(fixture.root)

    result = fixture.tick("--release")

    assert result.returncode == 0, result.stderr
    _untouched(fixture.root, head)
    saved = json.loads((fixture.state / "release-checkpoint.json").read_text())
    assert saved["action"] == "not-the-run-branch", saved
    assert str(number) not in ReservationStore(fixture.root).read()[0]["phases"]


def test_publish_refuses_the_operators_branch(
    driver_publication: DriverPublication,
) -> None:
    fixture = driver_publication
    head = _operator_work(fixture.root)
    done = subprocess.run(
        [
            sys.executable,
            str(ROOT / "src/argus/gitsync/main.py"),
            "--config",
            str(fixture.config),
            "--mode",
            "publish",
            "--phase",
            str(PHASE),
        ],  # fmt: skip
        cwd=fixture.root,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 2, done.stdout
    assert "is not the branch of phase" in json.loads(done.stdout)["error"]
    _untouched(fixture.root, head)


def test_a_group_member_checkpoints_on_the_groups_one_branch(
    driver_publication: DriverPublication,
) -> None:
    fixture, members = driver_publication, (100448, 100449)
    for number, name in zip(members, ("lowest", "other"), strict=True):
        document = fixture.root / add_phase(fixture, number, name)
        document.write_text(
            document.read_text()
            + "\n### Reservation Group\n\n`together: 100448, 100449`\n"
        )

    def refused() -> dict[str, Any] | None:
        return off_run_branch(
            argparse.Namespace(
                mode="checkpoint", kind="phase", phase="100449", root=str(fixture.root)
            )
        )

    assert refused() is not None
    assert git(fixture.root, "checkout", "-qb", "feature/group-lowest")[0] == 0
    assert refused() is None


def test_issue_checkpoint_leaves_another_issues_branch_alone(
    publication: Publication,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _token, task = publication.claim(1234567)
    mode_issue_branch(publication.root, 1234567, task)
    (publication.root / "code.txt").write_text("edit\n", encoding="utf-8")
    assert git(publication.root, "add", "code.txt")[0] == 0
    head = git(publication.root, "rev-parse", "HEAD")[1]
    monkeypatch.setattr(conventions, "configure_from_args", _keep_settings)
    argv = ["gitsync", "--kind", "issue", "--mode", "checkpoint", "--phase", "1234568"]
    monkeypatch.setattr(sys, "argv", argv)
    assert main.main() == 0
    assert json.loads(capsys.readouterr().out)["action"] == "not-the-run-branch"
    assert git(publication.root, "rev-parse", "HEAD")[1] == head


def test_cleanup_in_the_checkout_commits_only_on_the_runs_branch(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    (root / "data/flow.yaml").write_text(PIPELINE.replace("data/runs/", "runs/"))
    state = root / f"runs/phase-{SHARED}/run.json"
    state.parent.mkdir(parents=True)
    state.write_text("{}\n", encoding="utf-8")

    def clean() -> str:
        done = run(
            config, sys.executable, str(ROOT / "src/argus/gitsync/main.py"),
            "--config", str(config), "--mode", "clean", "--phase", str(SHARED),
        )  # fmt: skip
        assert done.returncode == 0, done.stdout + done.stderr
        return json.loads(done.stdout).get("action", done.stdout)

    head = plain_git(root, "rev-parse", "HEAD")
    assert clean() == "not-the-run-branch"
    assert plain_git(root, "rev-parse", "HEAD") == head
    plain_git(root, "checkout", "-qb", "feature/greet")
    plain_git(root, "push", "-qu", "origin", "feature/greet")
    clean()
    assert plain_git(root, "rev-parse", "HEAD") != head


def test_a_hand_started_session_refuses_an_old_glide_before_any_claim(
    tmp_path: Path,
    exec_dir: Path,
    tmux_dir: Path,  # noqa: F811
) -> None:
    root, config = project(tmp_path, exec_dir, glide="echo '--repo DIR'\n")
    done = argus(
        config, "--session", str(SHARED), f"data/plans/{NAME}.md",
        TMUX_TMPDIR=str(tmux_dir),
    )  # fmt: skip
    assert done.returncode == 1, done.stdout + done.stderr
    assert "has no 'run --run-root' flag" in done.stderr
    assert plain_git(root / "data", "ls-remote", "origin", "refs/heads/claims") == ""


PREFLIGHT = """
source "$1/driver/lib-driver-worktree.sh"
source "$1/driver/lib-driver-config.sh"
lockfree() { "$@"; }
ARGUS="$1" PYTHON="$2" ARGUS_CONFIG_ARGS=(--config "$3") REPO="$4"
PIPELINE="$4/data/flow.yaml" CMD_GLIDE="$5" CMD_TMUX=true PHASES_DIRECTORY=""
work_preflight && echo ready || echo "$PREFLIGHT_REASON"
"""


@pytest.mark.parametrize(
    ("runs", "answer"),
    [("runs/", "ready"), ("data/runs/", "has no 'run --run-root' flag")],
)
def test_only_a_layout_with_a_worktree_needs_run_root(
    tmp_path: Path, exec_dir: Path, runs: str, answer: str
) -> None:
    root, config = project(tmp_path, exec_dir, glide="echo '--repo DIR'\n")
    (root / "data/flow.yaml").write_text(PIPELINE.replace("data/runs/", runs))
    done = run(
        config, "bash", "-c", PREFLIGHT, "bash", str(ROOT / "src/argus"),
        sys.executable, str(config), str(root), str(exec_dir / "glide"),
    )  # fmt: skip
    assert answer in done.stdout, done.stdout + done.stderr
