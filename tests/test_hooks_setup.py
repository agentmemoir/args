# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The hook setup installs only when the pre_run hook refuses, and backs up first."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime, tzinfo
from pathlib import Path

import pytest

from argus import conventions, hooks_setup

CHECK_SCRIPT = """\
import pathlib, sys
hook = pathlib.Path(".git/hooks/pre-commit")
if hook.is_file() and "exit 0" in hook.read_text(encoding="utf-8"):
    sys.exit(0)
print("no hooks installed", file=sys.stderr)
sys.exit(1)
"""

INSTALL_SCRIPT = """\
import pathlib
hooks = pathlib.Path(".git/hooks")
hooks.mkdir(parents=True, exist_ok=True)
(hooks / "pre-commit").write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
"""


@pytest.fixture(autouse=True)
def git_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conventions, "_settings", {"commands.git": "git"})


@pytest.fixture
def git_exe() -> str:
    found = shutil.which("git")
    assert found is not None
    return found


@pytest.fixture
def checkout(
    tmp_path: Path, git_exe: str, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Path]:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo = tmp_path / "work"
    repo.mkdir()
    subprocess.run([git_exe, "init", "-q", str(repo)], check=True)
    check = tmp_path / "check_hooks.py"
    check.write_text(CHECK_SCRIPT, encoding="utf-8")
    pipeline = tmp_path / "pipeline.yaml"
    pipeline.write_text(
        f"hooks:\n  pre_run: {[sys.executable, str(check)]!r}\n", encoding="utf-8"
    )
    installer = tmp_path / "install_hooks.py"
    installer.write_text(INSTALL_SCRIPT, encoding="utf-8")
    run_dir = tmp_path / "state"
    run_dir.mkdir()
    return {
        "repo": repo,
        "pipeline": pipeline,
        "installer": installer,
        "run_dir": run_dir,
    }


def _install_argv(installer: Path) -> list[str]:
    return [sys.executable, str(installer)]


def _backup_named(checkout: dict[str, Path]) -> str:
    [backup] = (checkout["run_dir"] / "hooks-backup").iterdir()
    return f"backup {backup}"


def test_present_hooks_change_nothing(checkout: dict[str, Path]) -> None:
    hooks = checkout["repo"] / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    (hooks / "pre-commit").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(checkout["installer"]),
    )
    assert status == 0
    assert line.startswith("hooks: present")
    assert not (checkout["run_dir"] / "hooks-backup").exists()


def test_missing_hooks_are_installed_after_a_backup(checkout: dict[str, Path]) -> None:
    hooks = checkout["repo"] / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    (hooks / "post-commit").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(checkout["installer"]),
    )
    assert status == 0, line
    assert line.startswith("hooks: installed with")
    backups = list((checkout["run_dir"] / "hooks-backup").iterdir())
    assert len(backups) == 1
    assert (backups[0] / "hooks" / "post-commit").exists()
    assert str(backups[0]) in line


def test_the_backup_copies_a_symlink_as_a_link(checkout: dict[str, Path]) -> None:
    hooks = checkout["repo"] / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    outside = checkout["repo"].parent / "outside.txt"
    outside.write_text("not part of the hooks\n", encoding="utf-8")
    (hooks / "outside").symlink_to(outside)
    (hooks / "dangling").symlink_to(hooks / "gone")
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(checkout["installer"]),
    )
    assert status == 0, line
    [backup] = (checkout["run_dir"] / "hooks-backup").iterdir()
    assert (backup / "hooks" / "outside").readlink() == outside
    assert (backup / "hooks" / "dangling").readlink() == hooks / "gone"
    saved = backup / "linked-content"
    assert [path.name for path in saved.iterdir()] == ["outside"]
    assert (saved / "outside").read_text(encoding="utf-8") == "not part of the hooks\n"


def test_the_old_content_of_a_linked_hook_can_be_restored(
    checkout: dict[str, Path],
) -> None:
    hooks = checkout["repo"] / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    shared = checkout["repo"].parent / "shared-pre-commit"
    old = "#!/bin/sh\nexit 1  # the old hook\n"
    shared.write_text(old, encoding="utf-8")
    (hooks / "pre-commit").symlink_to(shared)
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(checkout["installer"]),
    )
    assert status == 0, line
    assert shared.read_text(encoding="utf-8") != old, "nothing was written through"
    [backup] = (checkout["run_dir"] / "hooks-backup").iterdir()
    assert (backup / "linked-content" / "pre-commit").read_text("utf-8") == old


def test_a_hooks_folder_git_does_not_name_installs_nothing(
    checkout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    # git refuses a checkout that another user owns, so it names no hooks folder.
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(checkout["installer"]),
    )
    assert status == 1, line
    assert line.startswith("Needs You."), line
    assert "\n" not in line, line
    assert not (checkout["repo"] / ".git" / "hooks" / "pre-commit").exists()


def test_a_failed_copy_leaves_no_folder_and_a_retry_works(
    checkout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Frozen(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Frozen:
            return cls(2026, 1, 2, 3, 4, 5, tzinfo=tz)

    monkeypatch.setattr(hooks_setup, "datetime", Frozen)
    hooks = checkout["repo"] / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    os.mkfifo(hooks / "post-commit")
    backups = checkout["run_dir"] / "hooks-backup"
    argv = _install_argv(checkout["installer"])
    run = (checkout["run_dir"], checkout["repo"], checkout["pipeline"], argv)

    status, line = hooks_setup.ensure_hooks(*run)

    assert status == 1, line
    assert list(backups.iterdir()) == []
    (hooks / "post-commit").unlink()
    # Two installs within the same second keep two backups.
    for expected in (1, 2):
        (hooks / "pre-commit").unlink(missing_ok=True)
        status, line = hooks_setup.ensure_hooks(*run)
        assert status == 0, line
        assert len(list(backups.iterdir())) == expected


@pytest.mark.parametrize("blocker", ["a named pipe", "no backup folder"])
def test_a_failed_backup_is_one_needs_you_and_installs_nothing(
    checkout: dict[str, Path], blocker: str
) -> None:
    hooks = checkout["repo"] / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    if blocker == "a named pipe":
        os.mkfifo(hooks / "post-commit")
    else:
        (checkout["run_dir"] / "hooks-backup").write_text("", encoding="utf-8")
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(checkout["installer"]),
    )
    assert status == 1, line
    assert line.startswith("Needs You."), line
    assert "\n" not in line, line
    assert "back up" in line, line
    assert not (hooks / "pre-commit").exists()


def test_missing_hooks_without_the_command_is_one_needs_you(
    checkout: dict[str, Path],
) -> None:
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"], checkout["repo"], checkout["pipeline"], None
    )
    assert status == 1
    assert line.startswith("Needs You.")
    assert "commands.hooks-install" in line
    assert "check: the pre_run hook line reads accepted" in line
    assert not (checkout["repo"] / ".git" / "hooks" / "pre-commit").exists()


def test_a_failing_install_command_is_named(checkout: dict[str, Path]) -> None:
    failing = checkout["repo"].parent / "fail_install.py"
    failing.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(failing),
    )
    assert status == 1
    assert "exited 3" in line
    assert _backup_named(checkout) in line


@pytest.mark.parametrize("fault", ["missing", "slow"])
def test_an_install_command_that_cannot_finish_is_one_needs_you(
    checkout: dict[str, Path], monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    if fault == "missing":
        command = [str(checkout["run_dir"] / "no-such-installer")]
    else:
        monkeypatch.setattr(hooks_setup, "INSTALL_TIMEOUT_S", 1)
        command = [sys.executable, "-c", "import time; time.sleep(30)"]
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"], checkout["repo"], checkout["pipeline"], command
    )
    assert status == 1, line
    assert line.startswith("Needs You."), line
    assert "\n" not in line, line
    assert _backup_named(checkout) in line, line


def test_an_install_command_that_prints_other_than_utf_8_still_installs(
    checkout: dict[str, Path],
) -> None:
    noisy = checkout["repo"].parent / "noisy_install.py"
    noisy.write_text(
        INSTALL_SCRIPT + "import sys\nsys.stdout.buffer.write(b'\\xff\\n')\n",
        encoding="utf-8",
    )
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(noisy),
    )
    assert status == 0, line


def test_a_hook_that_still_refuses_after_install_is_named(
    checkout: dict[str, Path],
) -> None:
    noop = checkout["repo"].parent / "noop_install.py"
    noop.write_text("pass\n", encoding="utf-8")
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(noop),
    )
    assert status == 1
    assert "still refuses" in line
    assert _backup_named(checkout) in line


@pytest.mark.parametrize("fault", ["missing", "not executable"])
def test_a_configured_git_that_cannot_run_is_a_named_refusal(
    checkout: dict[str, Path], monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    # Given a refusing hook and a commands.git that cannot run, when the hook
    # install is asked for, then Argus refuses by name and does not crash or install.
    command = checkout["run_dir"] / "no-git"
    if fault == "not executable":
        command.write_text("", encoding="utf-8")
    monkeypatch.setattr(conventions, "_settings", {"commands.git": str(command)})
    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(checkout["installer"]),
    )
    assert status == 1, line
    assert line.startswith("Needs You."), line
    assert "commands.git" in line, line
    assert not (checkout["repo"] / ".git" / "hooks" / "pre-commit").exists()


def test_a_hooks_path_that_is_not_utf_8_installs_nothing(
    checkout: dict[str, Path], git_exe: str
) -> None:
    config = [git_exe, "-C", str(checkout["repo"]), "config", "core.hooksPath"]
    subprocess.run([*config, b"h\xff"], check=True)

    status, line = hooks_setup.ensure_hooks(
        checkout["run_dir"],
        checkout["repo"],
        checkout["pipeline"],
        _install_argv(checkout["installer"]),
    )

    assert status == 1, line
    assert line.startswith("Needs You."), line
    assert "\n" not in line, line
    assert "not UTF-8" in line, line
    assert "set core.hooksPath to a UTF-8 path" in line, line
    assert not (checkout["repo"] / ".git" / "hooks" / "pre-commit").exists()
