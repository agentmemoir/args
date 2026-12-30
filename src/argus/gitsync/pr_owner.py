# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Whether this machine may write to a pull request that waits on review.

The CI repair round, its pushes and ``signal-reply`` run after the phase claim
completed, so no live claim names the owner. The owner is the machine that
published the pull request: the publication receipt for a phase, the run
folder's ``reservation.json`` for issue work. A live claim of another machine
on the item refuses too, and so does anything that cannot be read.

The driver runs this file: a refusal prints its reason and exits 1.
"""

import argparse
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from argus import (
        _bootstrap as _bootstrap,  # noqa: F401 - register the source package
    )
from argus import conventions
from argus.board.core import _issue_key, _phase_key
from argus.board.files import load_reservation_file, publication_file, reservation_file
from argus.gitsync.fence import (
    _live_claim_elsewhere,  # pyright: ignore[reportPrivateUsage]
)
from argus.gitsync.receipts import phase_receipt


def _issue_owner(root: Path, number: int) -> str:
    record = load_reservation_file(reservation_file(root, number, kind="issue"))
    if record is None:
        raise ValueError(f"issue {number} has no reservation file")
    return str(record["machine_id"])


def _phase_owner(root: Path, number: int) -> tuple[str, list[int]]:
    """The publisher of the phase's pull request, and every phase it covers.

    A group shares one pull request and each member keeps its own receipt, so
    after a takeover the receipts can name two machines. The latest publication
    of that pull request names the publisher.
    """
    receipt = phase_receipt(root, number)
    if receipt is None:
        raise ValueError(f"phase {number} has no readable publication receipt")
    members = sorted({number, *map(int, receipt.get("group") or [])})
    latest = receipt
    for member in members:
        other = phase_receipt(root, member)
        if other is None:
            if publication_file(root, member).exists():
                raise ValueError(f"the receipt of phase {member} cannot be read")
        elif other.get("pull_request") == receipt.get("pull_request") and str(
            other.get("published_at")
        ) > str(latest.get("published_at")):
            latest = other
    return str(latest["reservation"]["machine_id"]), members


def write_refusal(
    root: str | Path, kind: str, number: int, machine: str | None = None
) -> str:
    """Why this machine may not write to the item's pull request, or ""."""
    from argus.board.reservations import ReservationStore

    root = Path(root).resolve()
    try:
        machine = machine or str(conventions.setting("machine.id"))
        if kind == "issue":
            owner, keys = _issue_owner(root, number), [_issue_key(number)[0]]
        else:
            owner, members = _phase_owner(root, number)
            keys = [_phase_key(member)[0] for member in members]
        if owner != machine:
            return "another machine published the pull request"
        store = ReservationStore(root, issues=kind == "issue")
        for key in keys:
            if _live_claim_elsewhere(store, {"phase": key, "machine_id": machine}):
                return f"another machine holds a live claim on {kind} {key}"
    except Exception as exc:  # noqa: BLE001 - fail closed, never write
        return f"the owner cannot be read: {exc}"
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="May this machine write?")
    parser.add_argument("--root", required=True)
    parser.add_argument("--machine-id", required=True)
    item = parser.add_mutually_exclusive_group(required=True)
    item.add_argument("--phase", type=int)
    item.add_argument("--issue", type=int)
    # The driver also passes its configuration flags; parse_known_args skips them.
    args, _unknown = parser.parse_known_args(argv)
    kind, number = (
        ("phase", args.phase) if args.issue is None else ("issue", args.issue)
    )
    reason = write_refusal(args.root, kind, number, args.machine_id)
    if reason:
        print(reason)
    return 1 if reason else 0


if __name__ == "__main__":
    conventions.configure_from_cli(sys.argv[1:])
    sys.exit(main())
