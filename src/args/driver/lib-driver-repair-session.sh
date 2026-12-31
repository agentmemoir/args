#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# One repair round inside the phase window: bring the branch up to its base,
# run the repair pipeline, push the agent's commit, and remove the worktree.
#
# Sourced by lib-driver-repair.sh; not executable on its own.

# shellcheck disable=SC1091
. "${BASH_SOURCE[0]%/*}/lib-driver-lockfree.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-run-file.sh"

# One repair round, inside the phase window. It runs the repair pipeline in the
# round's worktree, pushes the agent's commit to the pull request branch (never
# force; a moved branch rejects the push), and removes the worktree.
# Bring a repair round's checkout up to its base before the repair agent starts.
# Sets BASE_SYNC_STATE to clean, conflict, or failed. On a conflict, BASE_SYNC_NOTE
# tells the agent to finish the merge that git left in progress.
base_sync_repair() {  # <key> <worktree> <branch>
  local key="$1" wt="$2" branch="$3" out rc=0 line
  BASE_SYNC_STATE=failed BASE_SYNC_NOTE=""
  rm -f "$RUN_DIR/repair-$key.base"
  out="$("$PYTHON" "$ARGS/gitsync/base_sync_cli.py" "${ARGS_CONFIG_ARGS[@]}" \
    --repo "$wt" --pr-branch "$branch" 2>&1)" || rc=$?
  while IFS= read -r line; do
    if [ -n "$line" ]; then log "repair $key: $line"; fi
  done <<<"$out"
  case "$rc" in
    0) BASE_SYNC_STATE=clean ;;
    3)
      BASE_SYNC_STATE=conflict
      BASE_SYNC_NOTE="A merge of the base into this branch stopped on text conflicts. Run git status, resolve the conflicted files, and commit the merge before the other work. " ;;
  esac
  # A failed check keeps its first line, so the Needs You notice can name it.
  if [ "$BASE_SYNC_STATE" = failed ]; then
    run_file_write "$RUN_DIR/repair-$key.base" head -n 1 <<<"$out"
  fi
}

run_repair_session() {
  local key="$1" task="$2" branch="$3" item="$4" wt saves start rc=0 prior_state fresh_args=() head base_line
  local folder before_file after
  wt="$(repair_worktree "$key")"
  # The head the launch was made on: the branch as the launch fetched it.
  head="$(lockfree "$CMD_GIT" -C "$REPO" rev-parse -q --verify "refs/remotes/$(repair_remote "$REPO")/$branch" 2>/dev/null || true)"
  trap 'rm -f "$PIDFILE"; exit 130' HUP INT TERM
  run_file_write "$PIDFILE" printf '%s\n' "$$"
  tmux_set_title "repair $key running"
  if ! cd "$wt"; then
    repair_refuse "$key" "$head" "its worktree is missing"
  elif ! repair_owned "$item"; then
    repair_refuse "$key" "$head" "$REPAIR_REFUSED"
    cd "$REPO" || true
    repair_worktree_remove "$wt" none || true
  else
    # The start of the round, before the agent launches (belief 10): the branch is
    # brought up to its base first, so the agent never starts on a stale branch.
    start="$(lockfree "$CMD_GIT" -C "$wt" rev-parse HEAD 2>/dev/null)"
    base_sync_repair "$key" "$wt" "$branch"
    if [ "$BASE_SYNC_STATE" = failed ]; then
      base_line="$(head -n 1 "$RUN_DIR/repair-$key.base" 2>/dev/null | LC_ALL=C tr -d '\000' || true)"
      repair_refuse "$key" "$head" "the base check failed${base_line:+: $base_line}"
    else
      # Every round of one pull request shares this run folder. glide refuses a finished
      # run unless --fresh starts it over, so a later round restarts it as glide_run_once
      # does for a phase. glide archives the folder first, so the earlier round's evidence stays.
      prior_state="$(terminal_state_of_file "$RUN_DIR/repair-$key/run.json")"
      if [ -n "$prior_state" ]; then
        fresh_args=(--fresh)
        log "repair $key run is terminal ($prior_state); restarting it with --fresh"
      fi
      folder="$RUN_DIR/repair-$key"
      before_file="$RUN_DIR/repair-$key.before.json"
      repair_snapshot "$folder" "$before_file" >/dev/null 2>&1 || true
      # The pipeline's hooks read the configuration file this driver loaded.
      # The stage folder under the run state is glide's temporary folder, as in a phase run:
      # the caller's TMPDIR may be mounted noexec.
      mkdir -p "$RUN_DIR/stage-tmp"
      # A runs folder inside the checkout resolves through the worktree's link to a
      # place outside the worktree, so glide is told the run folder's root.
      local root_args=()
      case "${WF:-}" in "$REPO"/*) root_args=(--run-root "$REPO") ;; esac
      TMPDIR="$RUN_DIR/stage-tmp" BUN_TMPDIR="$RUN_DIR/stage-tmp" \
        driver_legacy_stage_run "$ARGS_CONFIG_FILE" "$CMD_GIT" "$CMD_GLIDE" run --pipeline "$REPAIR_PIPELINE" \
        "${root_args[@]+"${root_args[@]}"}" "${fresh_args[@]+"${fresh_args[@]}"}" \
        --input "repair_id=$key" --input "repair_task=$BASE_SYNC_NOTE$task" || rc=$?
      after="$(lockfree "$CMD_GIT" -C "$wt" rev-parse HEAD 2>/dev/null)"
      if [ "$rc" -ne 0 ] && repair_proven_refusal "$folder" "$before_file"; then
        # glide's startup failed and the run folder shows no stage started: no agent ran.
        repair_refuse "$key" "$head" "glide refused its startup with rc=$rc before any stage"
      elif [ "$rc" -ne 0 ]; then
        log "repair $key: the run ended with rc=$rc; the round is counted and this round pushes nothing"
      elif repair_pushed "$wt" "$after"; then
        # The remote has HEAD. A HEAD that moved during the round was committed and pushed by it.
        if [ "$after" = "$start" ]; then
          log "repair $key: the run made no commit; nothing pushed to $branch"
        else
          log "repair $key: the round pushed its commit ${after:0:7} to $branch; the next tick reads the new checks"
        fi
      elif ! repair_owned "$item"; then
        log "repair $key: nothing pushed to $branch: $REPAIR_REFUSED"
      elif remote_git -C "$wt" push --quiet "$(repair_remote "$REPO")" "HEAD:refs/heads/$branch" >/dev/null 2>&1; then
        log "repair $key: pushed to $branch; the next tick reads the new checks"
      else
        log "repair $key: could not push to $branch (rc=$?)"
      fi
    fi
    cd "$REPO" || true
    # A round whose base check failed ran no agent, so there is no repair work to save.
    saves=agent
    [ "$BASE_SYNC_STATE" != failed ] || saves=none
    repair_worktree_remove "$wt" "$saves" || true
  fi
  tmux_set_title "repair $key done (rc=$rc)"
  rm -f "$PIDFILE"
  exit 0
}
