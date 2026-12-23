# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The report job uses only the tracking issue that this workflow opened."""

import json
import os
import subprocess
from pathlib import Path
from typing import Any, cast

import yaml

ROOT = Path(__file__).resolve().parents[1]
TITLE = "Full driver suites failed on main"
SHA = "0123456789abcdef0123456789abcdef01234567"

# `gh` answers from files and applies no filter, so the script's own selection is
# what the tests see. A `--jq` program runs with the real jq, as gh runs it.
GH = """
gh() {
  printf '%s\\n' "$*" >>"$FIXTURE/calls"
  case "$1 $2" in
    "issue list") cat "$FIXTURE/list.json" ;;
    "issue view") jq -r "${@: -1}" "$FIXTURE/view.json" ;;
  esac
}
"""


def _script() -> str:
    text = (ROOT / ".github/workflows/full-suites.yml").read_text(encoding="utf-8")
    steps = cast(
        "list[dict[str, Any]]", yaml.safe_load(text)["jobs"]["report"]["steps"]
    )
    return next(str(step["run"]) for step in steps if "gh issue" in step.get("run", ""))


def _issue(number: int, login: str, title: str = TITLE) -> dict[str, Any]:
    is_bot = login.startswith("app/")
    return {
        "number": number,
        "title": title,
        "author": {"is_bot": is_bot, "login": login},
    }


def _run(
    tmp_path: Path,
    issues: list[dict[str, Any]],
    result: str,
    comments: list[dict[str, Any]] | None = None,
) -> list[str]:
    (tmp_path / "list.json").write_text(json.dumps(issues), encoding="utf-8")
    (tmp_path / "view.json").write_text(
        json.dumps({"comments": comments or []}), encoding="utf-8"
    )
    (tmp_path / "logs").mkdir()
    (tmp_path / "calls").touch()
    done = subprocess.run(
        ["bash", "-c", GH + _script()],
        cwd=tmp_path,
        env={
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "FIXTURE": str(tmp_path),
            "RUNNER_TEMP": str(tmp_path),
            "REPO": "example/project",
            "SELF_TEST": result,
            "GUARD": result,
            "SHA": SHA,
            "RUN_URL": "https://example.invalid/run",
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return (tmp_path / "calls").read_text(encoding="utf-8").splitlines()


def test_a_green_run_closes_only_the_issue_of_the_workflow(tmp_path: Path) -> None:
    issues = [
        _issue(900, "someone"),
        _issue(901, "app/other-app"),
        _issue(910, "app/github-actions", f"{TITLE} (copy)"),
        _issue(950, "app/github-actions"),
    ]
    calls = _run(tmp_path, issues, "success")
    assert "--author app/github-actions --label bug" in calls[0], calls
    assert [call.split(" -R")[0] for call in calls[1:]] == [
        "issue comment 950",
        "issue close 950",
    ]


def test_a_red_run_opens_an_issue_beside_one_of_another_author(tmp_path: Path) -> None:
    calls = _run(tmp_path, [_issue(900, "someone")], "failure")
    assert [call.split(" -R")[0] for call in calls[1:]] == ["issue create"]


def test_a_comment_of_another_author_does_not_stop_the_report(tmp_path: Path) -> None:
    own = {"author": {"login": "github-actions"}, "body": "Commit: an older one"}
    other = {"author": {"login": "someone"}, "body": f"Commit: {SHA}"}
    issues = [_issue(950, "app/github-actions")]
    calls = _run(tmp_path, issues, "failure", [own, other])
    assert calls[-1].startswith("issue comment 950"), calls


def test_a_commit_is_reported_once(tmp_path: Path) -> None:
    own = {"author": {"login": "github-actions"}, "body": f"Commit: {SHA}"}
    other = {"author": {"login": "someone"}, "body": "thanks"}
    issues = [_issue(950, "app/github-actions")]
    calls = _run(tmp_path, issues, "failure", [own, other])
    assert calls[-1].startswith("issue view 950"), calls
