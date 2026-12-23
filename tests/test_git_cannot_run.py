# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A git that cannot run, or writes output that is not UTF-8, is a ``ConfigError``.

The wrapper decides both once, so a caller that reports a ``ConfigError`` in one
line never ends with a traceback, and a caller that skips one stale folder on a
``ConfigError`` does not skip every folder in silence.
"""

import subprocess
from pathlib import Path

import pytest

from argus import conventions
from argus.gitsync import base_sync_cli, repair_cli
from argus.gitsync.git import ConfigError, git
from argus.gitsync.mode_clean import mode_clean
from driver_fence_fixture import PHASE, make_repo


def _use_a_git_that_cannot_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **others: str
) -> None:
    binary = tmp_path / "git-without-the-execute-bit"
    binary.write_text("", encoding="utf-8")
    monkeypatch.setattr(conventions, "_settings", {})
    conventions.configure({"commands.git": str(binary), **others})


def test_a_git_that_cannot_start_is_one_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _use_a_git_that_cannot_start(tmp_path, monkeypatch)
    code = base_sync_cli.main(["--repo", str(tmp_path), "--pr-branch", "topic"])
    assert code == 2
    assert capsys.readouterr().out == (
        "base-sync: configuration error: commands.git cannot run: Permission denied\n"
    )


def test_git_output_that_is_not_utf_8_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(conventions, "_settings", {})
    conventions.configure({"commands.git": "git"})
    git(tmp_path, "init", "-q")
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "test.value", b"\xff"], check=True
    )
    with pytest.raises(ConfigError) as caught:
        git(tmp_path, "config", "test.value")
    assert str(caught.value) == "git config wrote output that is not UTF-8"


def test_a_clean_sweep_does_not_skip_a_git_that_cannot_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path, monkeypatch)
    run_dir = root / "runs" / f"phase-{PHASE}"
    run_dir.mkdir(parents=True)
    (run_dir / "ledger.json").write_text("{}\n", encoding="utf-8")
    _use_a_git_that_cannot_start(
        tmp_path, monkeypatch, **{"repo-root": str(root), "driver.runs": "runs"}
    )
    with pytest.raises(ConfigError, match="commands.git cannot run"):
        mode_clean(root)


def test_a_repair_listing_does_not_skip_a_git_that_cannot_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "issue-7").mkdir()
    _use_a_git_that_cannot_start(tmp_path, monkeypatch)

    def runs_dir(_root: object) -> Path:
        return tmp_path

    def scope(root: Path, _number: int) -> tuple[int, str, str]:
        return git(root, "rev-parse")

    monkeypatch.setattr(repair_cli.conventions, "runs_dir", runs_dir)
    monkeypatch.setattr(repair_cli, "issue_scope", scope)
    with pytest.raises(ConfigError, match="commands.git cannot run"):
        repair_cli.issue_pull_requests(tmp_path)
