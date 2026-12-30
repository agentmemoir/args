# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A repair round runs and pushes only on the machine that published.

Each case runs the installed driver over the fixture's published phase, real
board and local remote, with a red check. The machine name in the driver's
configuration says which of two machines this run is.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from driver_publication_fixture import DriverPublication
from driver_publication_fixture import (
    driver_publication_fixture as driver_publication_fixture,  # noqa: F401
)

NOT_PUBLISHER = "another machine published the pull request"


def _red(fixture: DriverPublication) -> None:
    fixture.save_transport(bucket="fail")
    # The round refuses a checkout that does not ignore its links.
    with (fixture.root / ".git" / "info" / "exclude").open("a") as exclude:
        exclude.write("/vault\n")
    # The repair step also reads the merge state, which the shared gh stand-in lacks.
    gh = Path(json.loads(fixture.config.read_text())["commands"]["gh"])
    gh.write_text(
        gh.read_text().replace(
            "'comments': []", "'comments': [], 'mergeable': 'MERGEABLE'"
        )
    )
    (fixture.state / "halted").unlink()
    (fixture.config.parent / "repair.yaml").write_text("name: repair\n")


def _other_machine(fixture: DriverPublication) -> None:
    (fixture.config.parent / "machine.id").write_text("server-02\n")


def _log(fixture: DriverPublication) -> str:
    return (fixture.state / "driver.log").read_text()


def _launches(fixture: DriverPublication) -> list[str]:
    return [
        word for row in fixture.commands() for word in row if "--repair-session" in word
    ]


def _remote_head(fixture: DriverPublication) -> str:
    return subprocess.run(
        ["git", "ls-remote", "origin", f"refs/heads/{fixture.branch}"],
        cwd=fixture.root,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout.split()[0]


def test_another_machine_starts_no_round_and_counts_none(
    driver_publication: DriverPublication,
) -> None:
    fixture = driver_publication
    _red(fixture)
    _other_machine(fixture)

    result = fixture.tick()

    assert result.returncode == 0, result.stderr
    assert _launches(fixture) == []
    assert f"no round starts: {NOT_PUBLISHER}" in _log(fixture)
    assert "attempts" not in "".join(
        path.read_text() for path in fixture.state.glob("repair-*.json")
    )


@pytest.mark.parametrize("moved", ["never", "before the round", "during the round"])
def test_only_the_publishing_machine_pushes_the_round(
    driver_publication: DriverPublication, moved: str
) -> None:
    fixture = driver_publication
    _red(fixture)
    # The stand-in tmux shows the phase window once the driver has opened one.
    tmux = Path(json.loads(fixture.config.read_text())["commands"]["tmux"])
    tmux.write_text(
        tmux.read_text().replace(
            "print('@1 idle' if '#{window_id}' in args[-1] else 'idle')",
            f"w = 'phase' if 'new-window' in Path({str(fixture.calls)!r}).read_text()"
            " else 'idle'\n    print('@1 ' + w if '#{window_id}' in args[-1] else w)",
        )
    )
    # "During the round": another machine publishes while the agent works.
    receipt = fixture.run / "publication.json"
    move = (
        f"sed s/server-01/server-02/ '{receipt}' >'{receipt}.new' && "
        f"mv '{receipt}.new' '{receipt}'"
        if moved == "during the round"
        else ":"
    )
    glide = Path(json.loads(fixture.config.read_text())["commands"]["glide"])
    glide.write_text(
        "#!/bin/sh\necho --run-root\n"
        'case "$*" in *--input*) git commit -q --allow-empty -m repaired && '
        f"{move} ;; esac\n"
    )
    tick = fixture.tick()
    assert tick.returncode == 0, tick.stderr
    assert len(_launches(fixture)) == 1, _log(fixture)
    launch = _launches(fixture)[0]
    assert "attempts" in (fixture.state / "repair-7.json").read_text()
    before = _remote_head(fixture)
    if moved == "before the round":
        _other_machine(fixture)

    env = {k: v for k, v in os.environ.items() if not k.startswith("ARGUS_")}
    subprocess.run(
        ["bash", "-c", launch],
        cwd=fixture.root,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=60,
    )

    assert (_remote_head(fixture) != before) is (moved == "never"), _log(fixture)
    if moved == "before the round":
        assert f"no agent ran: {NOT_PUBLISHER}" in _log(fixture)
    if moved == "during the round":
        assert f"nothing pushed to {fixture.branch}: {NOT_PUBLISHER}" in _log(fixture)
