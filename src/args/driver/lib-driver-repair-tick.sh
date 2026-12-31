#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# The tick's repair step: the pending-review reads, the launch hold while the
# phase window runs, and the stop that ends the tick before new work.
#
# Sourced by lib-driver-repair.sh; not executable on its own.

# shellcheck disable=SC1091
. "${BASH_SOURCE[0]%/*}/lib-driver-run-file.sh"

# Stop the tick before new work. A read that failed leaves a pull request's state
# unknown, and an unknown state must never look like "no change" (SECURITY.md,
# rule 2). The next tick reads again.
repair_stop() {
  REPAIR_STOP=1
  log "repair: $1; no new work this tick, the next tick retries"
}

# The tick's repair step. $1 is the pending-review snapshot. A launched round
# sets PENDING_PUBLISHED, the tick's "no new work" signal, so the repair runs
# before any new work. A failed read sets REPAIR_STOP, which ends the tick the
# same way. While REPAIR_HOLD_LAUNCH is 1 (the phase window runs), the reads and
# notices still run, and no round starts.
repair_tick() {
  local rows pr branch draft item key out rc msg notice cleared what pr_head waiting
  [ -n "${REPAIR_PIPELINE:-}" ] || return 0
  [ -z "${DRIVER_STUB_COORDINATION:-}" ] || return 0
  [ ! -f "$HALT" ] || return 0
  [ "${REPAIR_HOLD_LAUNCH:-0}" = 1 ] || repair_worktree_prune
  # A missing pipeline would spend every round and end in a false escalation.
  if [ ! -r "$REPAIR_PIPELINE" ]; then
    log_changed repair-pipeline "repair: cannot read $REPAIR_PIPELINE; no repair round starts"
    return 0
  fi
  rows="$(printf '%s' "$1" | "$PYTHON" -P -c 'import json, sys
for row in json.load(sys.stdin).get("awaiting_review", []):
    if row.get("pull_request") and row.get("branch"):
        kind = "issue" if "issue" in row else "phase"
        print(row["pull_request"], row["branch"], "yes" if row.get("draft") else "no", f"{kind}:{row.get(kind)}")')" \
    || { repair_stop "the pull request list could not be read"; return 0; }
  while read -r pr branch draft item; do
    [ -n "$pr" ] || continue
    key="${pr%/}"; key="${key##*/}"
    pr_head="$(repair_remote_head "$branch")"
    [ -n "$pr_head" ] || { repair_stop "could not read the head of $branch for $pr"; continue; }
    rc=0
    out="$("$PYTHON" "$ARGS/gitsync/repair_cli.py" "${ARGS_CONFIG_ARGS[@]}" \
      --pull-request "$pr" --run-dir "$RUN_DIR" --head "$pr_head" \
      --attempts "$REPAIR_ATTEMPTS" --wait "$REPAIR_WAIT" --draft "${draft:-no}" \
      </dev/null)" || rc=$?
    if [ "$rc" -ne 0 ]; then
      what="$(selection_value read <<<"$out")"
      repair_stop "the ${what:-checks} of $pr could not be read (rc=$rc)"
      continue
    fi
    notice="$(selection_value notice <<<"$out")"
    [ -z "$notice" ] || notify "$notice"
    cleared="$(selection_value cleared <<<"$out")"
    [ -z "$cleared" ] || log "$cleared"
    # The first pull request that still needs the driver names the tick's wait.
    waiting="$(selection_value waiting <<<"$out")"
    if [ -n "$waiting" ] && [ -z "${WAITING_PR:-}" ]; then
      WAITING_PR="$key"; WAITING_STATE="$waiting"
    fi
    case "$(selection_value action <<<"$out")" in
      escalate) notify "$(selection_value message <<<"$out")" ;;
      unreadable)
        # The record stays unreadable on every tick, so the notice goes out once per message.
        msg="$(selection_value message <<<"$out")"
        [ "$(cat "$RUN_DIR/log-last-repair-record-$key" 2>/dev/null | LC_ALL=C tr -d '\000')" = "$msg" ] || notify "$msg"
        log_changed "repair-record-$key" "$msg" ;;
      repair)
        if [ "${REPAIR_HOLD_LAUNCH:-0}" = 1 ]; then
          log "repair $key waits: the phase window is running"
          continue
        fi
        repair_owned "$item" || { log_changed "repair-owner-$key" "repair $key: no round starts: $REPAIR_REFUSED"; continue; }
        # The round is counted before it launches. A round that cannot be counted never
        # launches. A launch refused before any agent runs is taken back on the next tick.
        "$PYTHON" "$ARGS/gitsync/repair_cli.py" "${ARGS_CONFIG_ARGS[@]}" \
          --pull-request "$pr" --run-dir "$RUN_DIR" --launched --head "$pr_head" \
          --attempts "$REPAIR_ATTEMPTS" --wait "$REPAIR_WAIT" </dev/null >/dev/null \
          || { log "repair $key: the round could not be counted; no round starts"; continue; }
        repair_launch "$key" "$(selection_value task <<<"$out")" "$branch" "$pr_head" "$item" </dev/null \
          || continue
        PENDING_PUBLISHED=$((PENDING_PUBLISHED + 1))
        return 0 ;;
    esac
  done <<<"$rows"
}

# The issue pull requests' repair step. A failed read holds new work only while its
# issue has attempts left; the other issues' repair checks still run. A listing that
# cannot run at all stops the tick.
repair_issue_reads() {
  local issue_rows held key text marker
  # A missing pipeline ends the step before the snapshot, which would spend one
  # gh read per issue run folder on a round that cannot start.
  if [ ! -r "$REPAIR_PIPELINE" ]; then
    log_changed repair-pipeline "repair: cannot read $REPAIR_PIPELINE; no repair round starts"
    return 0
  fi
  if ! issue_rows="$(issue_review_snapshot)"; then
    repair_stop "issue pull requests could not be listed"
    return 0
  fi
  # A notice goes out once per key: its text is kept in the run folder after the send,
  # so a tick that lists it again sends nothing. A crash before the send leaves the
  # notice listed, so the next tick sends it.
  while IFS=$'\t' read -r key text; do
    [ -n "$key" ] || continue
    marker="$RUN_DIR/log-last-notice-$key"
    if [ "$(cat "$marker" 2>/dev/null | LC_ALL=C tr -d '\000')" = "$text" ]; then continue; fi
    notify "$text"
    run_file_write "$marker" printf '%s' "$text"
  done < <(printf '%s' "$issue_rows" | "$PYTHON" -P -c 'import json, sys
for entry in json.load(sys.stdin).get("notices", []):
    print("\t".join(" ".join(str(entry[k]).split()) for k in ("key", "text")))')
  repair_tick "$issue_rows"
  held="$(selection_value held <<<"$issue_rows")"
  if [ -n "$held" ] && [ "$held" != "[]" ]; then
    REPAIR_STOP=1
    log_changed repair-held "repair: issue pull requests unread for $held; no new work this tick, the next attempt retries"
  fi
}

# The repair reads while the phase window runs. They record state and raise
# notices, but start no round: one active run stays the rule, and a round waits
# for the window to close.
repair_observe() {
  local pending
  [ -n "${REPAIR_PIPELINE:-}" ] && [ -z "${DRIVER_STUB_COORDINATION:-}" ] || return 0
  REPAIR_STOP=0
  REPAIR_HOLD_LAUNCH=1
  if [ "${WORK_SOURCE:-phases}" = issues ]; then
    repair_issue_reads
  elif pending="$(pending_review_snapshot)"; then
    repair_tick "$pending"
  else
    repair_stop "publication receipts could not be read, so no pull request's checks were read"
  fi
  REPAIR_HOLD_LAUNCH=0
  return 0
}
