# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Pull request signals: the snapshot read, the diff, and the watch that records changes."""

import fcntl
import json
import subprocess
from pathlib import Path
from typing import Any, TextIO

import pytest

from argus.atomic_file import LockRefused
from argus.gitsync import pr_signal_fetch
from argus.gitsync.pr_signal_diff import diff_snapshots
from argus.gitsync.pr_signal_store import (
    EVENTS_FILE,
    LOCK_FILE,
    SNAPSHOT_FILE,
    read_snapshot,
    snapshot_lock,
)
from argus.gitsync.pr_signal_trust import Visibility
from argus.gitsync.pr_signals import watch_pull_request

REF = {"host": None, "owner": "example-org", "repo": "example-repo", "number": 7}


def _alert(number: int, state: str = "open") -> dict[str, Any]:
    return {
        "number": number,
        "state": state,
        "rule": {"id": "rust/hard-coded-cryptographic-value", "severity": "critical"},
        "most_recent_instance": {"location": {"path": "src/a.rs", "start_line": 9}},
        "html_url": f"https://example.invalid/alerts/{number}",
    }


def _comment(cid: int, **overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": cid,
        "user": {"login": "reviewer"},
        "path": "src/a.rs",
        "line": 9,
        "in_reply_to_id": None,
        "updated_at": "2026-10-13T12:00:00Z",
        "reactions": {"total_count": 0},
        "body": "Hard-coded salt.",
    }
    row.update(overrides)
    return row


def _snapshot(alerts: list[dict[str, Any]], comments: list[dict[str, Any]]) -> Any:
    """The normalized shape ``fetch_snapshot`` returns, built from raw rows."""
    return {
        "alerts": {
            str(a["number"]): pr_signal_fetch.normalize_alert(a) for a in alerts
        },
        "comments": {
            str(c["id"]): pr_signal_fetch.normalize_comment(c, True, False)
            for c in comments
        },
    }


def test_diff_is_empty_when_nothing_changed() -> None:
    snap = _snapshot([_alert(1)], [_comment(10)])
    assert diff_snapshots(snap, snap) == []


def test_diff_reports_every_item_when_there_is_no_previous_snapshot() -> None:
    snap = _snapshot([_alert(1)], [_comment(10)])
    kinds = [event["kind"] for event in diff_snapshots(None, snap)]
    assert kinds == ["alert_opened", "comment_added"]


def test_diff_reports_a_new_alert_and_a_state_change() -> None:
    before = _snapshot([_alert(1)], [])
    after = _snapshot([_alert(1, state="fixed"), _alert(2)], [])
    events = diff_snapshots(before, after)
    assert events[0] == {
        "kind": "alert_state",
        "number": "1",
        "from": "open",
        "to": "fixed",
    }
    assert events[1]["kind"] == "alert_opened"
    assert events[1]["number"] == "2"


def test_diff_reports_edits_reactions_and_removals_of_comments() -> None:
    before = _snapshot([], [_comment(10), _comment(11)])
    edited = _comment(
        10, updated_at="2026-10-13T13:00:00Z", reactions={"total_count": 2}
    )
    after = _snapshot([], [edited])
    events = diff_snapshots(before, after)
    assert [event["kind"] for event in events] == [
        "comment_edited",
        "comment_reactions",
        "comment_removed",
    ]
    assert events[1]["from"] == 0 and events[1]["to"] == 2


def test_fetch_snapshot_normalizes_alerts_and_comments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_gh(argv: list[str], *_args: object) -> Any:
        calls.append(argv)
        rows = [_alert(1)] if "code-scanning/alerts" in argv[-1] else [_comment(10)]
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(rows)), ""

    monkeypatch.setattr(pr_signal_fetch, "_gh", fake_gh)
    snap, why = pr_signal_fetch.fetch_snapshot("example-org", "example-repo", 7)
    assert why == ""
    assert snap is not None
    assert snap["alerts"]["1"]["severity"] == "critical"
    assert snap["alerts"]["1"]["line"] == 9
    assert snap["comments"]["10"]["author"] == "reviewer"
    assert "state=all&ref=refs/pull/7/head" in calls[0][-1]


def test_fetch_snapshot_returns_no_snapshot_when_gh_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_gh(argv: list[str], *_args: object) -> Any:
        return subprocess.CompletedProcess(argv, 1, stdout=""), ""

    monkeypatch.setattr(pr_signal_fetch, "_gh", failing_gh)
    snap, why = pr_signal_fetch.fetch_snapshot("example-org", "example-repo", 7)
    assert snap is None
    assert "exited 1" in why


def _paged(monkeypatch: pytest.MonkeyPatch, comments: int) -> list[str]:
    """Answer the alert read with no row, and the comment read page by page."""
    rows = [_comment(cid) for cid in range(1, comments + 1)]
    read: list[str] = []

    def fake_gh(argv: list[str], *_args: object) -> Any:
        path, page = argv[-1].rsplit("&page=", 1)
        start = (int(page) - 1) * 100
        found = [] if "code-scanning/alerts" in path else rows[start : start + 100]
        read.append(argv[-1])
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(found)), ""

    monkeypatch.setattr(pr_signal_fetch, "_gh", fake_gh)
    return read


def test_fetch_snapshot_reads_every_page(monkeypatch: pytest.MonkeyPatch) -> None:
    read = _paged(monkeypatch, 200)
    snap, why = pr_signal_fetch.fetch_snapshot("example-org", "example-repo", 7)
    assert snap is not None and why == ""
    assert len(snap["comments"]) == 200
    assert [path[-7:] for path in read] == ["&page=1", "&page=1", "&page=2", "&page=3"]


@pytest.mark.parametrize("limit", [{"MAX_PAGES": 2}, {"MAX_BYTES": 1000}])
def test_a_list_past_a_limit_gives_no_snapshot(
    monkeypatch: pytest.MonkeyPatch, limit: dict[str, int]
) -> None:
    read = _paged(monkeypatch, 1000)
    for name, value in limit.items():
        monkeypatch.setattr(pr_signal_fetch, name, value)
    snap, why = pr_signal_fetch.fetch_snapshot("example-org", "example-repo", 7)
    assert snap is None
    assert "more rows than this read allows" in why
    assert len(read) <= 3


def test_watch_keeps_the_last_snapshot_when_the_read_fails(tmp_path: Path) -> None:
    previous = _snapshot([_alert(1)], [])
    (tmp_path / SNAPSHOT_FILE).write_text(json.dumps(previous))

    def unavailable(*_args: object) -> Any:
        return None, "gh did not answer within 60s"

    out = watch_pull_request(tmp_path, REF, fetch=unavailable)
    assert out["state"] == "UNAVAILABLE"
    assert read_snapshot(tmp_path) == previous
    assert not (tmp_path / EVENTS_FILE).exists()


@pytest.mark.parametrize("dangling", [False, True])
def test_watch_refuses_a_linked_lock_name_and_makes_nothing_at_its_target(
    tmp_path: Path, dangling: bool
) -> None:
    run, outside = tmp_path / "phase-000007", tmp_path / "outside.txt"
    run.mkdir()
    if not dangling:
        outside.write_text("ORIGINAL\n")
    (run / LOCK_FILE).symlink_to(outside)

    def reading(*_args: object) -> Any:
        return _snapshot([_alert(1)], []), ""

    out = watch_pull_request(run, REF, fetch=reading)
    assert out["state"] == "UNAVAILABLE"
    assert out["reasons"] == [
        "lock file phase-000007/pr-signals.lock is a symbolic link; "
        "remove it and run again"
    ]
    assert (run / LOCK_FILE).is_symlink()
    assert read_snapshot(run) is None and not (run / EVENTS_FILE).exists()
    if dangling:
        assert not outside.exists()
    else:
        assert outside.read_text() == "ORIGINAL\n"


def test_a_live_signal_lock_is_not_replaced_when_its_name_becomes_a_link(
    tmp_path: Path,
) -> None:
    lock = tmp_path / LOCK_FILE
    with snapshot_lock(tmp_path):
        lock.replace(tmp_path / "moved.lock")
        lock.symlink_to(tmp_path / "outside.txt")
        with pytest.raises(LockRefused), snapshot_lock(tmp_path):
            pass
    assert lock.is_symlink()
    assert not (tmp_path / "outside.txt").exists()


def test_a_signal_lock_won_on_a_file_the_name_has_left_records_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_flock = fcntl.flock

    def lock_and_lose_the_name(handle: TextIO, operation: int) -> None:
        real_flock(handle, operation)
        if operation == fcntl.LOCK_EX:
            (tmp_path / LOCK_FILE).unlink()

    def reading(*_args: object) -> Any:
        return _snapshot([_alert(1)], []), ""

    monkeypatch.setattr(fcntl, "flock", lock_and_lose_the_name)
    out = watch_pull_request(tmp_path, REF, fetch=reading)
    assert out["state"] == "UNAVAILABLE"
    assert read_snapshot(tmp_path) is None


def test_watch_records_each_change_once(tmp_path: Path) -> None:
    alerts, comments = [_alert(1)], [_comment(10)]

    def reading(*_args: object) -> Any:
        return _snapshot(alerts, comments), ""

    first = watch_pull_request(tmp_path, REF, fetch=reading)
    second = watch_pull_request(tmp_path, REF, fetch=reading)
    assert [e["kind"] for e in first["events"]] == ["alert_opened", "comment_added"]
    assert second["events"] == []
    lines = (tmp_path / EVENTS_FILE).read_text().splitlines()
    assert len(lines) == 2
    assert all("at" in json.loads(line) for line in lines)


def test_watch_binds_the_snapshot_to_the_pull_request(tmp_path: Path) -> None:
    def reading(*_args: object) -> Any:
        return _snapshot([], [_comment(10)]), ""

    watch_pull_request(tmp_path, REF, fetch=reading)
    recorded = read_snapshot(tmp_path)
    assert recorded is not None
    assert recorded["pull_request"] == {
        "host": None,
        "owner": "example-org",
        "repo": "example-repo",
        "number": 7,
    }


def test_untrusted_comment_text_is_not_kept_by_default() -> None:
    record = pr_signal_fetch.normalize_comment(_comment(10), False, False)
    assert record["allowed"] is False
    assert record["body"] is None


def test_untrusted_text_is_kept_as_data_only_when_configured() -> None:
    record = pr_signal_fetch.normalize_comment(_comment(10), False, True)
    assert record["allowed"] is False
    assert record["body"] == "Hard-coded salt."


def test_watch_marks_untrusted_text_as_data_wherever_it_keeps_it(
    tmp_path: Path,
) -> None:
    rows = {
        "10": pr_signal_fetch.normalize_comment(_comment(10), False, True),
        "11": pr_signal_fetch.normalize_comment(_comment(11), True, True),
    }

    def fetch(*_args: object) -> Any:
        return {"alerts": {}, "comments": rows}, ""

    out = watch_pull_request(tmp_path, REF, fetch=fetch)
    kept = read_snapshot(tmp_path)
    assert kept is not None
    untrusted = kept["comments"]["10"]["body"]
    assert untrusted.startswith("<<<UNTRUSTED-DATA-BEGIN id=review-comment-10 ")
    assert (
        "Hard-coded salt.\n<<<UNTRUSTED-DATA-END id=review-comment-10>>>" in untrusted
    )
    assert out["events"][0]["body"] == untrusted
    assert kept["comments"]["11"]["body"] == "Hard-coded salt."


def test_fetch_keeps_comment_text_only_for_trusted_authors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [
        _comment(10, user={"login": "reviewer"}),
        _comment(11, user={"login": "outsider"}),
    ]

    def fake_gh(argv: list[str], *_args: object) -> Any:
        if "code-scanning/alerts" in argv[-1]:
            return subprocess.CompletedProcess(argv, 0, stdout="[]"), ""
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(rows)), ""

    monkeypatch.setattr(pr_signal_fetch, "_gh", fake_gh)
    visibility = Visibility(
        allowed=lambda row: row["user"]["login"] == "reviewer", show_untrusted=False
    )
    snap, why = pr_signal_fetch.fetch_snapshot(
        "example-org", "example-repo", 7, None, visibility
    )
    assert why == ""
    assert snap is not None
    assert snap["comments"]["10"]["body"] == "Hard-coded salt."
    assert snap["comments"]["11"]["body"] is None
    assert snap["comments"]["11"]["allowed"] is False
