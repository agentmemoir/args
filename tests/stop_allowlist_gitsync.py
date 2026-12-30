# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The gitsync rows of the stop allowlist, in the format of ``stop_allowlist``."""

STOP_ALLOWLIST_GITSYNC = r"""
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#1
    gitsync/fence.py	ok_false	fn:_refusal|"ok": False,#1
    gitsync/fence.py	raise_fenced	fn:phase_fence|raise ReservationFenced(held) from None#1
    gitsync/git.py	raise_config	fn:git|raise ConfigError("git is not on PATH") from exc#1
    gitsync/git.py	raise_config	fn:git|raise ConfigError(f"commands.git cannot run: {exc.strerror}") from exc#1
    gitsync/git.py	raise_config	fn:git|raise ConfigError(f"git {args[0]} wrote output that is not UTF-8") from exc#1
    gitsync/git.py	raise_config	fn:git_read|raise ReadFailed(f"git {command} in {repo} did not read it all: {reason}")#1
    gitsync/git.py	raise_config	fn:_listed_urls|raise ReadFailed(f"{exc} in {repo}") from exc#1
    gitsync/git.py	raise_config	fn:is_git_repo|raise ReadFailed(f"git could not read {path}: {err or f'exit {rc}'}")#1
    gitsync/git.py	raise_config	fn:git_toplevel|raise ReadFailed(f"git rev-parse --show-toplevel failed in {candidate}: {err}")#1
    gitsync/git.py	blocked_call	fn:blocked|def blocked(info: dict[str, Any], reason: str, **extra: Any) -> dict[str, Any]:#1
    gitsync/group_body.py	ok_false	fn:update_group_pull_request|"ok": False,#1
    gitsync/group_publication.py	raise_config	fn:_declared_group|raise ConfigError(#1
    gitsync/group_publication.py	raise_config	fn:_write_publication_receipt|raise ConfigError(f"phase run directory is missing: {run_dir}")#1
    gitsync/group_publication.py	raise_config	fn:_write_publication_receipt|raise ConfigError(#1
    gitsync/group_publication.py	raise_config	fn:_write_publication_receipt|raise ConfigError(#2
    gitsync/group_publication.py	raise_config	fn:_load_phase_reservation|raise ConfigError(f"cannot read phase reservation: {exc}") from exc#1
    gitsync/group_publication.py	blocked_call	fn:_push_one|return blocked({"repo": str(repo)}, why)#1
    gitsync/group_publication.py	blocked_call	fn:_push_one|return blocked(#1
    gitsync/group_review.py	ok_false	fn:mark_group_pull_request_ready|"ok": False,#1
    gitsync/group_review.py	ok_false	fn:mark_group_pull_request_ready|"ok": False,#2
    gitsync/group_review.py	ok_false	fn:_ready_once|"ok": False,#1
    gitsync/issue_modes.py	raise_config	fn:mode_issue_branch|raise ConfigError("branch task filename differs from the frozen issue task")#1
    gitsync/issue_modes.py	raise_config	fn:_owned_issue_branch|raise ConfigError("checked-out branch is not the claimed issue branch")#1
    gitsync/issue_modes.py	ok_false	fn:issue_mode|"ok": False,#1
    gitsync/issue_modes.py	raise_config	fn:_issue_mode|raise ConfigError(#1
    gitsync/issue_modes.py	raise_config	fn:_issue_mode|raise ConfigError("issue branches do not accept phase groups")#1
    gitsync/issue_modes.py	raise_config	fn:_issue_mode|raise ConfigError("--phase is required with issue publish mode")#1
    gitsync/issue_modes.py	raise_config	fn:_issue_mode|raise ConfigError(#2
    gitsync/issue_modes.py	raise_config	fn:_issue_mode|raise ConfigError(#3
    gitsync/issue_modes.py	raise_config	fn:_issue_mode|raise ConfigError(#4
    gitsync/issue_paths.py	raise_config	fn:issue_number|raise ConfigError(str(exc)) from exc#1
    gitsync/issue_paths.py	raise_config	fn:issue_branch|raise ConfigError("issue task filename does not match the issue number")#1
    gitsync/issue_paths.py	raise_config	fn:private_layout|raise ConfigError("issue publication needs a separate private checkout")#1
    gitsync/issue_paths.py	raise_config	fn:private_layout|raise ConfigError(str(exc)) from exc#1
    gitsync/issue_paths.py	raise_config	fn:private_layout|raise ConfigError(#1
    gitsync/issue_paths.py	raise_config	fn:private_layout|raise ConfigError(#2
    gitsync/issue_paths.py	raise_config	fn:private_layout|raise ConfigError("public checkout tracks private issue data")#1
    gitsync/issue_paths.py	raise_config	fn:load_issue_reservation|raise ConfigError("issue reservation file must be inside the current run")#1
    gitsync/issue_paths.py	raise_config	fn:load_issue_reservation|raise ConfigError("reservation does not belong to the current issue")#1
    gitsync/issue_paths.py	raise_config	fn:issue_scope|raise ConfigError("current issue has no valid frozen task snapshot")#1
    gitsync/issue_paths.py	raise_config	fn:issue_scope|raise ConfigError("issue data must be inside the private checkout")#1
    gitsync/issue_runstate.py	blocked_call	fn:fence|return blocked(#1
    gitsync/main.py	raise_config	fn:main|raise ConfigError(#1
    gitsync/main.py	raise_config	fn:main|raise ConfigError("--phase is required with --mode publish")#1
    gitsync/main.py	raise_config	fn:main|raise ConfigError("--phase is required with --mode published")#1
    gitsync/main.py	raise_config	fn:main|raise ConfigError("--phase is required with --mode signals")#1
    gitsync/main.py	raise_config	fn:main|raise ConfigError(#2
    gitsync/main.py	ok_false	fn:main|"ok": False,#1
    gitsync/merge.py	raise_config	fn:conflicts_left|raise ReadFailed(f"git rev-parse MERGE_HEAD failed in {repo}: {err}")#1
    gitsync/merge.py	blocked_call	fn:_merge|return blocked(#1
    gitsync/merge.py	blocked_call	fn:_merge|return blocked(#2
    gitsync/mode_clean.py	ok_false	fn:_clean_refusal|"ok": False,#1
    gitsync/mode_open_pr.py	raise_config	fn:resolve_branch|raise ConfigError(#1
    gitsync/mode_open_pr.py	raise_config	fn:resolve_branch|raise ConfigError(#2
    gitsync/mode_open_pr.py	raise_config	fn:resolve_branch|raise ConfigError(#3
    gitsync/mode_open_pr.py	ok_false	fn:_row|"ok": False,#1
    gitsync/mode_open_pr.py	raise_config	fn:mode_open_pr|raise ConfigError(missing)#1
    gitsync/mode_open_pr.py	raise_config	fn:mode_open_pr|raise ConfigError(refusal)#1
    gitsync/mode_open_pr.py	raise_config	fn:mode_open_pr|raise ConfigError(#1
    gitsync/mode_peek_ci.py	raise_config	fn:_target_from|raise ConfigError(f"--pull-request {text!r} is not a pull request number or URL")#1
    gitsync/mode_peek_ci.py	ok_false	fn:_row|"ok": False,#1
    gitsync/modes.py	ok_false	fn:mode_published|"ok": False,#1
    gitsync/open_pr_base.py	raise_config	fn:resolve_base|raise ConfigError(#1
    gitsync/open_pr_ready.py	raise_config	fn:text_from_file|raise ConfigError(f"{flag} {str(source)!r} does not exist")#1
    gitsync/open_pr_ready.py	raise_config	fn:text_from_file|raise ConfigError(f"{flag} {str(source)!r} is empty")#1
    gitsync/paths.py	blocked_call	fn:assert_group_branch_unique|return blocked(#1
    gitsync/paths.py	blocked_call	fn:assert_phase_branch_unique|return blocked(#1
    gitsync/paths.py	raise_config	fn:_phase_file_parts|raise ConfigError(#1
    gitsync/paths.py	raise_config	fn:_phase_file_parts|raise ConfigError(f"phase file carries no behaviour: {phases_name!r}")#1
    gitsync/paths.py	raise_config	fn:phase_branch_for|raise ConfigError(#1
    gitsync/paths.py	raise_config	fn:group_branch|raise ConfigError(f"not a phase number: {member!r}") from exc#1
    gitsync/paths.py	raise_config	fn:group_branch|raise ConfigError("a group branch needs at least one member")#1
    gitsync/paths.py	raise_config	fn:group_branch|raise ConfigError(#1
    gitsync/pr_signal_reply.py	ok_false	fn:_refused|return {"ok": False, "state": "REFUSED", "reasons": [reason], "events": []}#1
    gitsync/pr_signals.py	ok_false	fn:watch_pull_request|return {"ok": False, "state": "UNAVAILABLE", "reasons": [why], "events": []}#1
    gitsync/pr_signals.py	ok_false	fn:watch_pull_request|return {"ok": False, "state": "UNAVAILABLE", "reasons": [reason], "events": []}#1
    gitsync/pr_signals.py	ok_false	fn:mode_signals|return {"ok": False, "state": "UNAVAILABLE", "reasons": [reason], "events": []}#1
    gitsync/publish.py	blocked_call	fn:_commit_phase_receipt|return blocked(#1
    gitsync/publish_issue.py	raise_config	fn:publish_issue|raise ConfigError("public checkout is not on the current issue branch")#1
    gitsync/run_branch.py	raise_config	fn:off_run_branch|raise ConfigError(why)#1
    gitsync/publish_issue.py	raise_config	fn:publish_issue|raise ConfigError(why or "issue upstream names a different branch")#1
    gitsync/publish_issue.py	raise_config	fn:fence|raise ConfigError("frozen issue task does not belong to the current claim")#1
    gitsync/publish_issue.py	ok_false	fn:fence|ok=False,#1
    gitsync/publish_issue.py	ok_false	fn:fence|return dict(info, ok=False, state="RETRY", summary=synced["summary"])#1
    gitsync/publish_issue.py	ok_false	fn:fence|info, ok=False, state="RETRY", summary=summarize([clean], "publish")#1
    gitsync/publish_issue.py	ok_false	fn:fence|ok=False,#2
    gitsync/publish_issue.py	ok_false	fn:fence|return dict(info, ok=False, state="RETRY", summary=resync["summary"])#1
    gitsync/publish_issue.py	ok_false	fn:fence|return dict(info, ok=False, state="RETRY", summary=synced["summary"])#2
    gitsync/publish_issue.py	ok_false	fn:fence|ok=False,#3
    gitsync/publish_issue.py	ok_false	fn:fence|return dict(info, ok=False, state="FENCED", error=str(exc))#1
    gitsync/publish_issue.py	ok_false	fn:fence|return dict(info, ok=False, state="COORDINATION_UNAVAILABLE", error=str(exc))#1
    gitsync/publish_issue.py	ok_false	fn:_merge_held|ok=False,#1
    gitsync/publish_phase.py	raise_config	fn:publish_phase|raise ConfigError(f"invalid phase number: {phase!r}") from exc#1
    gitsync/publish_phase.py	raise_config	fn:publish_phase|raise ConfigError(f"phase number out of range: {phase}")#1
    gitsync/publish_phase.py	raise_config	fn:publish_phase|raise ConfigError("publication requires phase-scoped run-state commit")#1
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#1
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#2
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#3
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#4
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#5
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#6
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#7
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#8
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#9
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#10
    gitsync/publish_phase.py	ok_false	fn:publish_phase|"ok": False,#11
    gitsync/publish_phase.py	ok_false	fn:publish_phase|outcome or {"ok": False, "mode": "publish", "phase": f"{int(phase):06d}"}#1
    gitsync/runstate.py	blocked_call	fn:_commit_and_push_run_state|return blocked(#1
    gitsync/runstate.py	raise_config	fn:_phase_run_pathspec|raise ConfigError(f"invalid phase number: {phase!r}") from None#1
    gitsync/runstate.py	raise_config	fn:_phase_run_pathspec|raise ConfigError(f"phase number out of range: {number}")#1
    gitsync/runstate.py	raise_config	fn:_phase_run_pathspec|raise ConfigError(#1
    gitsync/runstate.py	raise_config	fn:_phase_run_pathspec|raise ConfigError(#2
    gitsync/runstate.py	raise_config	fn:_phase_run_pathspec|raise ConfigError(#3
    gitsync/runstate.py	blocked_call	fn:commit_leftover_run_state|blocked(#1
    gitsync/runstate.py	ok_false	fn:commit_leftover_run_state|"ok": False,#1
    gitsync/runstate.py	blocked_call	fn:commit_leftover_run_state|blocked(#2
    gitsync/runstate.py	blocked_call	fn:commit_leftover_run_state|blocked(#3
    gitsync/sync.py	blocked_call	fn:resync_integration|blocked_result = blocked(#1
    gitsync/sync.py	blocked_call	fn:sync_all|blocked({"repo": str(path), "mode": mode}, reason)#1
    gitsync/sync.py	ok_false	fn:sync_all|"ok": False,#1
    gitsync/tidy.py	blocked_call	fn:return_to_integration|return blocked(#1
    gitsync/tidy.py	blocked_call	fn:return_to_integration|return blocked(#2
    gitsync/issue_modes.py	blocked_call	fn:_push_issue_branch|return blocked({"repo": str(root)}, f"no remote to push {branch!r} to")#1
    gitsync/issue_modes.py	blocked_call	fn:_push_issue_branch|return blocked({"repo": str(root)}, f"push failed: {err or out}")#1
    gitsync/issue_modes.py	ok_false	fn:mode_issue_checkpoint|"ok": False,#1
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#2
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#3
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#4
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#5
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#6
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#7
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#8
    gitsync/branch.py	blocked_call	fn:ensure_phase_branch|return blocked(#9
    gitsync/branch.py	blocked_call	fn:_ensure_upstream|return blocked(#1
    gitsync/branch.py	blocked_call	fn:_ensure_upstream|return blocked(#2
"""
