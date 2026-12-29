#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# The launch-fault halt of an issue run (belief 3, belief 8, hard line 4).
#
# A launch fault is a run that fails before any stage starts, shown by evidence:
# glide's session record says `config_error` at hook point `pre_run`, or the
# issue branch cannot be cut. Glide also exits rc=2 for faults inside a stage,
# so rc=2 alone is not a launch fault. It is a fault of this host, not of the issue, so the next
# issue would fail the same way. The run keeps its claim and halts the line with
# the D65 pattern: the `$HALT` marker plus `halt_record_write`. `_drive` reads
# the marker before selection, so no tick claims another issue.
#
# The retry is the re-check. While halted, `launchfault_due` renews the claim
# with `claim_renew_now`, and removes the marker once the back-off has passed, and `_drive_resume` relaunches the same issue from the
# record. A run that starts clears the fault state; a run that fails at launch
# again halts again. After the third failed attempt one Needs You goes out, and
# the retries go on quietly at the last interval. No hand step resumes the line.
#
# The state file holds one line: `<issue> <attempts> <next retry epoch> <notified>`.

# shellcheck disable=SC1091
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib-driver-lockfree.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-run-file.sh"

LAUNCHFAULT_FILE_NAME=launch-fault
LAUNCHFAULT_PREFIX="launch fault:"

launchfault_now() { date +%s; }

# The attempts that a state file records for one phase or issue, or 0. The file holds
# `<number> <attempts> ...`. Only digits are read as a count, in base ten, so the
# caller can calculate with the answer. Any other content counts as no attempt.
state_attempts() {   # <file> <number>
  local number="" attempts="" _rest
  [ -f "$1" ] && read -r number attempts _rest <"$1" || true
  [ "$number" = "$2" ] || attempts=0
  case "$attempts" in ''|*[!0-9]*) attempts=0 ;; esac
  printf '%s' "$((10#$attempts))"
}

# A failed issue run is a launch fault only when glide's own record shows that
# its `pre_run` hook refused the run, so no stage started.
launchfault_is() {   # <rc> <session log> <offset>
  [ "${work_kind:-phase}" = issue ] && [ "$1" = 2 ] && halt_state_from_session "$2" "$3" \
    && [ "$HALT_LOG_STATE" = config_error ] && [ "$HALT_LOG_HOOK" = pre_run ]
}

# Halt the line on a launch fault, keep the claim, and plan the next attempt.
launchfault_halt() {   # <issue> <task file> <run dir> <state> <rc> <session log> <offset> [reason]
  local number="$1" rel="$2" run_dir="$3" state="$4" rc="$5"
  local file="$RUN_DIR/$LAUNCHFAULT_FILE_NAME"
  local attempts _seen notified=0 delay=1200 reason
  attempts="$(state_attempts "$file" "$number")"
  [ "$attempts" -eq 0 ] || read -r _seen _seen _seen notified <"$file" || true
  attempts=$((attempts + 1))
  [ "$attempts" -ge 2 ] || delay=600
  halt_state_from_session "$6" "$7"
  [ -z "$HALT_LOG_STATE" ] || state="$HALT_LOG_STATE"
  reason="${8:-${HALT_LOG_REASON:-glide exited with rc=$rc before any stage ran}}"
  if ! issue_stop_save "$number"; then
    state="$STOP_SAVE_STATE"; reason="$STOP_SAVE_REASON"
  fi
  run_file_write "$HALT" printf '%s issue %s attempt %s rc=%s state=%s at %s\n' "$LAUNCHFAULT_PREFIX" \
    "$number" "$attempts" "$rc" "${state:-unknown}" "$(ts)"
  halt_record_write "$number" "$rel" "$run_dir" "$state" "$rc" launch-fault "$reason"
  if [ "$attempts" -ge 3 ] && [ "$notified" != 1 ]; then
    notify "Needs You. Issue $number cannot start, and no other issue is taken: $reason
Action: fix that cause on this host.
Check: the next retry starts the run. Argus retries issue $number on the first tick at least $((delay / 60)) minutes after each attempt and resumes alone."
    notified=1
  fi
  local due=$(($(launchfault_now) + delay))
  run_file_write "$file" printf '%s %s %s %s\n' "$number" "$attempts" "$due" "$notified"
  # A retry runs only on a tick (launchfault_due), so name the earliest time.
  due="$(date -d "@$due" +%H:%M 2>/dev/null || date -r "$due" +%H:%M)"
  log "launch-fault: issue $number attempt $attempts rc=$rc state=${state:-unknown}; claim kept, no new issue; retry on the first tick at or after $due"
  tmux_set_title "HALTED issue $number (launch fault)"
}

# The run started, so the launch fault is gone.
launchfault_clear() {
  rm -f "$RUN_DIR/$LAUNCHFAULT_FILE_NAME"
}

# On a tick, renew the held claim, and lift a launch-fault halt whose back-off
# has passed, so the tick resumes the same issue from the halt record. A claim
# given back by any path (release, abandon) ends the fault: its halt, record and
# count go, so a later fault counts and notifies again. Any other halt is left
# alone.
launchfault_due() {
  local file="$RUN_DIR/$LAUNCHFAULT_FILE_NAME" number attempts next _notified
  [ -f "$HALT" ] && [ -f "$file" ] || return 0
  case "$(cat "$HALT" | LC_ALL=C tr -d '\000')" in
    "$LAUNCHFAULT_PREFIX"*) ;;
    *) return 0 ;;
  esac
  read -r number attempts next _notified <"$file" || return 0
  if ! claim_read_fields "$CLAIM" || [ "$CLAIM_NUMBER" != "$number" ]; then
    rm -f "$file" "$HALT"
    if halt_record_read "$HALT_RECORD" && [ "$HALT_REC_PHASE" = "$number" ]; then
      rm -f "$HALT_RECORD"
    fi
    log "launch-fault: issue $number no longer holds a claim; its halt and record are dropped"
    return 0
  fi
  claim_renew_now
  case "$next" in ''|*[!0-9]*) return 0 ;; esac
  [ "$(launchfault_now)" -ge "$next" ] || return 0
  rm -f "$HALT"
  log "launch-fault: retrying issue $number after attempt $attempts"
}

# The cause of a refused issue branch cut, in the words of the #215 notice.
launchfault_branch_reason() {   # <gitsync error>
  printf 'Argus could not put it on its own branch, so nothing ran on the base branch. Cause: %s' \
    "${1:-see phase-branch.json in the driver run folder}"
}

# The state and the cause of a failed issue branch cut, as `<state><TAB><reason>`.
# A refusal such as a dirty checkout carries no `state` key, so a blocked repo
# reads as BLOCKED with the cut's own summary, and a cut that wrote no result
# says so. The halt then names what was seen, not `unknown` (belief 4).
launchfault_branch_fields() {   # <phase-branch.json>
  "$PYTHON" -P -c 'import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        out = json.load(handle)
except (OSError, ValueError):
    out = None
if not isinstance(out, dict):
    print("NO_RESULT\tthe branch cut wrote no result")
    raise SystemExit
repos = [r for r in out.get("repos") or [] if isinstance(r, dict)]
state = out.get("state") or ("BLOCKED" if any(not r.get("ok") for r in repos) else "")
reason = " ".join(str(out.get("error") or out.get("summary") or "").split())
print(state + "\t" + reason)
' "$1"
}

# Save an issue run's edits before a stop path exits, so the next branch cut
# finds a clean checkout and recovery needs no hand edit (#288). The checkpoint
# commits and pushes them on the run's own issue branch only; another branch, or
# a claim this machine does not hold, is left alone. A failure halts the line
# with STOP_SAVE_STATE and STOP_SAVE_REASON and returns 1.
issue_stop_save() {   # <issue>
  local out="$RUN_DIR/stop-save-$1.json" fields
  STOP_SAVE_STATE="" STOP_SAVE_REASON=""
  [ "${work_kind:-phase}" = issue ] || return 0
  # The run's edits are in its worktree, when it has one.
  local checkout branch
  checkout="$(phase_worktree_path "$1")"
  if branch="$(lockfree ${CMD_GIT:-git} -C "$checkout" rev-parse --abbrev-ref HEAD 2>/dev/null)"; then
    case "$branch" in
      "issue/$1-"*) ;;
      *) return 0 ;;
    esac
    run_file_write "$out" without_stderr "$PYTHON" "$ARGUS/gitsync/main.py" "${ARGUS_CONFIG_ARGS[@]}" --root "$checkout" \
      --kind issue --mode checkpoint --phase "$1" && return 0
    fields="$(launchfault_branch_fields "$out")"
  else
    fields=$'BRANCH_UNREADABLE\t'"git rev-parse could not read the branch in $checkout"
  fi
  STOP_SAVE_STATE="${fields%%$'\t'*}"
  STOP_SAVE_REASON="the run's edits are not saved on its branch: ${fields#*$'\t'}"
  run_file_write "$HALT" printf 'stop-save: issue %s state=%s at %s\n' "$1" "$STOP_SAVE_STATE" "$(ts)"
  log "stop-save: issue $1 state=$STOP_SAVE_STATE; $STOP_SAVE_REASON (see $out)"
  return 1
}
