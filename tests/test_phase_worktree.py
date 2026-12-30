# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A phase runs in its own git worktree, and the main checkout is not touched."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from config_fixture import BASE
from test_issue_tick import (
    MACHINE,
    ROOT,
    checkout,
    git,
    tmux_dir,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)

PHASE = 100001
NAME = f"phase-{PHASE}-greet"
WORKTREE = f".argus-worktrees/phase-{PHASE}"
PIPELINE = """version: 1
run_dir: data/runs/phase-{phase_number:06d}
inputs:
  phase_number: {type: int, required: true}
  phase_file: {required: true}
start: fixture
ends: [completed]
steps:
  fixture:
    stage: stage.md
    bindings: {}
    end: completed
"""
STAGE = "---\nname: Fixture\nharness: hermes:fixture\nplaceholders: {}\n---\nStage.\n"
# A glide stand-in whose one stage commits product work where it is started, then
# calls gitsync with no checkout and no configuration named, as a stage may.
GLIDE = """
import json, os, subprocess, sys
from pathlib import Path

args = sys.argv[1:]
if args == ["run", "--help"]:
    print("--pipeline PATH --repo DIR --run-root DIR")
    raise SystemExit(0)
values = dict(zip(args, args[1:]))
repo = Path(values.get("--repo", os.getcwd()))
os.chdir(repo)
(repo / "product.txt").write_text("work\\n")
subprocess.run(["git", "add", "product.txt"], check=True)
subprocess.run(["git", "commit", "-qm", "phase work"], check=True)
subprocess.run(
    [sys.executable, GITSYNC, "--mode", "checkpoint", "--phase", "PHASE"], check=True
)
run = Path(values.get("--run-root", repo)) / "data/runs/phase-PHASE"
run.mkdir(parents=True, exist_ok=True)
(run / "run.json").write_text(json.dumps({"state": "completed"}))
"""


def project(
    tmp_path: Path, exec_dir: Path, glide: str | None = None
) -> tuple[Path, Path]:
    """A public checkout with a nested private one, and the configuration."""
    root, private = tmp_path / "root", tmp_path / "root/data"
    checkout(tmp_path / "pub.git", root, {"a.txt": "one\n"})
    (root / ".git/info/exclude").write_text("data/\n", encoding="utf-8")
    checkout(
        tmp_path / "priv.git",
        private,
        {
            "flow.yaml": PIPELINE,
            "stage.md": STAGE,
            f"plans/{NAME}.md": "# Greet\n\n- [ ] Greet the caller.\n",
            "runs/.keep": "",
        },
    )
    (tmp_path / "machine.id").write_text(MACHINE + "\n", encoding="utf-8")
    if glide is None:
        source = exec_dir / "glide.py"
        gitsync = str(ROOT / "src/argus/gitsync/main.py")
        source.write_text(
            f"GITSYNC = {gitsync!r}\n" + GLIDE.replace("PHASE", str(PHASE)),
            encoding="utf-8",
        )
        glide = f'exec "{sys.executable}" "{source}" "$@"\n'
    stub = exec_dir / "glide"
    stub.write_text("#!/bin/sh\n" + glide, encoding="utf-8")
    stub.chmod(0o755)
    document: dict[str, Any] = json.loads(json.dumps(BASE))
    document.update(
        {
            "repo-root": str(root),
            "pipeline": str(private / "flow.yaml"),
            "number-input": "phase_number",
            "file-input": "phase_file",
            "phases": {
                "repo": str(private),
                "directory": "plans",
                "branch": "master",
                "remote": "origin",
            },
            "board": {
                "repo": str(private),
                "file": "coordination/phases.json",
                "branch": "claims",
                "remote": "origin",
            },
            "machine": {"id-file": str(tmp_path / "machine.id")},
        }
    )
    document["driver"].update({"runs": str(private / "runs"), "state": "driver-state"})
    document["commands"].update(
        {"glide": str(stub), "python": sys.executable, "hermes": str(stub)}
    )
    config = tmp_path / "config.json"
    config.write_text(json.dumps(document), encoding="utf-8")
    return root, config


def run(config: Path, *command: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        cwd=config.parent / "root",
        env={**os.environ, "DISABLE_NOTIFY": "1", **env},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )


def argus(config: Path, *flags: str, **env: str) -> subprocess.CompletedProcess[str]:
    return run(config, str(ROOT / "bin/argus"), "--config", str(config), *flags, **env)


def worktree(config: Path, action: str) -> str:
    done = run(
        config,
        sys.executable,
        "-P",
        str(ROOT / "src/argus/phase_worktree.py"),
        action,
        "--config",
        str(config),
        "--root",
        str(config.parent / "root"),
        "--phase",
        str(PHASE),
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout.strip()


def test_a_phase_run_commits_and_pushes_from_its_worktree(
    tmp_path: Path,
    exec_dir: Path,
    tmux_dir: Path,  # noqa: F811
) -> None:
    root, config = project(tmp_path, exec_dir)
    tick = argus(config, TMUX_TMPDIR=str(tmux_dir))
    state = root / "data/runs/driver-state"
    deadline = time.monotonic() + 90
    ended = root / f"data/runs/phase-{PHASE}/run.json"
    while time.monotonic() < deadline:
        if ended.exists() and not (root / WORKTREE).exists():
            break
        time.sleep(0.2)
    logs = tick.stdout + tick.stderr
    for log in sorted(state.glob("*.log")):
        logs += f"\n== {log.name}\n" + log.read_text(errors="replace")
    pushed = git(tmp_path / "pub.git", "for-each-ref", "--format=%(refname:short)")
    branches = [name for name in pushed.split() if name != "master"]
    assert len(branches) == 1, logs
    shown = git(tmp_path / "pub.git", "show", f"{branches[0]}:product.txt")
    assert shown == "work\n", logs
    # The main checkout stayed on its base branch, with a clean tree.
    assert git(root, "rev-parse", "--abbrev-ref", "HEAD").strip() == "master", logs
    assert git(root, "status", "--porcelain") == "", logs
    assert not (root / "product.txt").exists(), logs
    assert not (root / WORKTREE).exists(), logs


def test_closing_keeps_uncommitted_work_and_never_deletes_run_state(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    tree = Path(worktree(config, "open"))
    assert tree == (root / WORKTREE).resolve()
    assert git(tree, "status", "--porcelain") == ""
    assert git(root, "status", "--porcelain") == ""
    # The private data is the main checkout's own, through the link.
    (tree / "data/runs/note").write_text("run state\n", encoding="utf-8")
    (tree / "loose.txt").write_text("not committed\n", encoding="utf-8")
    assert "uncommitted" in worktree(config, "close")
    assert (tree / "loose.txt").exists()
    assert worktree(config, "path") == str(tree)
    (tree / "loose.txt").unlink()
    assert worktree(config, "close") == ""
    assert not tree.exists()
    assert worktree(config, "path") == str(root.resolve())
    assert (root / "data/runs/note").read_text() == "run state\n"
    assert (root / f"data/plans/{NAME}.md").exists()


def test_closing_keeps_a_commit_that_is_on_no_remote(
    tmp_path: Path, exec_dir: Path
) -> None:
    _root, config = project(tmp_path, exec_dir)
    tree = Path(worktree(config, "open"))
    git(tree, "commit", "-q", "--allow-empty", "-m", "only here")
    assert "no remote" in worktree(config, "close")
    assert tree.exists()


def test_a_submodule_data_folder_is_linked_and_the_worktree_still_goes(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    (root / ".git/info/exclude").write_text("", encoding="utf-8")
    git(root, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
        "--force", str(tmp_path / "priv.git"), "data")  # fmt: skip
    git(root, "commit", "-q", "-m", "data is a submodule")
    git(root, "push", "-q")
    tree = Path(worktree(config, "open"))
    assert (tree / "data").is_symlink()
    assert git(tree, "status", "--porcelain") == ""
    assert worktree(config, "close") == ""
    assert not tree.exists()
    assert (root / f"data/plans/{NAME}.md").exists()


def test_run_state_kept_in_the_checkout_keeps_the_run_there(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    flow = root / "data/flow.yaml"
    flow.write_text(PIPELINE.replace("data/runs/", "runs/"), encoding="utf-8")
    assert worktree(config, "open") == str(root.resolve())
    assert not (root / WORKTREE).exists()


def test_the_driver_logs_why_no_worktree_is_used(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    flow = root / "data/flow.yaml"
    flow.write_text(PIPELINE.replace("data/runs/", "runs/"), encoding="utf-8")
    script = """
source "$1"
log() { printf 'log: %s\\n' "$*"; }
PYTHON="$2" ARGUS="$3" ARGUS_CONFIG_ARGS=(--config "$4") REPO="$5" RUN_DIR="$6"
phase_worktree_session 100001 plans/phase-100001-greet.md
printf '%s\\n' "$PHASE_WORKTREE"
"""
    done = run(
        config,
        "bash",
        "-c",
        script,
        "bash",
        str(ROOT / "src/argus/driver/lib-driver-worktree.sh"),
        sys.executable,
        str(ROOT / "src/argus"),
        str(config),
        str(root),
        str(tmp_path / "driver"),
    )
    assert "log: worktree: phase 100001: no worktree is used" in done.stdout, (
        done.stdout + done.stderr
    )
    assert done.stdout.rstrip().endswith(str(root)), done.stdout


@pytest.mark.parametrize("linked", ["info/exclude", "info"])
def test_a_linked_exclude_file_or_info_folder_is_not_written_through(
    tmp_path: Path, exec_dir: Path, linked: str
) -> None:
    root, config = project(tmp_path, exec_dir)
    outside = tmp_path / "shared-info"
    outside.mkdir()
    shared = outside / "exclude"
    shared.write_text("data/\n", encoding="utf-8")
    name = root / ".git" / linked
    if name.is_dir():
        shutil.rmtree(name)
    else:
        name.unlink()
    name.symlink_to(shared if linked == "info/exclude" else outside)
    done = run(
        config, sys.executable, "-P", str(ROOT / "src/argus/phase_worktree.py"),
        "open", "--config", str(config), "--root", str(root), "--phase", str(PHASE),
    )  # fmt: skip
    assert done.returncode == 1, done.stdout + done.stderr
    assert f"{linked} is a symbolic link" in done.stderr
    assert shared.read_text(encoding="utf-8") == "data/\n"
    assert not (root / WORKTREE).exists()


def test_a_glide_without_run_root_is_refused_before_any_claim(
    tmp_path: Path, exec_dir: Path
) -> None:
    _root, config = project(tmp_path, exec_dir, glide="echo '--repo DIR'\n")
    tick = argus(config)
    log = config.parent / "root/data/runs/driver-state/driver.log"
    output = tick.stdout + tick.stderr + log.read_text(encoding="utf-8")
    assert "has no 'run --run-root' flag" in output, output
    claims = git(tmp_path / "priv.git", "for-each-ref", "--format=%(refname:short)")
    assert "claims" not in claims.split(), output


def test_opening_leaves_the_record_of_another_worktree(
    tmp_path: Path, exec_dir: Path
) -> None:
    root, config = project(tmp_path, exec_dir)
    own = tmp_path / "own"
    git(root, "worktree", "add", "--quiet", "--detach", str(own))
    shutil.rmtree(own)
    worktree(config, "open")
    assert str(own.resolve()) in git(root, "worktree", "list", "--porcelain")
    # The record of the run's own path, whose folder is gone, is taken over.
    shutil.rmtree(root / WORKTREE)
    assert Path(worktree(config, "open")) == (root / WORKTREE).resolve()
    assert (root / WORKTREE / ".git").is_file()
