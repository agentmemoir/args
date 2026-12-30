# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A link at a lock name raises one Needs You notice, not one per tick."""

import os
from pathlib import Path

import pytest

from driver_maintenance_support import git, shell

SETUP = """
log_print() { log "$*"; }
notify() { log "NOTIFY $*"; }
LOCK="$RUN_DIR/args-driver.lock"; LOG="$RUN_DIR/driver.log"
"""


def _events(tmp_path: Path) -> list[str]:
    return (tmp_path / "events").read_text(encoding="utf-8").splitlines()


def _notices(tmp_path: Path) -> list[str]:
    return [line for line in _events(tmp_path) if line.startswith("NOTIFY")]


def _notice(shown: str) -> str:
    return (
        f"NOTIFY Needs You. Lock file {shown} is a symbolic link, "
        "so Args starts no work. Action: remove the link."
    )


def test_a_linked_driver_lock_raises_one_notice_until_it_returns(
    tmp_path: Path,
) -> None:
    lock = tmp_path / "args-driver.lock"
    lock.symlink_to(tmp_path / "outside.txt")
    take = "( driver_lock_take ) || :\n"

    shell(tmp_path, SETUP + take + take)
    notice = _notice("args-driver.lock in the run-state folder")
    assert _notices(tmp_path) == [notice]

    lock.unlink()
    shell(tmp_path, SETUP + take)
    lock.unlink()
    lock.symlink_to(tmp_path / "outside.txt")
    shell(tmp_path, SETUP + take)
    assert _notices(tmp_path) == [notice, notice]


def test_a_notice_that_could_not_be_sent_is_tried_again(tmp_path: Path) -> None:
    (tmp_path / "args-driver.lock").symlink_to(tmp_path / "outside.txt")
    failed = 'notify() { log "NOTIFY $*"; NOTIFY_DEAD=1; }\n'
    take = "( driver_lock_take ) || :\n"

    shell(tmp_path, SETUP + failed + take)
    shell(tmp_path, SETUP + take + take)

    assert len(_notices(tmp_path)) == 2


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        ("cron.lock", "cron.lock in the run-state folder"),
        (
            ".git/args-driver-checkout.lock",
            "args-driver-checkout.lock in the git directory",
        ),
    ],
)
def test_a_tick_with_a_linked_lock_claims_nothing_and_raises_the_notice(
    tmp_path: Path, name: str, shown: str
) -> None:
    git("init", "-q", str(tmp_path))
    (tmp_path / name).symlink_to(tmp_path / "outside.txt")

    shell(tmp_path, SETUP + "_drive && log TICKED || log REFUSED\n")

    events = _events(tmp_path)
    assert "REFUSED" in events, events
    assert "SELECT" not in events, events
    assert _notices(tmp_path) == [_notice(shown)]
    assert not (tmp_path / "outside.txt").exists()


@pytest.mark.parametrize("kind", ["fifo", "folder"])
def test_a_tick_with_a_non_regular_cron_lock_claims_nothing_and_raises_the_notice(
    tmp_path: Path, kind: str
) -> None:
    git("init", "-q", str(tmp_path))
    if kind == "fifo":
        os.mkfifo(tmp_path / "cron.lock")
    else:
        (tmp_path / "cron.lock").mkdir()

    shell(tmp_path, SETUP + "_drive && log TICKED || log REFUSED\n")

    events = _events(tmp_path)
    assert "REFUSED" in events, events
    assert "SELECT" not in events, events
    assert _notices(tmp_path) == [
        "NOTIFY Needs You. Lock file cron.lock in the run-state folder is not a "
        "regular file, so Args starts no work. Action: remove it."
    ]
