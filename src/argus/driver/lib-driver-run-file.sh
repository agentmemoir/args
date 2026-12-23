#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# How the driver shell writes a file in a run folder or the driver state folder.
#
# Sourced by each library that writes one; not executable on its own. Each writer
# gives the file name and then the command whose output goes there, and the command
# runs in the calling shell. A link at the name is replaced by a new file, as
# atomic_file.py does for the Python writers; the file it points to stays as it is.

# Give the name back when a link holds it. Any other file stays.
run_file_unlink() {   # <file>
  [ ! -L "$1" ] || rm -f "$1"
}

# Free the name for a new file. A file that cannot be removed is left to the
# redirect that follows, which refuses it and says so. A name that holds neither a
# link nor a regular file is written as it is.
_run_file_clear() {   # <file>
  { [ ! -f "$1" ] && [ ! -L "$1" ]; } || rm -f "$1" 2>/dev/null || true
}

# Write a command's output to a new file. noclobber creates the file or fails, so a
# link that appears after the name was freed is refused too. The command itself runs
# with noclobber off.
run_file_write() {   # <file> <command> [args...]
  local -
  _run_file_clear "$1"
  set -C
  { set +C; "${@:2}"; } >"$1"
}

# The same for a command's error output; its standard output goes on unchanged.
run_file_write_stderr() {   # <file> <command> [args...]
  local -
  _run_file_clear "$1"
  set -C
  { set +C; "${@:2}"; } 2>"$1"
}

# Add a command's output to the end of a file.
run_file_append() {   # <file> <command> [args...]
  run_file_unlink "$1" || return
  "${@:2}" >>"$1"
}

# Where the error output of a command given to the writers above goes.
with_stderr() { "$@" 2>&1; }
without_stderr() { "$@" 2>/dev/null; }
