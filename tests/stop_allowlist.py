# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The driver stop allowlist: file, rule, owner function, stop line.

Rows come from the test module's scanner, one per stop, keyed by owner function.
"""

STOP_ALLOWLIST = r"""
    driver/lib-driver-abandon.sh	return_nonzero	fn:abandon_board_reason|case "${DRIVER_STUB_BOARD_FENCE:-}" in fail) return 1 ;; esac#1
    driver/lib-driver-abandon.sh	return_nonzero	fn:abandon_board_reason|--repo-root "$REPO" --phase "$1" --machine-id "$PHASE_MACHINE_ID")" || return 1#1
    driver/lib-driver-abandon.sh	return_nonzero	fn:abandon_park_reserve|--repo-root "$REPO" --phase "$1" --machine-id "$PHASE_MACHINE_ID" --status running)" || return 1#1
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 2#1
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 2 ;;#1
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 2 ;;#2
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|driver_lock_take || { printf 'args abandon: another driver instance holds the lock; try again\n' >&2; exit 1; }#1
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1#1
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|driver_orphan_check || { printf 'args abandon: a phase run is alive with no window (orphaned); not abandoning\n' >&2; exit 1; }#1
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1#2
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1#3
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1#4
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1 ;;#1
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1 ;;#2
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1 ;;#3
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1#5
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1#6
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1#7
    driver/lib-driver-abandon.sh	exit_nonzero	fn:abandon_cmd|exit 1#8
    driver/lib-driver-check.sh	return_nonzero	fn:check|return 1#1
    driver/lib-driver-check.sh	return_nonzero	fn:check|return 1#2
    driver/lib-driver-check.sh	return_nonzero	fn:check|[ "$prerun_rc" -eq 0 ] || return 1#1
    driver/lib-driver-config.sh	return_nonzero	fn:phases_dir_is_local|*) return 1 ;;#1
    driver/lib-driver-config.sh	return_nonzero	fn:resolve_python|[ -n "$candidate" ] && [ -x "$candidate" ] || return 1#1
    driver/lib-driver-config.sh	return_nonzero	fn:load_config|if ! out="$(run_config "$@")"; then return 2; fi#1
    driver/lib-driver-config.sh	return_nonzero	fn:work_preflight|return 1#1
    driver/lib-driver-config.sh	return_nonzero	fn:work_preflight|return 1#2
    driver/lib-driver-config.sh	return_nonzero	fn:work_preflight|return 1#3
    driver/lib-driver-config.sh	return_nonzero	fn:work_preflight|return 1#4
    driver/lib-driver-config.sh	return_nonzero	fn:work_preflight|return 1#5
    driver/lib-driver-config.sh	return_nonzero	fn:work_preflight|return 1#6
    driver/lib-driver-config.sh	return_nonzero	fn:work_preflight|return 1#7
    driver/lib-driver-config.sh	return_nonzero	fn:work_preflight|glide_fits_layout || return 1#1
    driver/lib-driver-config.sh	exit_nonzero	fn:args_init|*) printf 'args: unknown driver %s; known drivers: phase, issues\n' "$DRIVER" >&2; exit 2 ;;#1
    driver/lib-driver-config.sh	exit_nonzero	fn:args_init|exit 3#1
    driver/lib-driver-drive.sh	return_nonzero	fn:driver_lock_take|driver_flock 9 || { log "another driver instance holds the lock; skip"; return 1; }#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_lock_linked|[ -L "$1" ] || { [ ! -e "$sent" ] || rm -f "$sent"; return 1; }#1
    driver/lib-driver-drive.sh	exit_nonzero	fn:driver_lock_take|! driver_lock_is_link || exit 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:driver_lock_take|return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:driver_lock_wait|return 1#1
    driver/lib-driver-drive.sh	halt_marker	fn:driver_orphan_check|[ -f "$HALT" ] || run_file_write "$HALT" printf 'orphaned run pid %s at %s\n' "$opid" "$(ts)"#1
    driver/lib-driver-drive.sh	return_nonzero	fn:driver_orphan_check|return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:_drive|driver_lock_take || return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:_drive|! driver_lock_linked "$RUN_DIR/cron.lock" "cron.lock in the run-state folder" || return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:_drive|! driver_lock_linked "$(driver_checkout_lock)" "args-driver-checkout.lock in the git directory" || return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:_drive|reconcile_pending_reviews || return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:_drive|return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:_drive|2) return 1 ;;#1
    driver/lib-driver-drive.sh	drive_rc_nonzero	fn:_drive_cut_branch|tidy_published_checkout "$number" || { _DRIVE_RC=1; return 0; }#1
    driver/lib-driver-drive.sh	drive_rc_nonzero	fn:_drive_cut_branch|_DRIVE_RC=1#1
    driver/lib-driver-drive.sh	drive_rc_nonzero	fn:_drive_cut_branch|_DRIVE_RC=1#2
    driver/lib-driver-drive.sh	drive_rc_nonzero	fn:_drive_cut_branch|_DRIVE_RC=1#3
    driver/lib-driver-control.sh	halt_marker	fn:stop|run_file_write "$HALT" printf 'stopped by operator at %s\n' "$(ts)"#1
    driver/lib-driver-control.sh	return_nonzero	fn:release|return 1#1
    driver/lib-driver-control.sh	return_nonzero	fn:release|return 1#2
    driver/lib-driver-control.sh	return_nonzero	fn:release|return 1#3
    driver/lib-driver-control.sh	return_nonzero	fn:release|return 1#4
    driver/lib-driver-dryrun.sh	drive_rc_zero_refusal	fn:_drive_dry_run|{ _DRIVE_RC=0; return 0; }#1
    driver/lib-driver-dryrun.sh	drive_rc_zero_refusal	fn:_drive_dry_run|{ _DRIVE_RC=0; return 0; }#2
    driver/lib-driver-dryrun.sh	drive_rc_zero_refusal	fn:_drive_dry_run|{ _DRIVE_RC=0; return 0; }#3
    driver/lib-driver-dryrun.sh	drive_rc_zero_refusal	fn:_drive_dry_run|{ _DRIVE_RC=0; return 0; }#4
    driver/lib-driver-fence.sh	return_nonzero	fn:resume_fence_renew|reserve|fail) return 1 ;;#1
    driver/lib-driver-fence.sh	return_nonzero	fn:resume_fence_renew|return 1#1
    driver/lib-driver-fence.sh	return_nonzero	fn:resume_fence_reserve|return 1 ;;#1
    driver/lib-driver-fence.sh	return_nonzero	fn:resume_fence_reserve|return 1#1
    driver/lib-driver-fence.sh	return_nonzero	fn:resume_fence_reserve|return 1#2
    driver/lib-driver-fence.sh	return_nonzero	fn:board_assert_owner_bounded|return 124#1
    driver/lib-driver-fence.sh	return_nonzero	fn:board_assert_owner|[ -n "$reservation_id" ] && [ -n "$generation" ] || return 1#1
    driver/lib-driver-fence.sh	return_nonzero	fn:board_assert_owner|[[ $phase =~ ^[0-9]+$ ]] || return 1#1
    driver/lib-driver-fence.sh	return_nonzero	fn:board_assert_owner|fail) return 1 ;;#1
    driver/lib-driver-group.sh	return_nonzero	fn:group_take_declared|return 1#1
    driver/lib-driver-halt-record.sh	return_nonzero	fn:clear_halt_cmd|! driver_lock_is_link || return 1#1
    driver/lib-driver-halt-record.sh	return_nonzero	fn:clear_halt_cmd|driver_lock_wait || { printf 'args: another driver instance holds the lock; try again\n' >&2; return 1; }#1
    driver/lib-driver-halt-record.sh	return_nonzero	fn:halt_record_read|)" || return 1#1
    driver/lib-driver-halt-record.sh	resume_refuse	fn:resume_refuse|resume_refuse() { # <phase> <reason>#1
    driver/lib-driver-halt-record.sh	halt_marker	fn:resume_refuse|run_file_write "$HALT" printf 'resume refused: %s\n' "$reason"#1
    driver/lib-driver-halt-record.sh	return_nonzero	fn:resume_gate_reason|return 1#1
    driver/lib-driver-halt-record.sh	return_nonzero	fn:resume_gate_reason|return 1#2
    driver/lib-driver-halt-record.sh	return_nonzero	fn:resume_gate_reason|return 1#3
    driver/lib-driver-issues.sh	return_nonzero	fn:issue_preflight|return 1#1
    driver/lib-driver-issues.sh	return_nonzero	fn:issue_preflight|return 1#2
    driver/lib-driver-issues.sh	return_nonzero	fn:issue_preflight|return 1#3
    driver/lib-driver-issues.sh	return_nonzero	fn:issue_preflight|return 1#4
    driver/lib-driver-job.sh	return_nonzero	fn:glide_run_once|[ "$hooks_rc" -eq 0 ] || return 1#1
    driver/lib-driver-launch.sh	drive_rc_nonzero	fn:_drive_launch||| { notify "${work_kind:-phase} $number failed to create tmux session '$SESSION'"; { _DRIVE_RC=1; return 0; }; }#1
    driver/lib-driver-launch.sh	drive_rc_nonzero	fn:_drive_launch||| { notify "${work_kind:-phase} $number failed to launch in tmux"; { _DRIVE_RC=1; return 0; }; }#1
    driver/lib-driver-launchfault.sh	halt_marker	fn:launchfault_halt|run_file_write "$HALT" printf '%s issue %s attempt %s rc=%s state=%s at %s\n' "$LAUNCHFAULT_PREFIX" \#1
    driver/lib-driver-log.sh	return_nonzero	fn:cap_last_byte|printf -v byte '%d' "'$last" || return 1#1
    driver/lib-driver-maintenance.sh	return_nonzero	fn:reconcile_pending_reviews|tidy_published_checkout || return 1#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume_group|return 1#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume_branch|return 1 ;;#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume_branch|return 1#1
    driver/lib-driver-resume.sh	resume_refuse	fn:_drive_resume|resume_refuse "$target" "no phase file found for phase $number"#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|[ "$RESUME_LAUNCH_FAULT" = 0 ] || return 1#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#1
    driver/lib-driver-resume.sh	resume_refuse	fn:_drive_resume|resume_refuse "$target" "the halt record $HALT_RECORD is missing or malformed"#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#2
    driver/lib-driver-resume.sh	resume_refuse	fn:_drive_resume|resume_refuse "$target" "$PREFLIGHT_REASON"#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#3
    driver/lib-driver-resume.sh	resume_refuse	fn:_drive_resume|resume_refuse "$target" "$RESUME_REFUSAL"#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#4
    driver/lib-driver-resume.sh	resume_refuse	fn:_drive_resume|resume_refuse "$target" "$RESUME_REFUSAL"#2
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#5
    driver/lib-driver-resume.sh	resume_refuse	fn:_drive_resume|resume_refuse "$target" "the claim fence was refused for phase $number; no launch (see the driver log)"#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#6
    driver/lib-driver-resume.sh	resume_refuse	fn:_drive_resume|resume_refuse "$target" "the launch failed; see $RUN_DIR/driver.log"#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#7
    driver/lib-driver-resume.sh	resume_refuse	fn:_drive_resume|resume_refuse "$target" "$RESUME_REFUSAL"#3
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#8
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|return 1#9
    driver/lib-driver-resume.sh	return_nonzero	fn:issue_leftover_release|*) return 2 ;;#1
    driver/lib-driver-resume.sh	return_nonzero	fn:issue_leftover_release|return 1#1
    driver/lib-driver-resume.sh	return_nonzero	fn:issue_leftover_release|1) return 1 ;;#1
    driver/lib-driver-resume.sh	return_nonzero	fn:issue_resume_gate|return 1#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume|issue_resume_gate "$number" || return 1#1
    driver/lib-driver-resume.sh	exit_nonzero	fn:resume_cmd|exit 2 ;;#1
    driver/lib-driver-resume.sh	exit_nonzero	fn:resume_cmd|driver_lock_take || { printf 'args: another driver instance holds the lock; try again\n' >&2; exit 1; }#1
    driver/lib-driver-resume.sh	exit_nonzero	fn:resume_cmd|exit 1#1
    driver/lib-driver-resume.sh	exit_nonzero	fn:resume_cmd|driver_orphan_check || { printf 'args: a phase run is alive with no window (orphaned); the line is halted\n' >&2; exit 1; }#1
    driver/lib-driver-resume.sh	exit_nonzero	fn:resume_cmd|exit 1#2
    driver/lib-driver-resume.sh	exit_nonzero	fn:resume_cmd|exit 1#3
    driver/lib-driver-run.sh	return_nonzero	fn:record_claim|return 1#1
    driver/lib-driver-run.sh	return_nonzero	fn:record_claim|return 1#2
    driver/lib-driver-run.sh	return_nonzero	fn:claim_read_fields|[ -s "$1" ] || return 1#1
    driver/lib-driver-run.sh	return_nonzero	fn:claim_read_fields|IFS= read -r line <"$1" || return 1#1
    driver/lib-driver-run.sh	halt_marker	fn:on_stop|run_file_write "$HALT" printf '%s %s stopped by signal (rc=%s) at %s\n' \#1
    driver/lib-driver-run-session.sh	return_nonzero	fn:run_session|session_claim_start_running "$number" || return 1#1
    driver/lib-driver-run-session.sh	halt_marker	fn:run_session|run_file_write "$HALT" printf '%s %s rc=%s state=%s at %s\n' \#1
    driver/lib-driver-run-session.sh	return_nonzero	fn:tmux_busy|return 1#1
    driver/lib-driver-select-flow.sh	return_nonzero	fn:_drive_choose_selection|return 1#1
    driver/lib-driver-select-flow.sh	drive_rc_nonzero	fn:_drive_choose_selection|{ _DRIVE_RC=1; return 0; }#1
    driver/lib-driver-select-flow.sh	drive_rc_zero_refusal	fn:_drive_choose_selection|{ _DRIVE_RC=0; return 0; }#1
    driver/lib-driver-select-flow.sh	drive_rc_nonzero	fn:_drive_choose_selection|{ _DRIVE_RC=1; return 0; }#2
    driver/lib-driver-select-flow.sh	drive_rc_nonzero	fn:_drive_choose_selection|{ _DRIVE_RC=1; return 0; }#3
    driver/lib-driver-select-flow.sh	drive_rc_nonzero	fn:_drive_choose_selection|{ _DRIVE_RC=1; return 0; }#4
    driver/lib-driver-select-flow.sh	drive_rc_nonzero	fn:_drive_choose_selection|{ _DRIVE_RC=1; return 0; }#5
    driver/lib-driver-select-flow.sh	drive_rc_zero_refusal	fn:_drive_choose_selection|{ _DRIVE_RC=0; return 0; }#2
    driver/lib-driver-select-flow.sh	drive_rc_zero_refusal	fn:_drive_choose_selection|{ _DRIVE_RC=0; return 0; }#3
    driver/lib-driver-select-flow.sh	drive_rc_nonzero	fn:_drive_choose_selection|{ _DRIVE_RC=1; return 0; }#6
    driver/lib-driver-select-flow.sh	drive_rc_zero_refusal	fn:_drive_choose_selection|{ _DRIVE_RC=0; return 0; }#4
    driver/lib-driver-select-flow.sh	drive_rc_zero_refusal	fn:_drive_choose_selection|{ _DRIVE_RC=0; return 0; }#5
    driver/lib-driver-select-flow.sh	drive_rc_nonzero	fn:_drive_choose_selection|{ _DRIVE_RC=1; return 0; }#7
    driver/lib-driver-select-real.sh	drive_rc_nonzero	fn:_drive_real_selection|{ _DRIVE_RC=1; return 0; }#1
    driver/lib-driver-select-real.sh	drive_rc_nonzero	fn:_drive_real_selection|{ _DRIVE_RC=1; return 0; }#2
    driver/lib-driver-select-real.sh	drive_rc_nonzero	fn:_drive_real_selection|{ _DRIVE_RC=1; return 0; }#3
    driver/lib-driver-select.sh	return_nonzero	fn:tidy_published_checkout|return 1#1
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_ensure|return 1#1
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_ensure|return 1#2
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_ensure|return 1#3
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_ensure|return 1#4
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_ensure|return 1#5
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_ensure|return 1#6
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_ensure|return 1#7
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_ensure|return 1#8
    driver/lib-driver-session-claim.sh	return_nonzero	fn:session_claim_start_running|return 1#1
    driver/lib-driver-worktree.sh	return_nonzero	fn:phase_worktree_open|return 1#1
    driver/lib-driver-worktree.sh	return_nonzero	fn:glide_fits_layout|return 1#1
    driver/lib-driver-worktree.sh	return_nonzero	fn:phase_worktree_session|phase_worktree_open "$1" || return 1#1
    driver/lib-driver-worktree.sh	return_nonzero	fn:phase_worktree_session|return 1#1
    driver/lib-driver-worktree.sh	return_nonzero	fn:phase_worktree_session|return 1#2
    driver/phase-driver.sh	exit_nonzero	fn:<top>|[ "$#" -ge 2 ] && [ -n "$2" ] || { printf 'args: %s needs a value\n' "$1" >&2; exit 2; }#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|exit 3#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|[ "$#" -eq 3 ] || { echo "usage: phase-driver.sh --session <N> <phase-file>" >&2; exit 2; }#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|session_claim_ensure "$2" "$3" || exit 1#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|glide_fits_layout || { printf 'args: %s\n' "$PREFLIGHT_REASON" >&2; exit 1; }#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|[ "$#" -le 1 ] || { echo "usage: phase-driver.sh --resume [NUMBER]" >&2; exit 2; }#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|[ "$#" -ge 2 ] || { echo "usage: phase-driver.sh abandon <NUMBER> [--reason TEXT]" >&2; exit 2; }#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|exit 2#1
    driver/phase-tmux-idle.sh	exit_nonzero	fn:<top>|exit 2#1
    driver/phase-tmux-idle.sh	exit_nonzero	fn:<top>|CONFIG_OUT="$("$PYTHON" "$PKG_DIR/config/cli.py" "$@" --format shell)" || exit 2#1
    driver/phase-tmux.sh	return_nonzero	fn:tmux_phase_window_alive|wid="$(tmux_window_id)" || return 1#1
    driver/phase-tmux.sh	return_nonzero	fn:tmux_phase_window_alive|[ "$dead" = "1" ] && return 1#1
    driver/phase-tmux.sh	return_nonzero	fn:tmux_session_ensure|return 1#1
    driver/phase-tmux.sh	return_nonzero	fn:tmux_session_ensure||| { log "failed to create tmux session '$SESSION'"; return 1; }#1
    driver/phase-tmux.sh	return_nonzero	fn:tmux_phase_window_open|"$TMUX_BIN" new-window -d -t "$SESSION" -n "$TMUX_PHASE_WINDOW" -c "$REPO" "$launch" || return 1#1
    driver/phase-tmux.sh	return_nonzero	fn:tmux_phase_window_open|wid="$(tmux_window_id)" || return 1#1
    driver/phase-tmux.sh	return_nonzero	fn:tmux_phase_window_interrupt|wid="$(tmux_window_id)" || return 1#1
    driver/phase-tmux.sh	return_nonzero	fn:tmux_phase_window_interrupt|"$TMUX_BIN" send-keys -t "$wid" C-c 2>/dev/null || return 1#1
    driver/lib-driver-control.sh	return_nonzero	fn:release|return 1#5
    driver/lib-driver-fence.sh	return_nonzero	fn:record_phase_reservation|case "$phase" in ''|*[!0-9]*) return 1 ;; esac#1
    driver/lib-driver-fence.sh	return_nonzero	fn:record_phase_reservation|case "$generation" in ''|*[!0-9]*) return 1 ;; esac#1
    driver/lib-driver-fence.sh	return_nonzero	fn:record_phase_reservation|[ -n "$reservation_id" ] || return 1#1
    driver/lib-driver-fence.sh	return_nonzero	fn:record_phase_reservation|dir="$(phase_run_dir "$phase" "" 2>/dev/null)" || return 1#1
    driver/lib-driver-fence.sh	return_nonzero	fn:record_phase_reservation|[ -n "$dir" ] || return 1#1
    driver/lib-driver-fence.sh	return_nonzero	fn:record_phase_reservation|mkdir -p "$dir" 2>/dev/null || return 1#1
    driver/lib-driver-fence.sh	return_nonzero	fn:record_phase_reservation|return 1#1
    driver/lib-driver-repair-keep.sh	return_nonzero	fn:repair_worktree_holds|return 1#1
    driver/lib-driver-repair-keep.sh	return_nonzero	fn:repair_worktree_remove|return 1#1
    driver/lib-driver-repair-keep.sh	return_nonzero	fn:repair_worktree_remove|[ -z "$unread" ] || { repair_keep "$wt" "$key" "Args could not read the state of the worktree"; return 1; }#1
    driver/lib-driver-repair-keep.sh	return_nonzero	fn:repair_worktree_remove|[ -n "$tip" ] || { repair_keep "$wt" "$key" "Args could not save the edits in the worktree"; return 1; }#1
    driver/lib-driver-repair-keep.sh	return_nonzero	fn:repair_worktree_remove||| { repair_keep "$wt" "$key" "Args could not save the work in the worktree"; return 1; }#1
    driver/lib-driver-repair-worktree.sh	return_nonzero	fn:repair_worktree_add||| { log "repair $key: could not fetch $branch; the next tick retries"; return 1; }#1
    driver/lib-driver-repair-worktree.sh	return_nonzero	fn:repair_worktree_add||| { log "repair $key: could not add a worktree for $branch; the next tick retries"; return 1; }#1
    driver/lib-driver-repair-worktree.sh	return_nonzero	fn:repair_worktree_add|return 1#1
    driver/lib-driver-repair-launch.sh	return_nonzero	fn:repair_launch||| { repair_refuse "$key" "$head" "the worktree for $branch could not be added"; return 1; }#1
    driver/lib-driver-repair-launch.sh	return_nonzero	fn:repair_launch||| { repair_refuse "$key" "$head" "the tmux session '$SESSION' could not be created"; repair_worktree_remove "$(repair_worktree "$key")"; return 1; }#1
    driver/lib-driver-repair-launch.sh	return_nonzero	fn:repair_launch||| { repair_refuse "$key" "$head" "the tmux window did not open"; repair_worktree_remove "$(repair_worktree "$key")"; return 1; }#1
    driver/lib-driver-repair-session.sh	exit_nonzero	fn:run_repair_session|trap 'rm -f "$PIDFILE"; exit 130' HUP INT TERM#1
    driver/lib-driver-repair-reads.sh	return_nonzero	fn:repair_owned|return 1#1
    driver/lib-driver-repair-launch.sh	return_nonzero	fn:repair_launch||| { repair_refuse "$key" "$head" "glide has no 'run --run-root' flag; update glide"; return 1; }#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|[ "$#" -eq 5 ] || { echo "usage: phase-driver.sh --repair-session <id> <task-file> <branch> <item>" >&2; exit 2; }#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_lock|common="$(lockfree ${CMD_GIT:-git} -C "$REPO" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_lock|[ -n "$common" ] || return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_held|lock="$(driver_checkout_lock)" || return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_held|return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_take|[ ! -L "$lock" ] || return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_take|{ exec 8<>"$lock"; } 2>/dev/null || return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_lock_nonregular|{ [ -e "$1" ] && [ ! -L "$1" ] && [ ! -f "$1" ]; } || { [ ! -e "$sent" ] || rm -f "$sent"; return 1; }#1
    driver/lib-driver-drive.sh	return_nonzero	fn:_drive|! driver_lock_nonregular "$RUN_DIR/cron.lock" "cron.lock in the run-state folder" || return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_take|driver_flock 8 || return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_take|driver_lock_fd_holds_the_name 8 "$lock" || return 1#1
    driver/lib-driver-drive.sh	drive_rc_nonzero	fn:_drive_cut_branch|_DRIVE_RC=1#4
    driver/phase-driver.sh	exit_nonzero	fn:<top>|driver_checkout_take || { driver_checkout_refusal >&2; exit 1; }#1
    driver/lib-driver-control.sh	return_nonzero	fn:release|return 1#6
    driver/lib-driver-control.sh	return_nonzero	fn:release|return 1#7
    driver/lib-driver-control.sh	return_nonzero	fn:release|return 1#8
    driver/lib-driver-launchfault.sh	halt_marker	fn:issue_stop_save|run_file_write "$HALT" printf 'stop-save: issue %s state=%s at %s\n' "$1" "$STOP_SAVE_STATE" "$(ts)"#1
    driver/lib-driver-launchfault.sh	return_nonzero	fn:issue_stop_save|return 1#1
    driver/lib-driver-bash.sh	return_nonzero	fn:require_bash_4_4|return 1#1
    driver/phase-driver.sh	exit_nonzero	fn:<top>|require_bash_4_4 "${BASH_VERSINFO[0]}" "${BASH_VERSINFO[1]}" || exit 1#1
    driver/lib-driver-drive.sh	drive_rc_nonzero	fn:_drive_cut_branch|_DRIVE_RC=1#5
    driver/lib-driver-drive.sh	drive_rc_nonzero	fn:_drive_cut_branch|phase_worktree_open "$number" || { _DRIVE_RC=1; return 0; }#1
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume_branch|return 1#2
    driver/lib-driver-resume.sh	return_nonzero	fn:_drive_resume_branch|return 1#3
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_lock_open|return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_take|driver_fd_is_regular 8 || return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:driver_lock_take|driver_lock_open || return 1#1
    driver/lib-driver-checkout.sh	return_nonzero	fn:driver_checkout_take|driver_legacy_checkout_retire "$lock" || return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:driver_lock_take|driver_legacy_driver_take || return 1#1
    driver/lib-driver-drive.sh	return_nonzero	fn:_drive|! driver_legacy_checkout_bad || return 1#1
    driver/lib-driver-legacy.sh	return_nonzero	fn:driver_legacy_retire|[ "$(readlink "$1")" = "$2" ] || return 3#1
    driver/lib-driver-legacy.sh	return_nonzero	fn:driver_legacy_retire|[ ! -e "$1" ] || [ -f "$1" ] || return 4#1
    driver/lib-driver-legacy.sh	exit_nonzero	fn:driver_legacy_retire|{ exec 7<>"$1"; } 2>/dev/null && driver_fd_is_regular 7 || exit 4#1
    driver/lib-driver-legacy.sh	exit_nonzero	fn:driver_legacy_retire|driver_flock 7 && driver_lock_fd_holds_the_name 7 "$1" || exit 1#1
    driver/lib-driver-legacy.sh	exit_nonzero	fn:driver_legacy_retire|exit 1#1
    driver/lib-driver-legacy.sh	exit_nonzero	fn:driver_legacy_driver_take|3) exit 1 ;;#1
    driver/lib-driver-legacy.sh	return_nonzero	fn:driver_legacy_checkout_blocker|[ "$(readlink "$old")" != "${1##*/}" ] || return 1#1
    driver/lib-driver-legacy.sh	return_nonzero	fn:driver_legacy_checkout_blocker|return 1#1
    driver/lib-driver-legacy.sh	return_nonzero	fn:driver_legacy_checkout_blocker|return 1#2
    driver/lib-driver-legacy.sh	return_nonzero	fn:driver_legacy_checkout_bad|lock="$(driver_checkout_lock)" || return 1#1
    driver/lib-driver-legacy.sh	return_nonzero	fn:driver_legacy_checkout_bad|return 1#1
"""
