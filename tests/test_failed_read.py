# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A failed or partial read stops; it is never taken as clean or empty (#487)."""

import os
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from argus import conventions
from argus.gitsync.git import (
    ConfigError,
    ReadFailed,
    default_remote,
    dirty_paths,
    git_read,
    is_git_repo,
)
from argus.gitsync.merge import conflicts_left
from argus.gitsync.runstate import commit_leftover_run_state, runstate_repo
from argus.select.next_phase import main


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    ).stdout.strip()


def _repo(path: Path) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "test")
    (path / "README.md").write_text("base\n", encoding="utf-8")
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "init")
    return path


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(conventions, "_settings", {"commands.git": "git"})
    return _repo(tmp_path / "work")


@pytest.fixture
def locked(repo: Path) -> Iterator[Path]:
    """A folder git cannot open: status exits 0 and leaves its files out."""
    folder = repo / "locked"
    folder.mkdir()
    (folder / "new.txt").write_text("left over\n", encoding="utf-8")
    folder.chmod(0)
    yield folder
    folder.chmod(0o700)


def test_a_status_that_fails_is_not_a_clean_tree(repo: Path) -> None:
    (repo / ".git/index").write_bytes(b"not an index")
    with pytest.raises(ConfigError, match=f"status.*{repo}"):
        dirty_paths(repo)


def test_a_status_that_leaves_a_folder_out_is_not_a_clean_tree(
    repo: Path, locked: Path
) -> None:
    with pytest.raises(ConfigError, match=f"could not open directory '{locked.name}/'"):
        dirty_paths(repo)


def test_a_checkout_git_cannot_read_is_not_skipped_as_a_plain_folder(
    tmp_path: Path, repo: Path
) -> None:
    broken = repo / "data"
    broken.mkdir()
    (broken / ".git").write_text("gitdir: /nonexistent/gitdir\n", encoding="utf-8")
    plain = tmp_path / "plain"
    plain.mkdir()
    assert not is_git_repo(plain)
    assert not is_git_repo(tmp_path / "missing")
    with pytest.raises(ReadFailed, match=str(broken)):
        conflicts_left([broken])


def test_a_filter_that_warns_does_not_fail_the_unmerged_read(repo: Path) -> None:
    (repo / ".gitattributes").write_text("*.dat filter=noisy\n", encoding="utf-8")
    (repo / "data.dat").write_text("data\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "data")
    _git(repo, "checkout", "-q", "-b", "side")
    (repo / "README.md").write_text("side\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-a", "-m", "side")
    _git(repo, "checkout", "-q", "main")
    (repo / "README.md").write_text("main\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-a", "-m", "main")
    _git(repo, "config", "filter.noisy.clean", "echo noise >&2; cat")
    with pytest.raises(subprocess.CalledProcessError):
        _git(repo, "merge", "side")
    os.utime(repo / "data.dat", (0, 0))  # git now has to read the file again

    assert conflicts_left([repo])[0]["conflicted"] == ["README.md"]


def test_a_run_folder_whose_checkout_git_cannot_read_is_not_given_to_the_board(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = repo / "data"
    data.mkdir()
    (data / ".git").write_text("gitdir: /nonexistent/gitdir\n", encoding="utf-8")
    monkeypatch.setattr(
        conventions,
        "_settings",
        {
            "commands.git": "git",
            "board.repo": str(_repo(tmp_path / "board")),
            "driver.runs": str(data / "runs"),
        },
    )
    with pytest.raises(ConfigError, match=f"show-toplevel.*{data}"):
        runstate_repo(repo)


def test_a_project_checkout_git_cannot_read_is_not_skipped_as_no_checkout(
    tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = tmp_path / "project"
    broken.mkdir()
    (broken / ".git").write_text("gitdir: /nonexistent/gitdir\n", encoding="utf-8")
    settings = {"commands.git": "git", "driver.runs": str(repo / "runs")}
    monkeypatch.setattr(conventions, "_settings", settings)
    with pytest.raises(ConfigError, match=f"show-toplevel.*{broken}"):
        commit_leftover_run_state(broken, "close out")


def test_a_phases_folder_that_cannot_be_listed_is_not_an_empty_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    phases = tmp_path / "phases"
    phases.mkdir()
    (phases / "phase-000001-greet.md").write_text("# Greet\n", encoding="utf-8")
    settings = {
        "repo-root": str(_repo(tmp_path / "root")),
        "commands.git": "git",
        "phases.directory": str(phases),
        "driver.include": ["phase-*.md"],
        "driver.runs": "runs",
    }
    phases.chmod(0)
    try:
        # Exit 1 means an empty queue, so a folder that cannot be read is not 1.
        assert main([], _settings=settings) == 2
    finally:
        phases.chmod(0o700)
    assert str(phases) in capsys.readouterr().err


def _failing_git(folder: Path, argument: str, how: str) -> str:
    """A git that fails, or warns and goes on, for one argument."""
    stub = folder / "git"
    stub.write_text(
        f'#!/bin/sh\ncase " $* " in *" {argument} "*) {how};; esac\nexec git "$@"\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)
    return str(stub)


def _held(repo: Path) -> object:
    return conflicts_left([repo])


@pytest.mark.parametrize(
    "how",
    [
        'echo "fatal: injected" >&2; exit 128',
        'echo "warning: injected" >&2',
    ],
)
@pytest.mark.parametrize(
    ("argument", "read"),
    [
        ("remote", default_remote),
        ("--diff-filter=U", _held),
        ("MERGE_HEAD", _held),
    ],
)
def test_other_reads_stop_on_a_failed_answer(
    repo: Path,
    exec_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    argument: str,
    read: Callable[[Path], object],
    how: str,
) -> None:
    stub = _failing_git(exec_dir, argument, how)
    monkeypatch.setattr(conventions, "_settings", {"commands.git": stub})
    with pytest.raises(ConfigError, match="injected"):
        read(repo)


LINE_ENDING_WARNINGS = [
    "warning: in the working copy of 'a.txt', LF will be replaced by CRLF "
    "the next time Git touches it",
    "warning: in the working copy of 'a.txt', CRLF will be replaced by LF "
    "the next time Git touches it",
]


def _git_exits_zero_with(stderr: str) -> Callable[..., tuple[int, str, str]]:
    """A git stand-in that exits 0 with a whole answer and this stderr."""

    def fake_git(*_args: object, **_kwargs: object) -> tuple[int, str, str]:
        return 0, "a.txt\n", stderr

    return fake_git


@pytest.mark.parametrize("warning", LINE_ENDING_WARNINGS)
def test_a_line_ending_warning_on_a_whole_read_is_not_a_failed_read(
    repo: Path, monkeypatch: pytest.MonkeyPatch, warning: str
) -> None:
    """Git exits 0 with its whole answer and only reports the working copy."""
    monkeypatch.setattr("argus.gitsync.git.git", _git_exits_zero_with(f"{warning}\n"))
    assert git_read(repo, "diff", "--name-only", "--diff-filter=U") == "a.txt\n"


def test_another_warning_beside_a_line_ending_warning_is_still_a_failed_read(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stderr = f"{LINE_ENDING_WARNINGS[0]}\nwarning: injected\n"
    monkeypatch.setattr("argus.gitsync.git.git", _git_exits_zero_with(stderr))
    with pytest.raises(ConfigError, match="injected"):
        git_read(repo, "diff", "--name-only", "--diff-filter=U")
