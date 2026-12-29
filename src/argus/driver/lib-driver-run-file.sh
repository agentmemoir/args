#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# How the driver shell writes a file in a run folder or the driver state folder,
# and how it shows the text of one on a terminal.
#
# Sourced by each file that does either; not executable on its own. Each writer
# gives the file name and then the command whose output goes there, and the command
# runs in the calling shell. A link at the name is replaced by a regular file first;
# the file it points to stays as it is. A file that is already there is never
# removed: it is written in place, so a reader never finds a marker missing and the
# file keeps its mode.

# Put an empty regular file where a link is. Any other file stays. The rename leaves
# no moment without a file at the name, and the look at the name happens again
# inside Python, right before the rename, so a regular file that a writer running
# alongside this one has just put at the name is never replaced. Without a Python
# that can do it, the link is removed and the redirect that follows creates the file.
run_file_replace_link() {   # <file>
  [ -L "$1" ] || return 0
  "${PYTHON:-python3}" -I -c 'import os, sys
path, temporary = sys.argv[1:]
if not os.path.islink(path):
    raise SystemExit(0)
open(temporary, "x").close()
os.replace(temporary, path)' "$1" "$1.tmp.$$.$RANDOM$RANDOM" >/dev/null 2>&1 || true
  [ ! -L "$1" ] || rm -f "$1"
}

# Write a command's output to a file.
run_file_write() {   # <file> <command> [args...]
  run_file_replace_link "$1" || return
  "${@:2}" >"$1"
}

# The same for a command's error output; its standard output goes on unchanged.
run_file_write_stderr() {   # <file> <command> [args...]
  run_file_replace_link "$1" || return
  "${@:2}" 2>"$1"
}

# Add a command's output to the end of a file.
run_file_append() {   # <file> <command> [args...]
  run_file_replace_link "$1" || return
  "${@:2}" >>"$1"
}

# Run file text for a terminal, from stdin to stdout. Characters that are not
# printable, control characters among them, become a space, in any locale; newlines
# stay. A byte that is not UTF-8 becomes U+FFFD, the replacement character.
plain_text() {
  "${PYTHON:-python3}" -I -c 'import sys
text = sys.stdin.buffer.read().decode("utf-8", "replace")
text = "".join(c if c == "\n" or c.isprintable() else " " for c in text)
sys.stdout.buffer.write(text.encode("utf-8"))'
}

# Where the error output of a command given to the writers above goes.
with_stderr() { "$@" 2>&1; }
without_stderr() { "$@" 2>/dev/null; }
