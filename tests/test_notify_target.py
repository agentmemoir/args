# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A notice goes to the configured target as written, and to the fallback the same way."""

import os
import stat
import subprocess
import sys
from pathlib import Path

DRIVER = Path(__file__).resolve().parents[1] / "src/argus/driver"

SCRIPT = """\
set -euo pipefail
export LOG="$FAKE/log" DRY_RUN=0 NOTIFY_DEAD=0 NOTIFY_BROKEN="$FAKE/broken" NOTIFY_DISABLED=0
export PROFILE=profile CMD_HERMES="$FAKE/hermes" DISABLE_NOTIFY= DISABLE_DISCORD=
export CHANNEL="$TARGET" FALLBACK="$BACKUP"
source "$DRIVER/lib-driver-log.sh"
source "$DRIVER/lib-driver-notify.sh"
ts() { echo now; }
notify "$TEXT"
"""

# A hermes that records the target it was given and fails for the first target.
HERMES = """\
#!/bin/sh
echo "$@" >>"$(dirname "$0")/sent"
[ "$5" != "discord:1" ]
"""


def run(
    scratch: Path,
    target: str,
    backup: str = "",
    text: str = "hello",
    python: str = sys.executable,
) -> list[str]:
    hermes = scratch / "hermes"
    hermes.write_text(HERMES)
    hermes.chmod(hermes.stat().st_mode | stat.S_IXUSR)
    env = {
        "FAKE": str(scratch),
        "DRIVER": str(DRIVER),
        "TARGET": target,
        "BACKUP": backup,
        "TEXT": text,
        "PYTHON": python,
        "ARGUS": str(DRIVER.parent),
        "PATH": os.environ["PATH"],
    }
    subprocess.run(["bash", "-c", SCRIPT], env=env, check=False)
    sent = scratch / "sent"
    return sent.read_text().splitlines() if sent.exists() else []


def test_the_configured_target_is_used_as_written(exec_dir: Path) -> None:
    assert run(exec_dir, "discord:123") == ["-p profile send --to discord:123 hello"]


def test_the_fallback_is_used_as_written_when_the_first_target_fails(
    exec_dir: Path,
) -> None:
    sent = run(exec_dir, "discord:1", backup="discord:2")
    assert sent[-1] == "-p profile send --to discord:2 hello"
    assert all("discord:discord" not in line for line in sent)


def test_a_token_in_any_notice_is_neither_sent_nor_logged(exec_dir: Path) -> None:
    token = "sk-" + "ant-api03-" + "Ab1_-" * 18
    sent = run(exec_dir, "discord:123", text=f"HALTED: the call used {token} twice")
    assert sent == [
        "-p profile send --to discord:123 HALTED: the call used [redacted] twice"
    ]
    assert token not in (exec_dir / "log").read_text()


def test_a_notice_that_cannot_be_checked_is_sent_without_its_text(
    exec_dir: Path,
) -> None:
    sent = run(exec_dir, "discord:123", text="the text", python="false")
    assert len(sent) == 1
    assert "could not be checked for secrets" in sent[0]
    assert "the text" not in sent[0]
