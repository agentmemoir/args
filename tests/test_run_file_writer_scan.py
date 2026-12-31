# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""A new direct file writer in the driver or the package fails this test.

A file in a run folder or the driver state folder is written through
``lib-driver-run-file.sh`` in the shell and ``atomic_file.py`` in Python. A direct
writer is listed here with the reason it is safe where it is.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src/args"

# A redirect to a named file, or a command that writes one.
SHELL_WRITER = re.compile(
    r"(?<![<>=-])(?:>>|<>|>)\|?(\s*\"(?=\S)|\s*'(?=\S)|\s*\$|[\w/.~]|"
    r"\s+[\w.~/-]*[./~][\w.~/-]*)"
    r"|(?<![\w./-])(touch|tee|cp|mv|truncate)\s"
    r"|(?<![\w./-])(?:sed\s+(?:-\S+\s+)*-i|\bdd\s+[^|;&]*of=|ln\s+-\S|"
    r"install\s+(?:\S+\s+)+\S*[./~]|sort\s+(?:-\S+\s+)*-o\b)"
)
# Python inside a driver file that opens a file to write or to append.
INLINE_WRITER = re.compile(
    r"open\([^)]*,\s*[\"'][wa]|write_text\(|write_bytes\("
    r"|\.open\(\s*[\"'][wa]|mode\s*=\s*[\"'][wa]|\bos\.open\("
)
HARMLESS = re.compile(r"[0-9&]?>>?\s*/dev/null|[0-9]?>&[0-9-]")

SHELL_ALLOWED = {
    # A lock is opened only when its name is not a link, and checked after the lock.
    'lib-driver-checkout.sh|if ( exec 8<>"$lock" && driver_fd_is_regular 8 '
    '&& driver_flock 8 && driver_lock_fd_holds_the_name 8 "$lock" ) 2>/dev/null; then',
    # A lock is opened read and write, so a named pipe at the name opens at once and
    # the type check after the open refuses it. Nothing is written to the lock.
    'lib-driver-checkout.sh|if { exec 9<>"$LOCK"; } 2>/dev/null && driver_fd_is_regular 9; then',
    'lib-driver-checkout.sh|{ exec 8<>"$lock"; } 2>/dev/null || return 1',
    # The v0.1.0 lock, opened the same way before it is replaced by a link.
    'lib-driver-legacy.sh|{ exec 7<>"$1"; } 2>/dev/null && driver_fd_is_regular 7 || exit 4',
    # The worktree's own link to its run-folder top: it is made only in a worktree
    # just added, and the round refuses when Git does not ignore the link.
    'lib-driver-repair-worktree.sh|ln -s "$REPO/$top" "$wt/$top"',
    # The shared helper.
    'lib-driver-run-file.sh|"${@:2}" >"$1"',
    'lib-driver-run-file.sh|"${@:2}" 2>"$1"',
    'lib-driver-run-file.sh|"${@:2}" >>"$1"',
    # A link at the name is replaced first; the call adds no text.
    'lib-driver-log.sh|run_file_replace_link "$LOG" && touch "$LOG"',
    'lib-driver-select.sh|run_file_replace_link "$LOG" && touch "$LOG"',
    # The command tmux runs replaces a link itself.
    'phase-tmux.sh|[ -z "$logfile" ] || "$TMUX_BIN" pipe-pane -t "$wid" -o '
    '"{ [ ! -L $logfile ] || rm -f $logfile; } && cat >> $logfile" 2>/dev/null || true',
    # A read through a descriptor a link at the name cannot follow: a symbolic
    # link at the lock name is refused, and no file of its target is opened. The open
    # does not wait on a named pipe, and the type check refuses one.
    "lib-driver-checkout.sh|"
    "descriptor = os.open(sys.argv[1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)",
}

# The number of direct writers in each Python file that may have one.
PYTHON_ALLOWED = {
    "atomic_file.py": 6,  # the shared helpers, including the no-link append
    "board/remedy.py": 2,  # its self-test's own temporary folder
    "estimate.py": 1,  # the user's factor file, also through a link
    "exec_tempdir.py": 1,  # a temporary folder it has just made
    "phases/index.py": 2,  # the user's phase index, also through a link
}


def _shell_writers(root: Path) -> set[str]:
    found: set[str] = set()
    for path in sorted(root.glob("*.sh")):
        if "selftest" in path.name:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.strip()
            if code.startswith("#"):
                continue
            if SHELL_WRITER.search(HARMLESS.sub("", code)) or INLINE_WRITER.search(
                code
            ):
                found.add(f"{path.name}|{code}")
    return found


def _is_writer(node: ast.Call) -> bool:
    name = getattr(node.func, "attr", getattr(node.func, "id", ""))
    if name in {"write_text", "write_bytes", "touch"}:
        return True
    if ast.unparse(node.func) in {
        "shutil.copy",
        "os.truncate",
        "sqlite3.connect",
        "logging.FileHandler",
    }:
        return True
    if name != "open":
        return False
    if ast.unparse(node.func) == "os.open":
        return True
    # The mode is the first argument of Path.open and the second of open.
    first = 0 if isinstance(node.func, ast.Attribute) else 1
    modes = [*node.args[first : first + 1]]
    modes += [word.value for word in node.keywords if word.arg == "mode"]
    return any(
        not isinstance(mode, ast.Constant) or set(str(mode.value)) & set("wax+")
        for mode in modes
    )


def _python_writers(root: Path) -> dict[str, int]:
    found: dict[str, int] = {}
    for path in sorted(root.rglob("*.py")):
        if "selftest" in path.name:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        count = sum(isinstance(n, ast.Call) and _is_writer(n) for n in ast.walk(tree))
        if count:
            found[path.relative_to(root).as_posix()] = count
    return found


def test_the_driver_has_no_other_direct_writer() -> None:
    assert _shell_writers(ROOT / "driver") == SHELL_ALLOWED


def test_the_package_has_no_other_direct_writer() -> None:
    assert _python_writers(ROOT) == PYTHON_ALLOWED


def test_the_scan_finds_each_form_of_shell_writer(tmp_path: Path) -> None:
    lines = [
        'printf x >"$RUN_DIR/a"',
        'printf x >> "$LOG"',
        "printf x >|$HALT",
        "printf x > out.txt",
        "printf x > 'out.txt'",
        'tool 2>"$err" || true',
        'tool >"$RUN_DIR/a" 2>&1',
        "tool &>out.txt",
        'exec 3<>"$RUN_DIR/a"',
        'sed -i s/old/new/ "$RUN_DIR/a"',
        'dd of="$RUN_DIR/a"',
        'ln -sf "$RUN_DIR/b" "$RUN_DIR/a"',
        'ln -s "$RUN_DIR/b" "$RUN_DIR/a"',
        'install -m 600 src "$RUN_DIR/a"',
        'install src "$RUN_DIR/a"',
        'truncate -s 0 "$RUN_DIR/a"',
        'sort -o "$RUN_DIR/a" "$RUN_DIR/a"',
        'touch "$LOG"',
        'cp "$a" "$b"',
        'with open(path, "w", encoding="utf-8") as handle:',
        'python -c \'open("$RUN_DIR/a", mode="w")\'',
        'python -c \'Path("$RUN_DIR/a").open("w")\'',
        "python -c 'os.open(\"$RUN_DIR/a\", os.O_CREAT)'",
    ]
    clean = [
        'tool >/dev/null 2>&1 || echo "usage: x <N>" >&2',
        '# printf x >"$a"',
        'tool <"$RUN_DIR/a" 2>/dev/null',
        'sed -n 1p "$RUN_DIR/a"',
        'dd if="$RUN_DIR/a" count=1',
        "sort -u",
        'grep -q "a > b" "$RUN_DIR/a"',
        "(( count > 10 ))",
        'python -c \'Path("$RUN_DIR/a").open("rb")\'',
        'python -c \'open("$RUN_DIR/a", mode="rb")\'',
    ]
    (tmp_path / "lib-new.sh").write_text("\n".join(lines + clean), encoding="utf-8")
    assert _shell_writers(tmp_path) == {f"lib-new.sh|{line}" for line in lines}


def test_the_scan_finds_each_form_of_python_writer(tmp_path: Path) -> None:
    (tmp_path / "new.py").write_text(
        "path.write_text(text)\npath.write_bytes(raw)\npath.touch()\n"
        'path.open("a")\nopen(path, "w")\nopen(path, mode="x")\nos.open(path, flags)\n'
        "shutil.copy(src, dst)\nos.truncate(path, size)\nsqlite3.connect(db)\n"
        "logging.FileHandler(log)\n"
        'path.open()\nopen(path)\npath.open("rb")\nshutil.copy2(src, dst)\n',
        encoding="utf-8",
    )
    assert _python_writers(tmp_path) == {"new.py": 11}
