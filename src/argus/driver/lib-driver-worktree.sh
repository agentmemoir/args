#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# The run's git worktree: its stages work there, and the main checkout keeps its
# branch and its files. phase_worktree.py owns the rules.
#
# Sourced by phase-driver.sh; not executable on its own.

# shellcheck disable=SC1091
. "${BASH_SOURCE[0]%/*}/lib-driver-lockfree.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-run-file.sh"

phase_worktree_cli() {   # <open|path|close> <number>
  "$PYTHON" -P "$ARGUS/phase_worktree.py" "$1" "${ARGUS_CONFIG_ARGS[@]}" \
    --root "$REPO" --phase "$2" --kind "${work_kind:-phase}"
}

# Set PHASE_WORKTREE to the checkout the run works in, making the worktree when
# it is missing. Returns 1 with the reason logged.
phase_worktree_open() {   # <number>
  local reason=()
  mkdir -p "$RUN_DIR"
  PHASE_WORKTREE="$(run_file_write_stderr "$RUN_DIR/phase-worktree.log" phase_worktree_cli open "$1")" && return 0
  mapfile -t reason <"$RUN_DIR/phase-worktree.log"
  log "worktree: ${work_kind:-phase} $1 has none; ${reason[*]: -1}"
  return 1
}

# The checkout the run works in now: its worktree, or the main checkout.
phase_worktree_path() {   # <number>
  phase_worktree_cli path "$1" 2>/dev/null || printf '%s\n' "$REPO"
}

# Remove the run's worktree. One that holds work stays, and the log says why.
phase_worktree_close() {   # <number>
  local out
  out="$(phase_worktree_cli close "$1" 2>&1)" || out="it could not be checked: $out"
  [ -z "$out" ] || log "worktree: kept for ${work_kind:-phase} $1: $out"
  return 0
}

# The worktree a session works in, on the run's branch, removed when the session
# ends unless it holds work. A tick has cut the branch already; a session started
# by hand has not. A stopped session keeps it, so a release or a resume finds it.
phase_worktree_session() {   # <number> <rel>
  local note=()
  PHASE_WORKTREE="$REPO"
  [ -z "${DRIVER_STUB_COORDINATION:-}" ] || return 0
  phase_worktree_open "$1" || return 1
  if [ "$PHASE_WORKTREE" -ef "$REPO" ]; then
    PHASE_WORKTREE="$REPO"
    mapfile -t note <"$RUN_DIR/phase-worktree.log"
    log "worktree: ${work_kind:-phase} $1: ${note[*]: -1}"
    return 0
  fi
  PHASE_WORKTREE_NUMBER="$1"
  trap '[ "${_STOPPED:-0}" = 1 ] || phase_worktree_close "$PHASE_WORKTREE_NUMBER"' EXIT
  ! lockfree ${CMD_GIT:-git} -C "$PHASE_WORKTREE" symbolic-ref -q HEAD >/dev/null 2>&1 || return 0
  [ "${work_kind:-phase}" = issue ] || group_take_declared "$1" || {
    log "worktree: the reservation group of phase $1 could not be read; no launch"
    return 1
  }
  run_file_write "$RUN_DIR/phase-branch.json" without_stderr "$PYTHON" "$ARGUS/gitsync/main.py" \
    "${ARGUS_CONFIG_ARGS[@]}" --root "$PHASE_WORKTREE" --mode branch --phase "$1" \
    --phases "$(basename "$2" .md)" "${GITSYNC_KIND_ARGS[@]+"${GITSYNC_KIND_ARGS[@]}"}" \
    --phases-directory "$(phases_dir)" "${GROUP_ARGS[@]+"${GROUP_ARGS[@]}"}" && return 0
  log "worktree: ${work_kind:-phase} $1 has no branch; no launch (see $RUN_DIR/phase-branch.json)"
  return 1
}

# A run works in its own worktree, and glide keeps its run folder in the main
# checkout with --run-root. A glide without the flag would end a run with a usage
# error, so it is refused before any work starts.
glide_has_run_root() {
  [[ "$(lockfree "$CMD_GLIDE" run --help 2>&1 </dev/null)" == *--run-root* ]]
}

# The same refusal for a run that is about to start. The layout with no worktree
# never passes the flag, so it takes a glide without it.
glide_fits_layout() {
  glide_has_run_root || [ "$(phase_worktree_cli layout 0 2>/dev/null)" = shared ] && return 0
  PREFLIGHT_REASON="glide ('$CMD_GLIDE') has no 'run --run-root' flag, which Argus needs to run work in its own worktree; update glide"
  return 1
}
