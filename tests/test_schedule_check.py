# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The schedule check reads the crontab and never edits it."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from argus import schedule_check

ENTRY = "/opt/argus/bin/argus"


def _completed(
    returncode: int, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(["crontab", "-l"], returncode, stdout, stderr)


def _flock_installed(_name: str) -> str:
    return "/usr/bin/flock"


def test_an_active_line_for_this_config_is_present(tmp_path: Path) -> None:
    config = tmp_path / "argus.jsonc"
    config.write_text("{}\n", encoding="utf-8")
    text = f"*/5 * * * * {ENTRY} --config {config}\n"
    assert schedule_check.runs_config(text, config)
    assert schedule_check.runs_config(f"*/5 * * * * x --config={config}\n", config)


def test_a_commented_line_or_another_config_does_not_count(tmp_path: Path) -> None:
    config = tmp_path / "argus.jsonc"
    config.write_text("{}\n", encoding="utf-8")
    other = tmp_path / "other.jsonc"
    assert not schedule_check.runs_config(
        f"# */5 * * * * {ENTRY} --config {config}\n", config
    )
    assert not schedule_check.runs_config(
        f"*/5 * * * * {ENTRY} --config {other}\n", config
    )


def test_a_missing_line_gives_one_needs_you_with_the_line_and_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "argus.jsonc"
    config.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(schedule_check, "read_crontab", lambda: ("none", ""))
    line = schedule_check.report(config, tmp_path / "state", ENTRY)
    assert line.startswith("Needs You. No crontab line runs this configuration")
    assert f"--config {config.resolve()}" in line
    assert "crontab -e" in line
    assert "crontab -l | grep -F" in line


def test_an_unreadable_crontab_is_unknown_not_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "argus.jsonc"
    config.write_text("{}\n", encoding="utf-8")

    def cannot_run(*_args: object, **_kwargs: object) -> None:
        raise OSError(2, "No such file or directory")

    monkeypatch.setattr(subprocess, "run", cannot_run)
    line = schedule_check.report(config, tmp_path / "state", ENTRY)
    assert line.startswith("schedule: unknown (crontab could not be run")


def test_no_crontab_for_the_user_reads_as_none(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_crontab(
        *_args: object, **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        return _completed(1, stderr="no crontab for user\n")

    monkeypatch.setattr(subprocess, "run", no_crontab)
    assert schedule_check.read_crontab() == ("none", "")


def test_the_exact_line_uses_flock_when_it_is_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "argus.jsonc"

    monkeypatch.setattr(schedule_check.shutil, "which", _flock_installed)
    lock = (tmp_path / "state").resolve() / "cron.lock"
    line = schedule_check.exact_line(config, tmp_path / "state", ENTRY)
    assert line == (
        f"*/5 * * * * [ ! -L {lock} ] && {{ [ -f {lock} ] || [ ! -e {lock} ]; }} "
        f"|| exec {ENTRY} --config {config.resolve()}; "
        f"flock -n {lock} {ENTRY} --config {config.resolve()}"
    )
    assert schedule_check.runs_config(line, config)


def test_the_line_runs_a_tick_when_the_cron_lock_name_is_no_link(
    tmp_path: Path, exec_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "argus.jsonc"
    config.write_text("{}\n", encoding="utf-8")
    run_dir = tmp_path / "state"
    run_dir.mkdir()
    marker = tmp_path / "ran"
    entry = exec_dir / "entry"
    entry.write_text(f'#!/bin/sh\ntouch "{marker}"\n', encoding="utf-8")
    entry.chmod(0o700)
    stub = exec_dir / "flock"
    stub.write_text('#!/bin/sh\nshift 2\nexec "$@"\n', encoding="utf-8")
    stub.chmod(0o700)
    monkeypatch.setattr(schedule_check.shutil, "which", _flock_installed)
    command = schedule_check.exact_line(config, run_dir, str(entry)).split(" ", 5)[5]

    done = subprocess.run(  # noqa: S603 - argv list, no shell
        ["/bin/sh", "-c", command],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{exec_dir}{os.pathsep}{os.environ['PATH']}"},
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert marker.exists()


def test_the_line_runs_a_tick_without_flock_on_a_linked_cron_lock(
    tmp_path: Path, exec_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "argus.jsonc"
    config.write_text("{}\n", encoding="utf-8")
    run_dir = tmp_path / "state"
    run_dir.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("ORIGINAL\n", encoding="utf-8")
    (run_dir / "cron.lock").symlink_to(outside)
    marker = tmp_path / "ran"
    entry = exec_dir / "entry"
    entry.write_text(f'#!/bin/sh\ntouch "{marker}"\nexit 1\n', encoding="utf-8")
    entry.chmod(0o700)
    stub = exec_dir / "flock"
    stub.write_text(f'#!/bin/sh\ntouch "{marker}.flock"\n', encoding="utf-8")
    stub.chmod(0o700)
    monkeypatch.setattr(schedule_check.shutil, "which", _flock_installed)
    command = schedule_check.exact_line(config, run_dir, str(entry)).split(" ", 5)[5]

    done = subprocess.run(  # noqa: S603 - argv list, no shell
        ["/bin/sh", "-c", command],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{exec_dir}{os.pathsep}{os.environ['PATH']}"},
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert marker.exists(), "no tick ran, so no notice can be raised"
    assert not marker.with_name("ran.flock").exists()
    assert (run_dir / "cron.lock").is_symlink()
    assert outside.read_text(encoding="utf-8") == "ORIGINAL\n"


def test_a_run_without_a_configuration_prints_unknown_and_exits_zero() -> None:
    assert schedule_check.main(["schedule_check.py", "", "state", ENTRY]) == 0


def _stub_flock(marker: Path) -> str:
    # Stands in for util-linux flock, which opens its file before it locks it.
    return f"flock() {{ exec 3<\"$2\"; : > '{marker}'; }}\n"


def test_a_named_pipe_at_the_cron_lock_name_is_never_opened_by_flock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(schedule_check.shutil, "which", _flock_installed)
    config = tmp_path / "argus.jsonc"
    config.write_text("{}\n", encoding="utf-8")
    run_dir = tmp_path / "state"
    run_dir.mkdir()
    os.mkfifo(run_dir / "cron.lock")
    marker = tmp_path / "flock-ran"
    command = schedule_check.exact_line(config, run_dir, "/usr/bin/true").split(" ", 5)[
        5
    ]
    run = subprocess.run(
        ["sh", "-c", _stub_flock(marker) + command],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert not marker.exists()


def test_a_regular_cron_lock_still_runs_under_flock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(schedule_check.shutil, "which", _flock_installed)
    config = tmp_path / "argus.jsonc"
    config.write_text("{}\n", encoding="utf-8")
    run_dir = tmp_path / "state"
    run_dir.mkdir()
    (run_dir / "cron.lock").write_text("", encoding="utf-8")
    marker = tmp_path / "flock-ran"
    command = schedule_check.exact_line(config, run_dir, "/usr/bin/true").split(" ", 5)[
        5
    ]
    run = subprocess.run(
        ["sh", "-c", _stub_flock(marker) + command],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert marker.exists()
