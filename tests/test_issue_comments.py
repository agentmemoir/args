# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The comment read: one source with the author's kind, two limits, and no guess.

The row shapes are the ones GitHub returns. ``gh issue view --json comments`` names an
app by its bare login and says nothing about its kind; the REST row says both.
"""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from argus import conventions
from argus.issues import claims, comments
from argus.issues.client import IssueClient
from argus.issues.comments import read_comments
from argus.issues.task import render
from argus.issues.transport import IssuesUnavailable
from argus.issues.trust import Trust
from issues_fixture import (
    GROUPS,
    Board,
    argv,
    comment_row,
    fake_gh,
    fixture_update,
    issue,
    settings,
)

NUMBER = 100001
VIEW_ROW = {
    "id": "IC_kwDOexample",
    "author": {"login": "github-actions"},
    "authorAssociation": "NONE",
    "body": "text",
}


@pytest.fixture
def repo(tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[Path]:
    binary = fake_gh(tmp_path, [issue()], add_cleanup=request.addfinalizer)
    previous = conventions.override(settings(tmp_path, binary))
    yield tmp_path
    conventions.configure(previous)


def _render(repo: Path) -> str:
    client = IssueClient()
    row = {**issue(difficulty="difficulty:easy"), **client.view(NUMBER)}
    return render(row, client, Trust(repo, client), GROUPS, "newest")


def _thread(count: int) -> list[list[dict[str, Any]]]:
    rows = [comment_row(n, f"comment {n} text") for n in range(1, count + 1)]
    return [rows[at : at + 100] for at in range(0, count, 100)]


def _pages_read(repo: Path) -> list[int]:
    paths = [call["argv"][-1] for call in argv(repo)]
    return [int(p.rsplit("=", 1)[1]) for p in paths if "/comments?" in p]


@pytest.mark.parametrize("association", ["NONE", "MEMBER", "OWNER"])
@pytest.mark.parametrize("apps", [[], ["app/github-actions"], ["github-actions[bot]"]])
def test_an_app_comment_is_carried_only_for_a_listed_app(
    repo: Path, association: str, apps: list[str]
) -> None:
    row = comment_row(
        7, "FROM-APP", "github-actions[bot]", kind="Bot", association=association
    )
    fixture_update(repo, pages=[[row]])
    conventions.override({"issues.trusted-apps": apps})
    assert ("FROM-APP" in _render(repo)) is bool(apps)


@pytest.mark.parametrize("association", ["NONE", "MEMBER", "OWNER"])
def test_a_row_that_does_not_name_its_kind_of_author_is_not_trusted(
    repo: Path, association: str
) -> None:
    conventions.override(
        {
            "issues.trusted-authors": ["github-actions"],
            "issues.trusted-apps": ["github-actions"],
        }
    )
    row = {**VIEW_ROW, "authorAssociation": association}
    trust = Trust(repo, IssueClient())
    assert not trust.allows(row, comment=True)
    assert not trust.allows(row)


def test_the_issue_view_asks_for_no_comment(repo: Path) -> None:
    IssueClient().view(NUMBER)
    assert "comments" not in argv(repo)[0]["argv"][-1].split(",")


@pytest.mark.parametrize("count", [0, 1, 99, 100, 101, 250, 1000])
def test_a_thread_within_the_limits_is_read_whole(repo: Path, count: int) -> None:
    fixture_update(repo, pages=_thread(count) or [[]])
    read = IssueClient().comments(NUMBER)
    assert [row["id"] for row in read.rows] == list(range(1, count + 1))
    assert read.unread == 0


def test_a_long_thread_gives_its_first_and_newest_pages_and_says_so(
    repo: Path,
) -> None:
    fixture_update(repo, pages=_thread(2050))
    text = _render(repo)
    assert "1100 comments not read" in text
    assert "comment 1 text" in text and "comment 2050 text" in text
    assert _pages_read(repo) == [1, 21, 20, 19, 18, 17, 16, 15, 14, 13]


def test_the_byte_limit_stops_the_read_after_the_newest_page(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(comments, "MAX_BYTES", 10)
    fixture_update(repo, pages=_thread(450))
    read = IssueClient().comments(NUMBER)
    assert _pages_read(repo) == [1, 5]
    assert read.rows[-1]["id"] == 450
    assert read.unread == 300


def test_a_failed_later_page_is_a_failure_and_not_a_short_thread() -> None:
    def call(args: list[str]) -> Any:
        if args[-1].endswith("&page=1"):
            return _thread(100)[0]
        if "/comments?" not in args[-1]:
            return {"comments": 300}
        raise IssuesUnavailable("network", "api")

    with pytest.raises(IssuesUnavailable, match="network"):
        read_comments(call, "repos/example/project/issues/1")


@pytest.mark.parametrize("rows", [101, 199, 200, 201, 300, 419, 598, 1000, 2050])
@pytest.mark.parametrize("off", [-1900, -210, -2, 0, 1, 15, 90, 5000])
def test_the_newest_page_is_read_when_the_count_is_wrong(rows: int, off: int) -> None:
    thread = _thread(rows)

    def call(args: list[str]) -> Any:
        if "/comments?" not in args[-1]:
            return {"comments": max(0, rows + off)}
        number = int(args[-1].rsplit("=", 1)[1])
        return thread[number - 1] if number <= len(thread) else []

    read = read_comments(call, "repos/example/project/issues/1")
    ids = [row["id"] for row in read.rows]
    assert ids[0] == 1 and ids[-1] == rows and ids == sorted(set(ids))
    assert read.unread == rows - len(ids)
    assert len(ids) == rows or len(ids) > 900


def test_an_empty_page_does_not_use_the_byte_limit(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(comments, "MAX_BYTES", 10)
    fixture_update(repo, pages=_thread(300), count=399)
    read = IssueClient().comments(NUMBER)
    assert _pages_read(repo) == [1, 4, 2, 3]
    assert read.rows[-1]["id"] == 300
    assert read.unread == 100


def test_a_page_list_without_an_end_is_a_failure() -> None:
    def call(args: list[str]) -> Any:
        return _thread(100)[0] if "/comments?" in args[-1] else {"comments": 100}

    with pytest.raises(IssuesUnavailable, match="comment pages"):
        read_comments(call, "repos/example/project/issues/1")


def _posted(repo: Path) -> list[str]:
    pages = json.loads((repo / "github.json").read_text())["pages"]
    bodies = [row["body"] for page in pages for row in page]
    return [body for body in bodies if "<!-- argus-issue-report:" in body]


def _post_report(repo: Path, text: str = "The input fix is ready.\n") -> str:
    report = repo / "report.md"
    report.write_bytes(text.encode())
    digest = hashlib.sha256(report.read_bytes()).hexdigest()
    IssueClient().comment(NUMBER, report, report=True, expected_sha256=digest)
    return digest


@pytest.mark.parametrize("count", [0, 300, 1500])
@pytest.mark.parametrize("off", [-2, 0, 90])
def test_a_report_is_posted_once(repo: Path, count: int, off: int) -> None:
    fixture_update(repo, pages=_thread(count) or [[]], count=max(0, count + off))
    _post_report(repo)
    _post_report(repo)
    assert len(_posted(repo)) == 1


def test_a_token_in_a_report_is_replaced_and_the_retry_finds_the_comment(
    repo: Path,
) -> None:
    token = "gh" + "p_" + "A1b2" * 9
    file_digest = _post_report(repo, f"The log shows {token}.\n")
    _post_report(repo, f"The log shows {token}.\n")
    text = "The log shows [redacted].\n"
    digest = hashlib.sha256(text.encode()).hexdigest()
    marker = f"<!-- argus-issue-report:issue={NUMBER}:sha256={digest} -->"
    assert _posted(repo) == [f"{text}\n\n{marker}"]
    assert file_digest != digest


@pytest.mark.parametrize(("count", "size"), [(150, 200), (1101, 20), (260, 65536)])
def test_a_long_thread_does_not_hold_the_queue(
    repo: Path, count: int, size: int
) -> None:
    rows = [comment_row(n, "x" * size) for n in range(1, count + 1)]
    fixture_update(repo, pages=[rows[at : at + 100] for at in range(0, count, 100)])
    report = repo / "report.md"
    report.write_text("done\n", encoding="utf-8")
    receipt = {
        "state_reason": "writeback_pending",
        "validated": True,
        "body_file": "report.md",
        "sha256": hashlib.sha256(report.read_bytes()).hexdigest(),
    }
    board = Board()
    key = f"{NUMBER:06d}"
    board.records[key] = {
        "issue": str(NUMBER),
        "machine_id": "worker-one",
        "status": "claimed",
        "reservation_id": "rsv-fixture",
        "generation": 1,
        "completion_receipt": receipt,
    }
    held = claims.pending_refusal(
        repo, board, IssueClient(), board.records, "worker-one", True
    )
    assert held is None
    assert key not in board.records
    assert len(_posted(repo)) == 1
