#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# The repair round's worktree: the create step. Which folder a round uses, and
# whether it is removed or kept at its end, is in lib-driver-repair-keep.sh.
#
# Sourced by lib-driver-repair.sh; not executable on its own.

# shellcheck disable=SC1091
. "${BASH_SOURCE[0]%/*}/lib-driver-lockfree.sh"

# Create the worktree for one round, detached at the fetched pull request branch.
# A detached HEAD lets the round start even when another checkout has the branch.
# The repair pipeline keeps its run folder under the driver's runs folder, so
# when that folder is inside the checkout the worktree gets a link to its top
# directory. The link must be ignored by Git, or the round does not start.
repair_worktree_add() {
  local key="$1" branch="$2" wt top remote exclude note why
  wt="$(repair_worktree "$key")"
  remote="$(repair_remote "$REPO")"
  remote_git -C "$REPO" fetch --quiet "$remote" \
    "+refs/heads/$branch:refs/remotes/$remote/$branch" >/dev/null 2>&1 \
    || { log "repair $key: could not fetch $branch; the next tick retries"; return 1; }
  lockfree "$CMD_GIT" -C "$REPO" worktree add --quiet --detach "$wt" "$remote/$branch" >/dev/null 2>&1 \
    || { log "repair $key: could not add a worktree for $branch; the next tick retries"; return 1; }
  case "$WF" in
    "$REPO"/*)
      top="${WF#"$REPO"/}"; top="${top%%/*}"
      if [ ! -e "$wt/$top" ]; then
        ln -s "$REPO/$top" "$wt/$top"
        # A rule such as `private/` matches the folder but not a link of that
        # name. When the checkout ignores the folder, the link is ignored too,
        # through the shared info/exclude, which Git never commits.
        why="Git does not ignore '$top' in the checkout, so its link could be committed"
        if ! lockfree "$CMD_GIT" -C "$wt" check-ignore -q "$top" \
            && lockfree "$CMD_GIT" -C "$REPO" check-ignore -q "$top"; then
          # Not --git-path: git resolves a link there, and it would pass for a file.
          exclude="$(lockfree "$CMD_GIT" -C "$REPO" rev-parse --path-format=absolute --git-common-dir)/info/exclude"
          # Written through descriptors that refuse a link at either name, so a
          # link at info or at info/exclude is never followed and nothing is
          # created or written through one.
          if ! note="$(lockfree "$PYTHON" -P - "$ARGS" "$exclude" "$top" <<'PY'
import sys

sys.path.insert(0, sys.argv[1])
import _bootstrap  # noqa: F401 - register the source package
from pathlib import Path

from args.atomic_file import LockRefused, append_inside

try:
    append_inside(Path(sys.argv[2]), f"/{sys.argv[3]}\n")
except LockRefused as exc:
    print(exc)
    raise SystemExit(1) from None
PY
)"; then
            [ -n "$note" ] && why="$note"
          fi
        fi
        if ! lockfree "$CMD_GIT" -C "$wt" check-ignore -q "$top"; then
          notify "Repair $key did not start: $why."
          rm -f "$wt/$top"
          repair_worktree_remove "$wt"
          return 1
        fi
      fi ;;
  esac
}
