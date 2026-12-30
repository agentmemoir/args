# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A read of the remote URLs gives every URL git uses, or it refuses."""

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from argus import conventions
from argus.board.core import CoordinationUnavailable
from argus.board.git import _url_sets  # pyright: ignore[reportPrivateUsage]
from argus.gitsync.git import ConfigError, configured_remote_urls, remote_urls

GLOBAL_CONFIG = """
[remote "shared"]
\turl = work:team/fetch
\tpromisor = true
\tpartialclonefilter = blob:none
[remote "split"]
\turl = https://host.example/team/split-fetch
\tpushurl = https://host.example/team/split-one
\tpushurl = https://host.example/team/split-two
[remote "no-url"]
\tprune = true
[url "https://host.example/"]
\tinsteadOf = work:
[url "https://push.example/"]
\tpushInsteadOf = work:team/fetch
"""
FETCH = {"host.example/team/fetch", "host.example/team/split-fetch"}
PUSH = {
    "push.example/",
    "host.example/team/split-one",
    "host.example/team/split-two",
}


def _sync_sets(repo: Path) -> tuple[set[str], set[str]]:
    return configured_remote_urls(repo), configured_remote_urls(repo, push=True)


Reader = Callable[[Path], tuple[set[str], set[str]]]
READERS = [
    pytest.param(_sync_sets, ConfigError, id="sync"),
    pytest.param(_url_sets, CoordinationUnavailable, id="board"),
]


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout whose remotes only the global config defines."""
    config = tmp_path / "gitconfig"
    config.write_text(GLOBAL_CONFIG, encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setattr(conventions, "_settings", {"commands.git": "git"})
    path = tmp_path / "work"
    subprocess.run(["git", "init", "-q", str(path)], check=True, timeout=30)
    return path


@pytest.mark.parametrize("read", [_sync_sets, _url_sets], ids=["sync", "board"])
def test_a_remote_from_the_global_config_is_counted(repo: Path, read: Reader) -> None:
    assert read(repo) == (FETCH, PUSH)


@pytest.mark.parametrize("read", [_sync_sets, _url_sets], ids=["sync", "board"])
def test_a_relative_url_is_read_from_its_checkout(repo: Path, read: Reader) -> None:
    nested = repo / "private"
    subprocess.run(["git", "init", "-q", str(nested)], check=True, timeout=30)
    for checkout, url in ((repo, "../shared.git"), (nested, "../../shared.git")):
        subprocess.run(
            ["git", "-C", str(checkout), "remote", "add", "origin", url],
            check=True,
            timeout=30,
        )
    assert read(repo) == read(nested)
    assert str(repo.parent.resolve() / "shared.git") in read(repo)[0]


def test_one_remote_from_the_global_config_has_its_url(repo: Path) -> None:
    assert remote_urls(repo, "shared") == ["https://host.example/team/fetch"]
    assert remote_urls(repo, "shared", push=True) == ["https://push.example/"]
    assert remote_urls(repo, "no-url") == []


@pytest.mark.parametrize(("read", "refusal"), READERS)
@pytest.mark.parametrize(
    "fault",
    ["echo 'fatal: cannot read' >&2; exit 128", "echo 'warning: left out' >&2"],
    ids=["failure", "warning"],
)
def test_a_url_read_that_fails_or_warns_refuses(
    repo: Path,
    exec_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    read: Reader,
    refusal: type[Exception],
) -> None:
    stub = exec_dir / "git"
    stub.write_text(
        '#!/bin/sh\ncase " $* " in\n'
        f'*" remote -v "*|*" remote get-url "*) {fault} ;;\n'
        'esac\nexec git "$@"\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)
    monkeypatch.setattr(conventions, "_settings", {"commands.git": str(stub)})
    with pytest.raises(refusal):
        read(repo)


@pytest.mark.parametrize(("read", "refusal"), READERS)
def test_a_url_with_a_line_break_refuses(
    repo: Path, read: Reader, refusal: type[Exception]
) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "config", "remote.broken.url", "https://a/b\nc"],
        check=True,
        timeout=30,
    )
    with pytest.raises(refusal):
        read(repo)
