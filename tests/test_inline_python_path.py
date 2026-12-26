# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The driver's inline Python never imports a module from the working directory.

`python -c`, `python -` and `python -m` put the working directory first on
`sys.path`, and a tick works inside the checkout it publishes. `-P` leaves it out.
"""

import re
from pathlib import Path

from test_check_pre_run import ROOT, build, check

# A Python call and the first word after it, when that word is an option.
CALL = re.compile(r"""(?:\$\{?(?:CMD_)?PYTHON[^\s"]*"?|\bpython3?)\s+(-\S*)""")


def _inline_calls() -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []
    for path in sorted((ROOT / "src/argus").rglob("*.sh")):
        text = path.read_text(encoding="utf-8").replace("\\\n", " ")
        for line in text.splitlines():
            if line.lstrip().startswith("#"):
                continue
            calls += [(f"{path.name}: {line.strip()}", o) for o in CALL.findall(line)]
    return calls


def test_every_inline_python_call_leaves_out_the_working_directory() -> None:
    calls = _inline_calls()
    assert calls, "the scan found no inline Python call, so it proves nothing"
    # -I includes -P.
    assert [line for line, option in calls if option not in ("-P", "-I")] == []


def test_check_ignores_modules_in_the_working_directory(
    tmp_path: Path, exec_dir: Path
) -> None:
    stub = exec_dir / "glide"
    stub.write_text("#!/bin/sh\necho --run-root\n", encoding="utf-8")
    stub.chmod(0o755)
    config, root = build(tmp_path, stub, None)
    ran = tmp_path / "ran"
    for name in ("json", "pathlib", "yaml"):
        (root / f"{name}.py").write_text(
            f"open({str(ran)!r}, 'a').write({name!r})\nraise ImportError({name!r})\n",
            encoding="utf-8",
        )
    done = check(config, root)
    assert not ran.exists(), ran.read_text(encoding="utf-8")
    assert "PyYAML OK" in done.stdout, done.stdout + done.stderr
