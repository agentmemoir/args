# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""Run a command in a process group of its own that stops with this process."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
from collections.abc import Generator
from typing import Any


@contextlib.contextmanager
def process_group(
    argv: list[str], **options: Any
) -> Generator[subprocess.Popen[Any], None, None]:
    """Yield the command; kill its whole group when this process gives up on it.

    That is when the block raises, such as at a time limit or an interrupt, and
    when SIGTERM or SIGHUP arrives, which then ends this process as it would have.
    A signal that is not at its default, such as an ignored one, is left alone.
    """
    started: list[subprocess.Popen[Any]] = []
    held: list[int] = []

    def kill() -> None:
        # macOS answers EPERM for a group that has already exited.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(started[0].pid, signal.SIGKILL)

    def end(number: int, _frame: object = None) -> None:
        if not started:
            held.append(number)  # the command is starting and has no pid yet
            return
        if started[0].returncode is None:
            kill()
        signal.signal(number, signal.SIG_DFL)
        os.kill(os.getpid(), number)

    caught = [
        number
        for number in (signal.SIGTERM, signal.SIGHUP)
        if signal.getsignal(number) == signal.SIG_DFL
    ]
    for number in caught:
        signal.signal(number, end)
    try:
        with subprocess.Popen(argv, start_new_session=True, **options) as proc:
            started.append(proc)
            try:
                if held:
                    end(held[0])
                yield proc
            except BaseException:
                kill()
                raise
    finally:
        for number in caught:
            signal.signal(number, signal.SIG_DFL)
        if held and not started:
            os.kill(os.getpid(), held[0])  # the command did not start
