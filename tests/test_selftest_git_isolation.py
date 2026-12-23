# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The self-tests and the test suite run git with a fixed configuration.

A host's global git config would reach every fixture repository a self-test or a
test builds. A machine-wide ``core.hooksPath`` starts its hooks inside each
fixture git call, which made the readiness report several times slower on the
machine this was reported from, and a hook that fails, or a signing format with no
key, fails a run for a reason that is not in Argus.

The hostile config below is such a setting: a global ``core.hooksPath`` whose
``reference-transaction`` hook fails every git command that reads it. A run that
still reads the host's config cannot reach its verdict, so each self-test is run
as its own process with that config in the environment.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from argus.gitsync import selftest as gitsync_selftest
from driver_maintenance_support import shell

ARGUS = Path(__file__).resolve().parents[1]

#: Every git command that reads this hook fails.
FAILING_HOOK = "#!/bin/sh\nexit 1\n"

#: Self-tests by entry point and the argument that runs them: `--self-test`, or
#: the `self-test` subcommand for the board tool, which has no such flag. The
#: readiness report runs the first two.
SELF_TESTS = (
    ("select/next_phase.py", "--self-test"),
    ("board/reservations.py", "self-test"),
    ("select/group.py", "--self-test"),
)


def _hostile_global_config(exec_dir: Path) -> Path:
    """A global git config whose hooks fail, written where the host runs them.

    The hook needs its executable bit and the host has to really run it, so this
    comes from the ``exec_dir`` fixture and not from a bare temporary directory:
    on a ``noexec`` mount the kernel would refuse the hook and the check would
    pass for the wrong reason.
    """
    hooks = exec_dir / "hostile-hooks"
    hooks.mkdir()
    hook = hooks / "reference-transaction"
    hook.write_text(FAILING_HOOK, encoding="utf-8")
    hook.chmod(0o755)
    config = exec_dir / "hostile-gitconfig"
    config.write_text(f"[core]\n\thooksPath = {hooks}\n", encoding="utf-8")
    return config


@pytest.mark.parametrize("entry, self_test_arg", SELF_TESTS)
def test_self_test_ignores_the_host_global_git_config(
    entry: str, self_test_arg: str, exec_dir: Path, tmp_path: Path
) -> None:
    """Each self-test must pass on a machine whose global git hooks fail.

    The run gets its own ``TMPDIR`` because the coordination self-test counts the
    scratch checkouts under the temporary directory it is given. A shared one
    would make that count read a concurrent run's checkouts.
    """
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    env = dict(
        os.environ,
        GIT_CONFIG_GLOBAL=str(_hostile_global_config(exec_dir)),
        GIT_CONFIG_NOSYSTEM="1",
        TMPDIR=str(scratch),
    )
    result = subprocess.run(
        [sys.executable, str(ARGUS / "src/argus" / entry), self_test_arg],
        cwd=ARGUS,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, f"{entry}:\n{result.stdout}\n{result.stderr}"


def test_the_driver_self_test_ignores_the_host_global_git_config(
    exec_dir: Path,
) -> None:
    """One case is enough: the fixture every case builds is what runs git."""
    interpreter = str(Path(sys.executable).parent)
    env = dict(
        os.environ,
        GIT_CONFIG_GLOBAL=str(_hostile_global_config(exec_dir)),
        PATH=f"{interpreter}{os.pathsep}{os.environ['PATH']}",
        SELFTEST_CASES="git_ceiling",
    )
    result = subprocess.run(
        [sys.executable, str(ARGUS / "bin/argus"), "--self-test"],
        cwd=ARGUS,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"


def test_the_sync_self_test_isolates_git_before_its_checks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The sync self-test takes minutes, so a stand-in takes the place of its checks."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "host-gitconfig"))
    seen: list[str] = []

    def checks() -> list[dict[str, object]]:
        seen.append(os.environ["GIT_CONFIG_GLOBAL"])
        return []

    monkeypatch.setattr(gitsync_selftest, "self_test_checks", checks)
    assert gitsync_selftest.self_test() == 0
    assert seen == [os.devnull]


def test_the_suite_ignores_the_host_global_git_config(tmp_path: Path) -> None:
    """A test that a host signing format broke, run with that format set."""
    config = tmp_path / "gitconfig"
    config.write_text("[gpg]\n\tformat = ssh\n", encoding="utf-8")
    test = (
        "tests/test_gitsync_base_sync.py"
        "::test_merge_applied_but_not_committed_is_named_as_such"
    )
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test],
        cwd=ARGUS,
        env=dict(os.environ, GIT_CONFIG_GLOBAL=str(config)),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"


def test_the_driver_maintenance_harness_ignores_the_host_git_config(
    tmp_path: Path,
) -> None:
    """It builds its own environment, so it must name both settings itself."""
    seen = shell(
        tmp_path,
        'printf "%s %s" "${GIT_CONFIG_GLOBAL-unset}" "${GIT_CONFIG_NOSYSTEM-unset}"',
    )
    assert seen == f"{os.devnull} 1"
