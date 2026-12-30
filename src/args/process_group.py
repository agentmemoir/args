# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Run a command in a process group of its own that stops with this process.

Run as a script, ``<seconds> <command>...``, it also bounds the command's time.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
from collections.abc import Generator
from typing import Any


@contextlib.contextmanager
def process_group(
    argv: list[str], **options: Any
) -> Generator[subprocess.Popen[Any], None, None]:
    """Yield the command; kill its whole group when this process gives up on it.

    That is when the block raises, such as at a time limit, and when SIGHUP, SIGINT
    or SIGTERM arrives, also while the command starts. The signal then acts as it
    would have: Ctrl-C raises KeyboardInterrupt, the others end this process. A
    signal that the caller ignores or handles itself is left alone.
    """
    started: list[subprocess.Popen[Any]] = []
    held: list[int] = []
    defaults = (signal.SIG_DFL, signal.default_int_handler)
    caught: dict[int, Any] = {
        number: handler
        for number in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)
        if (handler := signal.getsignal(number)) in defaults
    }

    def kill() -> None:
        # macOS answers EPERM for a group that has already exited.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(started[0].pid, signal.SIGKILL)

    def deliver(number: int) -> None:
        signal.signal(number, caught[number])
        signal.raise_signal(number)

    def stop(number: int, _frame: object = None) -> None:
        if not started:
            held.append(number)  # the command is starting and has no pid yet
            return
        if started[0].returncode is None:
            kill()
        deliver(number)

    try:
        for number in caught:
            signal.signal(number, stop)
        with subprocess.Popen(argv, start_new_session=True, **options) as proc:
            started.append(proc)
            try:
                if held:
                    stop(held[0])
                yield proc
            except BaseException:
                kill()
                raise
    finally:
        for number, handler in caught.items():
            signal.signal(number, handler)
        if held and not started:
            deliver(held[0])  # the command did not start


def main(argv: list[str]) -> int:
    """The command's exit status, or 124 when the time limit stops its group."""
    limit = float(argv[0])
    try:
        with process_group(argv[1:]) as proc:
            return proc.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        print(f"no answer within {limit:g} s: stopped", file=sys.stderr)
        return 124


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
