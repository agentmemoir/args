#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# A repair worktree that must not be deleted (issue 475). A backup commit records a
# nested Git repository as a commit ID at most, so a worktree that may hold one is
# moved aside whole, whatever is in it. So is a worktree whose state or work cannot
# be saved.
#
# Sourced by lib-driver-repair.sh; not executable on its own.

# shellcheck disable=SC1091
. "${BASH_SOURCE[0]%/*}/lib-driver-lockfree.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-run-file.sh"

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

# Whether Git has a worktree registered at this path.
repair_registered() {  # <worktree>
  local line
  while IFS= read -r line; do
    [ ! "${line#worktree }" -ef "$1" ] || return 0
  done < <(lockfree "$CMD_GIT" -C "$REPO" worktree list --porcelain 2>/dev/null)
  return 1
}

# Move a worktree out of the next round's way and delete nothing. When it cannot
# move, it stays, and the same cause sends no second notice on the next tick.
repair_set_aside() {  # <worktree> <key> <why>
  local wt="$1" key="$2" why="$3" dest modules config tip ref saved="" text marker="$RUN_DIR/log-last-repair-kept-$2"
  dest="$RUN_DIR/repair-kept-$key-$(date +%s)"
  # With no .git entry, Git cannot follow the folder to a new path.
  if [ -e "$wt/.git" ] && [ ! -e "$dest" ] && mv "$wt" "$dest" 2>/dev/null; then
    # The exit status also counts other broken worktrees, so the list decides.
    lockfree "$CMD_GIT" -C "$REPO" worktree repair "$dest" >/dev/null 2>&1 || true
    if repair_registered "$dest"; then
      # A submodule's git directory names its work tree by the old path, which the
      # next round takes. Without the name, Git finds it from the folder.
      modules="$(lockfree "$CMD_GIT" -C "$dest" rev-parse --absolute-git-dir 2>/dev/null)/modules"
      while IFS= read -r -d '' config; do
        [ ! -f "${config%/config}/HEAD" ] \
          || lockfree "$CMD_GIT" config --file "$config" --unset-all core.worktree 2>/dev/null || true
      done < <(find "$modules" -name config -type f -print0 2>/dev/null)
      # Removing the worktree drops its detached HEAD, so a commit the remote lacks
      # gets a backup ref. Only here: the move happens once.
      if tip="$(lockfree "$CMD_GIT" -C "$dest" rev-parse -q --verify HEAD 2>/dev/null)" && ! repair_pushed "$dest" "$tip"; then
        ref="refs/argus/repair-backup/$key-$(date +%s)"
        if lockfree "$CMD_GIT" -C "$REPO" update-ref "$ref" "$tip" 2>/dev/null; then
          saved=" Its commit that was not pushed is saved as $ref (commit ${tip:0:12})."
        else
          saved=" Argus could not save a ref for its commit ${tip:0:12}, which was not pushed."
        fi
      fi
      rm -f "$marker"
      notify "Repair $key: $why, so Argus moved the worktree to $dest and deleted nothing.$saved Copy what you need from it, commits made in a submodule too, then run 'git worktree remove --force $dest', which deletes them."
      return 0
    fi
    mv "$dest" "$wt"
  fi
  text="Repair $key: $why, and Argus could not move the worktree aside, so it stays at $wt. Copy what you need from it, delete that folder, then run 'git worktree prune' in $REPO."
  [ "$(cat "$marker" 2>/dev/null)" != "$text" ] || return 0
  notify "$text"
  run_file_write "$marker" printf '%s' "$text"
}
