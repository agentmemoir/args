#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# The folder of a repair round: which one it uses, and whether it is removed or
# kept at its end. A backup commit records a nested Git repository as a commit ID
# at most, so a worktree that may hold one is kept whole, whatever is in it (issue
# 475). So is a worktree whose state or work cannot be saved. A kept worktree
# stays at its path, because linked worktrees and submodules hold paths into it,
# and it is locked, so that no prune drops its Git directory. A marker beside it in
# the driver state folder says that it is kept.
#
# Sourced by lib-driver-repair.sh; not executable on its own.

# shellcheck disable=SC1091
. "${BASH_SOURCE[0]%/*}/lib-driver-lockfree.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-run-file.sh"

# The marker of a kept worktree. Its name is outside the repair-worktree-* glob.
repair_marker() { printf '%s/repair-kept-%s' "$RUN_DIR" "${1##*/repair-worktree-}"; }  # <worktree>

# The worktree of the pull request's round: the first of repair-worktree-<key>,
# <key>.2, <key>.3 with no marker. A marked name is never used again.
repair_worktree() {  # <key>
  local wt="$RUN_DIR/repair-worktree-$1" n=2
  while [ -e "$(repair_marker "$wt")" ]; do
    wt="$RUN_DIR/repair-worktree-$1.$n"; n=$((n + 1))
  done
  printf '%s' "$wt"
}

# Whether the worktree may hold what a backup commit cannot carry: submodule
# repositories under its git directory, a repository in a folder that Git does not
# ignore, or a submodule folder with content. A failed read counts as yes.
repair_worktree_holds() {  # <worktree>
  local git=(lockfree "$CMD_GIT" -C "$1") modules entry dir out
  modules="$("${git[@]}" rev-parse --absolute-git-dir 2>/dev/null)/modules" || return 0
  [ ! -e "$modules" ] || return 0
  # A failed listing ends in the entry "unread".
  while IFS= read -r -d '' entry; do
    [ "$entry" != unread ] || return 0
    dir="${entry%/.git}"
    "${git[@]}" check-ignore -q -- "./${dir#"$1"/}" 2>/dev/null || return 0
  done < <(find "$1" -mindepth 2 -name .git -prune -print0 2>/dev/null || printf 'unread\0')
  while IFS= read -r -d '' entry; do
    [ "$entry" != unread ] || return 0
    [[ "$entry" == 160000\ * ]] || continue
    dir="$1/${entry#*$'\t'}"
    [ ! -d "$dir" ] || { out="$(ls -A "$dir" 2>&1)" && [ -z "$out" ]; } || return 0
  done < <("${git[@]}" ls-files -z --stage 2>/dev/null || printf 'unread\0')
  return 1
}

# The HEAD that Git has registered for the worktree, which it also has when the
# folder has no .git entry. Empty when there is none.
repair_head() {  # <worktree>
  local line at=""
  while IFS= read -r line; do
    case "$line" in
      "worktree "*) at="${line#worktree }" ;;
      "HEAD "*) [ ! "$at" -ef "$1" ] || printf '%s' "${line#HEAD }" ;;
    esac
  done < <(lockfree "$CMD_GIT" -C "$REPO" worktree list --porcelain 2>/dev/null)
}

# Keep the worktree where it is and delete nothing. The marker makes this happen
# once: one notice, and one backup ref for a commit the remote lacks, because the
# command that removes the folder later drops its detached HEAD.
repair_keep() {  # <worktree> <key> <why>
  local wt="$1" key="$2" why="$3" tip ref saved="" step="git worktree prune"
  tip="$(repair_head "$wt")"
  # An unborn HEAD reads as zeros.
  if [ -n "${tip//0/}" ] && ! repair_pushed "$REPO" "$tip"; then
    ref="refs/argus/repair-backup/$key-$(date +%s)"
    if lockfree "$CMD_GIT" -C "$REPO" update-ref "$ref" "$tip" 2>/dev/null; then
      saved=" Its commit that was not pushed is saved as $ref (commit ${tip:0:12})."
    else
      saved=" Argus could not save a ref for its commit ${tip:0:12}, which was not pushed."
    fi
  fi
  # A prune drops the Git directory of a folder with no .git entry: HEAD, index,
  # reflog and submodule repositories. A lock stops every prune, 'git gc' included.
  # A folder that Git does not record has no HEAD here and nothing to lock.
  lockfree "$CMD_GIT" -C "$REPO" worktree lock --reason "Argus kept it: $why" "$wt" >/dev/null 2>&1 \
    || [ -z "$tip" ] || saved="$saved Git could not lock it, so check 'git worktree list' before you run 'git worktree prune'."
  [ -z "$tip" ] || step="git worktree remove -f -f $wt"
  notify "Repair $key: $why, so Argus kept it at $wt and deleted nothing.$saved Copy what you need from it, commits made in a submodule too. Then delete that folder and run '$step' in $REPO."
  run_file_write "$(repair_marker "$wt")" printf '%s\n' "$why"
}

# Remove one repair worktree. Work that never reached the remote is saved first
# (hard line 2): uncommitted edits become one commit on top of HEAD, and a ref
# under refs/argus/repair-backup/ keeps it. Argus never pushes or deletes that
# ref. A worktree that may hold a nested repository, and one whose state or work
# cannot be saved, is kept instead.
# The second argument is "none" when the round ran no agent: its uncommitted state is
# then the base merge, not repair work, so no edits are saved. Only a commit the
# remote lacks still gets a backup ref.
repair_worktree_remove() {
  local wt="$1" saves="${2:-agent}" key ref tip="" tree warn dirty="" unread=""
  key="${wt##*/repair-worktree-}"; key="${key%%.*}"
  # A folder with no .git entry would answer for the checkout around it.
  [ -e "$wt/.git" ] && tip="$(lockfree "$CMD_GIT" -C "$wt" rev-parse -q --verify HEAD 2>/dev/null)" || unread=1
  # Git can exit 0 and only warn about a folder it could not open, so a warning is a failed read too.
  if [ "$saves" = agent ] && [ -z "$unread" ]; then
    warn="$(lockfree "$CMD_GIT" -C "$wt" status --porcelain --untracked-files=all 2>&1 >/dev/null)" && [ -z "$warn" ] \
      && dirty="$(lockfree "$CMD_GIT" -C "$wt" status --porcelain --untracked-files=all 2>/dev/null)" || unread=1
  fi
  [ -z "$unread" ] || { repair_keep "$wt" "$key" "Argus could not read the state of the worktree"; return 1; }
  if [ "$saves" = agent ] && repair_worktree_holds "$wt"; then
    repair_keep "$wt" "$key" "the worktree may hold a submodule or nested Git repository, which a backup ref cannot carry"
    return 1
  fi
  if [ -n "$dirty" ]; then
    # Plumbing only: no hook runs, and a missing Git identity cannot refuse it.
    tip="$(lockfree "$CMD_GIT" -C "$wt" add -A >/dev/null 2>&1 \
      && tree="$(lockfree "$CMD_GIT" -C "$wt" write-tree)" \
      && lockfree "$CMD_GIT" -C "$wt" -c user.name=argus -c user.email=argus@localhost \
        commit-tree "$tree" -p "$tip" -m "argus: repair $key edits that were not committed")" \
      || tip=""
    [ -n "$tip" ] || { repair_keep "$wt" "$key" "Argus could not save the edits in the worktree"; return 1; }
  fi
  if ! repair_pushed "$wt" "$tip"; then
    ref="refs/argus/repair-backup/$key-$(date +%s)"
    lockfree "$CMD_GIT" -C "$REPO" update-ref "$ref" "$tip" \
      || { repair_keep "$wt" "$key" "Argus could not save the work in the worktree"; return 1; }
    notify "Repair $key: work that was not pushed is saved as $ref (commit ${tip:0:12}). Inspect it with 'git log $ref', and delete the ref when you no longer need it."
  fi
  # The second -f also drops a lock, which would stop the next round at this path.
  # Only this record goes: a prune would also drop the record of every other worktree
  # whose folder is absent, also one that Argus did not make.
  lockfree "$CMD_GIT" -C "$REPO" worktree remove -f -f "$wt" >/dev/null 2>&1 \
    || { rm -rf "$wt"; lockfree "$CMD_GIT" -C "$REPO" worktree remove -f -f "$wt" >/dev/null 2>&1 || true; }
}

# A tick runs this step only while the phase window is free, so no repair session
# is alive and every repair worktree left here is stale, except a kept one.
repair_worktree_prune() {
  local wt
  for wt in "$RUN_DIR"/repair-worktree-*; do
    [ -e "$wt" ] && [ ! -e "$(repair_marker "$wt")" ] || continue
    log "removing a stale repair worktree: $wt"
    repair_worktree_remove "$wt" || true
  done
}
