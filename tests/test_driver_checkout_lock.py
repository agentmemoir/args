# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A second driver config is refused while the first config's phase holds the checkout.

The lock is on the checkout's git common directory, so two configs that name one
repository root share it. The holder stands in for a phase process. The refusal
names the holder's config basename and no host path.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from driver_checkout_support import make_checkout, run_as, start_holder, stop_holder

REFUSAL = (
    "argus: checkout is in use by driver config config-a.jsonc; "
    "give each driver its own checkout"
)
LINKED = (
    "argus: lock file argus-driver-checkout.lock in the git directory is a symbolic "
    "link; remove it and run again"
)


def test_a_second_config_is_refused_and_named_by_basename(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path / "repo")
    holder = start_holder(repo, tmp_path / "a" / "config-a.jsonc")
    try:
        run = run_as(
            repo, tmp_path / "b" / "config-b.jsonc", "driver_checkout_report\n"
        )
    finally:
        stop_holder(holder)
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == REFUSAL, run.stdout
    assert str(tmp_path) not in run.stdout


def test_take_is_refused_while_another_config_holds_the_lock(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path / "repo")
    holder = start_holder(repo, tmp_path / "a" / "config-a.jsonc")
    try:
        run = run_as(
            repo,
            tmp_path / "b" / "config-b.jsonc",
            "driver_checkout_take && echo TOOK || echo REFUSED\n",
        )
    finally:
        stop_holder(holder)
    assert run.stdout.strip() == "REFUSED", run.stdout


def test_the_lock_is_free_once_the_holder_exits(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path / "repo")
    holder = start_holder(repo, tmp_path / "a" / "config-a.jsonc")
    stop_holder(holder)
    run = run_as(
        repo,
        tmp_path / "b" / "config-b.jsonc",
        "driver_checkout_held && echo HELD || echo FREE\n",
    )
    assert run.stdout.strip() == "FREE", run.stdout


def test_the_tick_probe_keeps_nothing(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path / "repo")
    probe = run_as(repo, tmp_path / "a" / "config-a.jsonc", "driver_checkout_held\n")
    assert probe.returncode == 1, probe.stderr
    take = run_as(
        repo,
        tmp_path / "b" / "config-b.jsonc",
        "driver_checkout_take && echo TOOK || echo REFUSED\n",
    )
    assert take.stdout.strip() == "TOOK", take.stdout


def test_the_lock_file_names_the_holder_config_basename(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path / "repo")
    holder = start_holder(repo, tmp_path / "a" / "config-a.jsonc")
    try:
        lock = repo / ".git" / "argus-driver-checkout.lock"
        assert lock.read_text() == "config-a.jsonc\n"
    finally:
        stop_holder(holder)


def test_a_root_that_is_not_a_checkout_has_no_lock(tmp_path: Path) -> None:
    root = tmp_path / "plain"
    root.mkdir()
    run = run_as(
        root,
        tmp_path / "a" / "config-a.jsonc",
        "driver_checkout_held && echo HELD || echo FREE\n"
        "driver_checkout_take && echo TOOK || echo REFUSED\n",
    )
    assert run.stdout.split() == ["FREE", "TOOK"], run.stdout


@pytest.mark.parametrize("dangling", [False, True])
def test_a_link_at_the_lock_name_is_refused_and_nothing_is_made_at_its_target(
    tmp_path: Path, dangling: bool
) -> None:
    repo = make_checkout(tmp_path / "repo")
    outside = tmp_path / "outside.txt"
    if not dangling:
        outside.write_text("token-abc123\n")
    lock = repo / ".git" / "argus-driver-checkout.lock"
    lock.symlink_to(outside)
    run = run_as(
        repo,
        tmp_path / "a" / "config-a.jsonc",
        "driver_checkout_held && echo HELD || echo FREE\n"
        "driver_checkout_take && echo TOOK || echo REFUSED\n"
        "driver_checkout_refusal\n",
    )
    assert run.stdout.splitlines() == ["HELD", "REFUSED", LINKED], run.stderr
    assert lock.is_symlink()
    if dangling:
        assert not outside.exists()
    else:
        assert outside.read_text() == "token-abc123\n"


def test_a_live_lock_is_not_replaced_when_its_name_becomes_a_link(
    tmp_path: Path,
) -> None:
    repo = make_checkout(tmp_path / "repo")
    lock = repo / ".git" / "argus-driver-checkout.lock"
    holder = start_holder(repo, tmp_path / "a" / "config-a.jsonc")
    try:
        lock.replace(tmp_path / "moved.lock")
        lock.symlink_to(tmp_path / "outside.txt")
        run = run_as(
            repo,
            tmp_path / "b" / "config-b.jsonc",
            "driver_checkout_take && echo TOOK || echo REFUSED\n",
        )
    finally:
        stop_holder(holder)
    assert run.stdout.strip() == "REFUSED", run.stderr
    assert lock.is_symlink()
    assert not (tmp_path / "outside.txt").exists()


def test_the_holder_name_replaces_an_older_longer_one(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path / "repo")
    lock = repo / ".git" / "argus-driver-checkout.lock"
    lock.write_text("a-much-longer-earlier-name.jsonc\n")
    run = run_as(repo, tmp_path / "b" / "b.jsonc", "driver_checkout_take\n")
    assert run.returncode == 0, run.stderr
    assert lock.read_text() == "b.jsonc\n"


def test_a_link_put_at_the_read_is_never_read_through(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path / "repo")
    run = run_as(
        repo,
        tmp_path / "a" / "config-a.jsonc",
        """
lock="$(driver_checkout_lock)" || exit 9
printf 'config-a.jsonc\\n' >"$lock"
outside="$REPO/../outside.txt"
printf 'token-outside\\n' >"$outside"
real="$PYTHON"
# The link lands after the lock's path is known and right before it is read.
swap_then_python() {
  mv "$lock" "$lock.moved"
  ln -s "$outside" "$lock"
  "$real" "$@"
}
PYTHON=swap_then_python
driver_checkout_refusal
cat "$outside"
""",
    )
    assert run.stdout.splitlines() == [LINKED, "token-outside"], run.stderr


def test_a_failed_holder_read_does_not_call_the_lock_a_link(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path / "repo")
    run = run_as(
        repo,
        tmp_path / "a" / "config-a.jsonc",
        "PYTHON=false\ndriver_checkout_refusal\n",
    )
    assert run.stdout.strip() == (
        "argus: checkout is in use by driver config another config; "
        "give each driver its own checkout"
    ), run.stderr
