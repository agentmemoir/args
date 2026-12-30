# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Only the publishing machine writes to a pull request that waits on review.

The rule ``gitsync/pr_owner.py`` answers for the repair round, its pushes and
``signal-reply``. Each case runs it over the receipts, run files and board
records it sets.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from argus.gitsync import pr_signal_reply
from argus.gitsync.pr_owner import write_refusal
from argus.gitsync.pr_signal_reply import mode_signal_reply
from driver_fence_fixture import PHASE, RecordedBoard, make_repo, record, run_path
from reply_fixture import spy_gh

OWN, OTHER = "server-01", "server-02"
URL = "https://github.com/example-org/example-repo/pull/7"
NOT_PUBLISHER = "another machine published the pull request"
UNREADABLE = "the owner cannot be read: "


def _receipt(
    root: Path, phase: int, machine: str, day: int = 1, **extra: object
) -> None:
    run = run_path(root, phase)
    run.mkdir(parents=True, exist_ok=True)
    data = {
        "reservation": {"machine_id": machine},
        "pull_request": URL,
        "published_at": f"2026-01-{day:02d}T00:00:00.000Z",
        **extra,
    }
    (run / "publication.json").write_text(json.dumps(data))


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = make_repo(tmp_path, monkeypatch)
    monkeypatch.setattr("argus.board.reservations.ReservationStore", RecordedBoard)
    monkeypatch.setattr(RecordedBoard, "records", {})
    return repo


def test_the_publishing_machine_may_write_and_another_may_not(root: Path) -> None:
    _receipt(root, PHASE, OWN)
    assert write_refusal(root, "phase", PHASE) == ""
    assert write_refusal(root, "phase", PHASE, OTHER) == NOT_PUBLISHER


@pytest.mark.parametrize(
    ("fields", "refused"),
    [
        ({"machine_id": OTHER}, True),
        ({"machine_id": OTHER, "status": "completed"}, False),
        ({"machine_id": OWN}, False),
    ],
)
def test_a_live_claim_of_another_machine_refuses(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    fields: dict[str, Any],
    refused: bool,
) -> None:
    _receipt(root, PHASE, OWN)
    monkeypatch.setattr(RecordedBoard, "records", {f"{PHASE:06d}": record(**fields)})
    expected = f"another machine holds a live claim on phase {PHASE}" if refused else ""
    assert write_refusal(root, "phase", PHASE) == expected


@pytest.mark.parametrize("fault", ["no receipt", "not json", "no machine", "no board"])
def test_an_owner_that_cannot_be_read_refuses(
    root: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    _receipt(root, PHASE, OWN)
    receipt = run_path(root, PHASE) / "publication.json"
    if fault == "no receipt":
        receipt.unlink()
    elif fault == "not json":
        receipt.write_text("{")
    elif fault == "no machine":
        receipt.write_text(json.dumps({"pull_request": URL}))
    else:
        monkeypatch.setattr(RecordedBoard, "records", None)
    assert write_refusal(root, "phase", PHASE).startswith(UNREADABLE)


def test_a_group_has_one_publisher_the_latest(root: Path) -> None:
    group = [PHASE, PHASE + 1]
    _receipt(root, PHASE, OWN, day=1, group=group)
    _receipt(root, PHASE + 1, OTHER, day=2, group=group)
    for phase in group:
        assert write_refusal(root, "phase", phase) == NOT_PUBLISHER
        assert write_refusal(root, "phase", phase, OTHER) == ""
    (run_path(root, PHASE + 1) / "publication.json").write_text("{")
    assert write_refusal(root, "phase", PHASE).startswith(UNREADABLE)


def test_issue_work_is_owned_by_the_machine_in_its_run_folder(root: Path) -> None:
    assert write_refusal(root, "issue", 78).startswith(UNREADABLE)
    run = root / "runs" / "issue-000078"
    run.mkdir(parents=True)
    token = {"issue": 78, "machine_id": OWN, "reservation_id": "rsv-1"}
    (run / "reservation.json").write_text(json.dumps({**token, "generation": 1}))
    assert write_refusal(root, "issue", 78) == ""
    assert write_refusal(root, "issue", 78, OTHER) == NOT_PUBLISHER


def test_signal_reply_posts_nothing_on_another_machine(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _receipt(root, PHASE, OTHER)
    posts = spy_gh(monkeypatch)
    out = mode_signal_reply(root, PHASE, 11, reaction="eyes")
    assert (out["state"], out["reasons"]) == ("REFUSED", [NOT_PUBLISHER])
    assert posts == []


def test_signal_reply_goes_on_on_the_publishing_machine(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _receipt(root, PHASE, OWN)
    asked: list[object] = []

    def reply(*args: object, **_options: object) -> dict[str, Any]:
        asked.append(args)
        return {"ok": True}

    def visibility(_root: object) -> None:
        return None

    monkeypatch.setattr(pr_signal_reply, "reply_to_comment", reply)
    monkeypatch.setattr(pr_signal_reply, "build_visibility", visibility)
    assert mode_signal_reply(root, PHASE, 11, reaction="eyes")["ok"]
    assert len(asked) == 1
