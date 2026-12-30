# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A v0.1.0 install and Args never work in one checkout: the lock names."""

from __future__ import annotations

import fcntl
import os
import subprocess
import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pytest

from driver_checkout_support import make_checkout

DRIVER = Path(__file__).resolve().parents[1] / "src/args/driver"
OLD_DRIVER, NEW_DRIVER = "driver.lock", "args-driver.lock"
OLD_CHECKOUT, NEW_CHECKOUT = "argus-driver-checkout.lock", "args-driver-checkout.lock"
PRELUDE = r"""
set -u
source "$1/lib-driver-checkout.sh"
source "$1/lib-driver-drive.sh"
RUN_DIR="$2"; LOCK="$RUN_DIR/args-driver.lock"; PYTHON="$3"; REPO="$4"
ARGS_CONFIG_FILE=new.jsonc
log() { printf '%s\n' "$*"; }
log_print() { printf '%s\n' "$*"; }
notify() { printf 'NOTIFY %s\n' "$*"; }
run_file_write() { local to="$1"; shift; "$@" >"$to"; }
"""


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    run_dir = tmp_path / "state"
    run_dir.mkdir()
    return run_dir, make_checkout(tmp_path / "repo")


def shell(dirs: tuple[Path, Path], body: str) -> str:
    done = subprocess.run(
        ["bash", "-c", PRELUDE + body, "bash", str(DRIVER), str(dirs[0])]
        + [sys.executable, str(dirs[1])],
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    return done.stdout + done.stderr + f"rc={done.returncode}\n"


def names(dirs: tuple[Path, Path]) -> tuple[Path, Path]:
    return dirs[0] / OLD_DRIVER, dirs[1] / ".git" / OLD_CHECKOUT


@contextmanager
def v010_holds(path: Path, text: str = "") -> Generator[None]:
    """A v0.1.0 process that holds its lock."""
    with path.open("w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def v010_take(path: Path) -> bool:
    """The v0.1.0 take: never a link, and the name still holds the locked file."""
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return os.fstat(fd).st_ino == path.lstat().st_ino
    except OSError:
        return False
    finally:
        os.close(fd)


def test_a_held_old_driver_lock_refuses_and_stays(dirs: tuple[Path, Path]) -> None:
    old, _checkout = names(dirs)
    with v010_holds(old):
        out = shell(dirs, "driver_lock_take && echo TOOK || echo REFUSED")
    assert "REFUSED" in out and "another driver instance holds the lock" in out, out
    assert old.is_file() and not old.is_symlink()
    assert not (dirs[0] / NEW_DRIVER).exists()


def test_a_held_old_checkout_lock_refuses_and_names_the_holder(
    dirs: tuple[Path, Path],
) -> None:
    _driver, old = names(dirs)
    with v010_holds(old, "old.jsonc\n"):
        out = shell(
            dirs,
            "driver_checkout_held && echo HELD\n"
            "driver_checkout_take && echo TOOK || driver_checkout_refusal",
        )
    assert "HELD" in out and "TOOK" not in out, out
    assert "in use by driver config old.jsonc" in out, out
    assert old.is_file() and not old.is_symlink()
    assert old.read_text(encoding="utf-8") == "old.jsonc\n"


def test_after_a_tick_and_a_run_both_old_names_are_links_a_v010_take_refuses(
    dirs: tuple[Path, Path],
) -> None:
    old_driver, old_checkout = names(dirs)
    assert v010_take(old_driver) and v010_take(old_checkout)
    for _again in range(2):
        out = shell(dirs, "driver_lock_take && driver_checkout_take && echo TOOK")
        assert "TOOK" in out, out
    assert old_driver.readlink() == Path(NEW_DRIVER)
    assert old_checkout.readlink() == Path(NEW_CHECKOUT)
    assert not v010_take(old_driver)
    assert not v010_take(old_checkout)


def test_the_wait_of_stop_and_release_retires_the_old_driver_lock(
    dirs: tuple[Path, Path],
) -> None:
    old, _checkout = names(dirs)
    assert "TOOK" in shell(dirs, "driver_lock_wait && echo TOOK")
    assert old.readlink() == Path(NEW_DRIVER)
    old.unlink()
    with v010_holds(old):
        assert "TOOK" not in shell(dirs, "driver_lock_wait 2 && echo TOOK")
    assert not old.is_symlink()


def test_a_probe_and_the_check_report_change_no_old_lock(
    dirs: tuple[Path, Path],
) -> None:
    _driver, old = names(dirs)
    old.write_text("old.jsonc\n", encoding="utf-8")
    out = shell(dirs, "driver_checkout_report")
    assert "checkout lock: free" in out, out
    assert not old.is_symlink()
    assert old.read_text(encoding="utf-8") == "old.jsonc\n"


def _wrong(path: Path, kind: str) -> None:
    if kind == "link":
        path.symlink_to(path.parent / "outside")
    elif kind == "pipe":
        os.mkfifo(path)
    else:
        path.mkdir()


@pytest.mark.parametrize("kind", ["link", "pipe", "folder"])
def test_another_entry_at_the_old_driver_name_is_refused(
    dirs: tuple[Path, Path], kind: str
) -> None:
    old, _checkout = names(dirs)
    _wrong(old, kind)
    out = shell(dirs, "driver_lock_take && echo TOOK")
    said = "is a symbolic link" if kind == "link" else "is not a regular file"
    assert f"{OLD_DRIVER} in the run-state folder {said}" in out, out
    assert "NOTIFY Needs You" in out and "TOOK" not in out, out
    assert not (dirs[0] / "outside").exists()
    assert not (dirs[0] / NEW_DRIVER).exists()


@pytest.mark.parametrize("kind", ["link", "pipe", "folder"])
def test_another_entry_at_the_old_checkout_name_is_refused(
    dirs: tuple[Path, Path], kind: str
) -> None:
    _driver, old = names(dirs)
    _wrong(old, kind)
    out = shell(
        dirs,
        "driver_legacy_checkout_bad && echo BAD\n"
        "driver_checkout_take && echo TOOK || driver_checkout_refusal",
    )
    said = "is a symbolic link" if kind == "link" else "is not a regular file"
    assert f"{OLD_CHECKOUT} in the git directory {said}" in out, out
    assert "BAD" in out and "TOOK" not in out, out
    assert not (dirs[1] / ".git/outside").exists()


def test_the_link_to_the_new_checkout_lock_is_not_bad(dirs: tuple[Path, Path]) -> None:
    _driver, old = names(dirs)
    old.symlink_to(NEW_CHECKOUT)
    assert "BAD" not in shell(dirs, "driver_legacy_checkout_bad && echo BAD")
