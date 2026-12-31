#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# The repair round's launch and refusal steps: the refusal record, the run
# folder snapshot that proves a refusal, and the tmux launch.
#
# Sourced by lib-driver-repair.sh; not executable on its own.

# shellcheck disable=SC1091
. "${BASH_SOURCE[0]%/*}/lib-driver-run-file.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-worktree.sh"

# A launch that runs no agent is refused, and a refused launch uses no round. The
# reason and the head the launch was made on go to the run folder. The next tick
# takes the counted round back and counts the refusal (repair_cli.py, refused).
# Refusals have their own cap, so a launch that keeps refusing ends in one Needs You.
repair_refuse() {  # <key> <head> <reason>
  local reason
  reason="$(printf '%s' "${3:-no reason recorded}" | head -n 1)"
  log "repair $1: the launch was refused and no agent ran: $reason"
  run_file_write "$RUN_DIR/repair-$1.refused" printf '%s\n%s\n%s\n' "$2" "$(date +%s)" "$reason"
}

# The run folder's snapshot before a glide launch. A refused launch is proven only when
# the folder shows that glide's startup failed before any stage (repair_refusal.py).
repair_snapshot() {  # <run folder> <snapshot file>
  "$PYTHON" -P - "$ARGS" "$1" "$2" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import _bootstrap
from args.gitsync import repair_refusal
repair_refusal.save_snapshot(Path(sys.argv[2]), Path(sys.argv[3]))
PY
}

# Exit 0 only when the run folder proves no stage started. Any other result, including
# an error, leaves the launch counted as a round.
repair_proven_refusal() {  # <run folder> <snapshot file>
  "$PYTHON" -P - "$ARGS" "$1" "$2" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import _bootstrap
from args.gitsync import repair_refusal
sys.exit(0 if repair_refusal.refused_by_proof(Path(sys.argv[2]), Path(sys.argv[3])) else 1)
PY
}

repair_launch() {
  local key="$1" task="$2" branch="$3" head="$4" item="$5" launch quoted setting
  glide_has_run_root \
    || { repair_refuse "$key" "$head" "glide has no 'run --run-root' flag; update glide"; return 1; }
  repair_worktree_add "$key" "$branch" \
    || { repair_refuse "$key" "$head" "the worktree for $branch could not be added"; return 1; }
  printf -v launch 'bash %q' "$SELF"
  for setting in "${ARGS_CONFIG_ARGS[@]}"; do
    printf -v quoted ' %q' "$setting"
    launch="$launch$quoted"
  done
  printf -v quoted ' --repair-session %q %q %q %q' "$key" "$task" "$branch" "$item"
  launch="$launch$quoted"
  9>&- tmux_session_ensure \
    || { repair_refuse "$key" "$head" "the tmux session '$SESSION' could not be created"; repair_worktree_remove "$(repair_worktree "$key")"; return 1; }
  tmux_set_title "repair $key starting"
  9>&- tmux_phase_window_open "$launch" "$RUN_DIR/session-repair-$key.log" \
    || { repair_refuse "$key" "$head" "the tmux window did not open"; repair_worktree_remove "$(repair_worktree "$key")"; return 1; }
  tmux_phase_window_select
  log "launched repair $key in tmux '$SESSION' window 'phase'"
}
