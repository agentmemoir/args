# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A hook command that Argus stops leaves no process behind to change anything."""

from __future__ import annotations

import json
import os
import select
import signal
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from argus import conventions, hooks_setup, prerun_hook

# $0 is a named pipe and $1 the file that the child would write later. The shell
# and everything it starts hold the pipe open until they end. Nothing starts after
# "started": a process being forked while its group is killed can survive.
LEAVES_A_CHILD = """
exec 3>"$0"
(sh -c 'echo started >&3; exec sleep 8'; echo late > "$1") &
wait
"""
REPLACEMENT = chr(0xFFFD)  # what a byte that is not UTF-8 is read as


class Stub:
    """A stub command that leaves a child running, and whether that child ended."""

    def __init__(self, folder: Path, target: Path) -> None:
        pipe = folder / "alive"
        os.mkfifo(pipe)
        self.reader = os.open(pipe, os.O_RDONLY | os.O_NONBLOCK)
        self.argv = ["/bin/sh", "-c", LEAVES_A_CHILD, str(pipe), str(target)]

        self.read = b""

    def started(self) -> bool:
        """Wait until the child is running."""
        if not self.read and select.select([self.reader], [], [], 10)[0]:
            self.read = os.read(self.reader, 64)
        return self.read.strip() == b"started"

    def all_ended(self) -> bool:
        """Read to the end of the pipe, which comes when its last holder ends."""
        while select.select([self.reader], [], [], 5)[0]:
            chunk = os.read(self.reader, 64)
            if not chunk:
                return self.read.strip() == b"started"
            self.read += chunk
        return False


@pytest.fixture
def interrupt_soon() -> Iterator[None]:
    """Raise KeyboardInterrupt in the test one second from now."""

    def interrupt(*_: object) -> None:
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGALRM, interrupt)
    signal.setitimer(signal.ITIMER_REAL, 1)
    yield
    signal.setitimer(signal.ITIMER_REAL, 0)
    signal.signal(signal.SIGALRM, previous)


def _pipeline(tmp_path: Path, pre_run: list[str]) -> Path:
    path = tmp_path / "pipeline.yaml"
    path.write_text(f"hooks:\n  pre_run: {json.dumps(pre_run)}\n", encoding="utf-8")
    return path


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A checkout with an old hook, and a pipeline whose pre_run hook refuses it."""
    monkeypatch.setattr(conventions, "_settings", {"commands.git": "git"})
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo = tmp_path / "work"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("old", encoding="utf-8")
    return repo, _pipeline(tmp_path, [sys.executable, "-c", "raise SystemExit(1)"])


def test_an_install_command_past_the_limit_cannot_change_the_hook(
    tmp_path: Path, checkout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, pipeline = checkout
    hook = repo / ".git" / "hooks" / "pre-commit"
    stub = Stub(tmp_path, hook)
    monkeypatch.setattr(hooks_setup, "INSTALL_TIMEOUT_S", 1)

    status, line = hooks_setup.ensure_hooks(tmp_path, repo, pipeline, stub.argv)

    assert status == 1, line
    assert "did not finish" in line, line
    assert "timed out after 1 seconds" in line, line
    assert stub.all_ended()
    assert hook.read_text(encoding="utf-8") == "old"


@pytest.mark.usefixtures("interrupt_soon")
def test_an_interrupted_install_command_cannot_change_the_hook(
    tmp_path: Path, checkout: tuple[Path, Path]
) -> None:
    repo, pipeline = checkout
    hook = repo / ".git" / "hooks" / "pre-commit"
    stub = Stub(tmp_path, hook)

    with pytest.raises(KeyboardInterrupt):
        hooks_setup.ensure_hooks(tmp_path, repo, pipeline, stub.argv)

    assert stub.all_ended()
    assert hook.read_text(encoding="utf-8") == "old"


def _check(tmp_path: Path, pre_run: list[str]) -> int:
    pipeline = _pipeline(tmp_path, pre_run)
    override = tmp_path / "no-override.toml"
    return prerun_hook.main(["--pipeline", str(pipeline), "--override", str(override)])


def test_a_pre_run_hook_past_the_deadline_leaves_no_child(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stub = Stub(tmp_path, tmp_path / "late")
    monkeypatch.setattr(prerun_hook, "HOOK_TIMEOUT_S", 1.0)

    assert _check(tmp_path, stub.argv) == 1

    assert "exceeded its 1 second deadline" in capsys.readouterr().out
    assert stub.all_ended()
    assert not (tmp_path / "late").exists()


@pytest.mark.usefixtures("interrupt_soon")
def test_an_interrupted_pre_run_hook_leaves_no_child(tmp_path: Path) -> None:
    stub = Stub(tmp_path, tmp_path / "late")

    with pytest.raises(KeyboardInterrupt):
        _check(tmp_path, stub.argv)

    assert stub.all_ended()
    assert not (tmp_path / "late").exists()


@pytest.mark.parametrize(
    ("status", "report"),
    [(0, "accepted (exit 0)"), (1, f"REFUSED (exit 1: {REPLACEMENT})")],
)
def test_a_pre_run_hook_that_prints_other_than_utf_8_is_judged_by_its_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: int, report: str
) -> None:
    noisy = (
        "import sys; sys.stdout.buffer.write(bytes([255])); "
        f"sys.stderr.buffer.write(bytes([255])); sys.exit({status})"
    )

    assert _check(tmp_path, [sys.executable, "-c", noisy]) == status

    assert report in capsys.readouterr().out


# A Python process that makes one of the two calls, as the driver does.
CALLS = {
    "install": """
import sys
from pathlib import Path
from argus import conventions, hooks_setup
conventions._settings = {"commands.git": "git"}
hooks_setup.ensure_hooks(
    Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:]
)
""",
    "pre_run": """
import sys
from argus import prerun_hook
prerun_hook.main(["--pipeline", sys.argv[3], "--override", sys.argv[1] + "/none"])
""",
}


STOPS = [signal.SIGHUP, signal.SIGINT, signal.SIGTERM]  # what the driver stops on


def _default(number: signal.Signals) -> str:
    """Code that gives a signal Python's own handling, whatever the test run has."""
    handler = "default_int_handler" if number == signal.SIGINT else "SIG_DFL"
    return f"import signal; signal.signal({int(number)}, signal.{handler})\n"


@pytest.mark.parametrize("number", STOPS)
@pytest.mark.parametrize("call", list(CALLS))
def test_a_signal_to_the_caller_stops_what_the_command_started(
    tmp_path: Path, checkout: tuple[Path, Path], call: str, number: signal.Signals
) -> None:
    repo, pipeline = checkout
    stub = Stub(tmp_path, tmp_path / "late")
    if call == "pre_run":
        pipeline = _pipeline(tmp_path, stub.argv)
    code = _default(number) + CALLS[call]
    argv = [sys.executable, "-c", code, str(tmp_path), str(repo), str(pipeline)]
    caller = subprocess.Popen([*argv, *stub.argv], start_new_session=True)
    assert stub.started()

    os.killpg(caller.pid, number)

    assert caller.wait(timeout=10) == -number
    assert stub.all_ended()


@pytest.mark.parametrize("number", STOPS)
def test_a_signal_during_the_start_of_a_command_stops_it(
    tmp_path: Path, checkout: tuple[Path, Path], number: signal.Signals
) -> None:
    repo, pipeline = checkout
    stub = Stub(tmp_path, tmp_path / "late")
    signal_in_popen = """
import signal, subprocess, time
start = subprocess.Popen.__init__
def start_then_signal(self, *args, **kwargs):
    start(self, *args, **kwargs)
    if args[0][0] == "/bin/sh":
        time.sleep(1)
        signal.raise_signal(NUMBER)
subprocess.Popen.__init__ = start_then_signal
""".replace("NUMBER", str(int(number)))
    code = _default(number) + signal_in_popen + CALLS["install"]
    argv = [sys.executable, "-c", code, str(tmp_path), str(repo), str(pipeline)]

    done = subprocess.run([*argv, *stub.argv], timeout=30, check=False)

    assert done.returncode == -number  # an uncaught KeyboardInterrupt also ends so
    assert stub.all_ended()


@pytest.mark.parametrize(
    ("number", "handling"),
    [
        (signal.SIGHUP, "signal.SIG_IGN"),
        (signal.SIGINT, "signal.SIG_IGN"),
        (signal.SIGTERM, "lambda *_: None"),
    ],
)
def test_a_signal_the_caller_ignores_or_handles_stays_so(
    tmp_path: Path,
    checkout: tuple[Path, Path],
    number: signal.Signals,
    handling: str,
) -> None:
    repo, pipeline = checkout
    stub = Stub(tmp_path, tmp_path / "late")
    code = (
        f"import signal; mine = {handling}; signal.signal({int(number)}, mine)\n"
        + CALLS["install"].replace(
            "conventions._settings",
            "hooks_setup.INSTALL_TIMEOUT_S = 2\nconventions._settings",
        )
        + f"assert signal.getsignal({int(number)}) == mine\n"
    )
    argv = [sys.executable, "-c", code, str(tmp_path), str(repo), str(pipeline)]
    caller = subprocess.Popen([*argv, *stub.argv], start_new_session=True)
    assert stub.started()

    os.killpg(caller.pid, number)

    assert caller.wait(timeout=10) == 0
    assert stub.all_ended()
