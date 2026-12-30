# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A claim with an old pending report ages out and fences its owner like any other."""

import datetime as dt

import pytest

from argus.board.core import (
    GROUP_START_WINDOW_S,
    ReservationConflict,
    ReservationCooldown,
    ReservationFenced,
)
from test_issue_closed_completed import DONE, Tick, leave_an_old_pending_report
from test_issue_closed_completed import tick as tick  # noqa: F401


def test_an_old_pending_report_expires_and_fences_its_owner_for_another_machine(
    tick: Tick,  # noqa: F811
) -> None:
    store = tick.store
    leave_an_old_pending_report(store)
    with pytest.raises(ReservationConflict):
        store.reserve(DONE, "worker-two")
    stale = dt.datetime.now(dt.UTC) + dt.timedelta(seconds=GROUP_START_WINDOW_S + 1)

    store.expire_stale(now=stale)

    with pytest.raises(ReservationCooldown):
        store.reserve(DONE, "worker-two")
    with pytest.raises(ReservationFenced):
        store.release_group(tick.token)
