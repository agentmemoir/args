#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# The repair reads: the open pull requests of issue work, the remote and its
# branch heads, and the owner check for an item's pull request.
#
# Sourced by lib-driver-repair.sh; not executable on its own.

# shellcheck disable=SC1091
. "${BASH_SOURCE[0]%/*}/lib-driver-lockfree.sh"

# The open pull requests of `issues` work, in the pending-review shape. Only
# branches that an issue run folder records are read (gitsync/repair_cli.py).
# "held" lists the issues whose read failed and that still have attempts left: the
# tick holds new work while it is not empty. "notices" holds one {key, text} Needs
# You notice for each issue whose third attempt failed, until the count clears
# (gitsync/repair_cli.py).
issue_review_snapshot() {
  "$PYTHON" -P - "$ARGS" "$REPO" "${ARGS_CONFIG_ARGS[@]}" <<'PY'
import json
import sys
import time

sys.path.insert(0, sys.argv[1])
import _bootstrap
from args import conventions
from args.gitsync.repair_cli import issue_pull_requests

conventions.configure_from_cli(sys.argv[3:])
held, notices = [], []
rows = issue_pull_requests(sys.argv[2], held, notices, now=time.time())
print(json.dumps({"awaiting_review": rows, "held": held, "notices": notices}))
PY
}

# The remote this checkout fetches from and pushes to, chosen as default_remote in
# gitsync/git.py chooses it: the checked-out branch's upstream remote, then origin,
# then the only remote. Empty when several remotes give no answer.
repair_remote() {
  local up names count
  if up="$(lockfree "$CMD_GIT" -C "$1" rev-parse -q --abbrev-ref --symbolic-full-name '@{upstream}' 2>/dev/null)"; then
    printf '%s\n' "${up%%/*}"; return 0
  fi
  names="$(lockfree "$CMD_GIT" -C "$1" remote 2>/dev/null || true)"
  if printf '%s\n' "$names" | grep -qx origin; then printf 'origin\n'; return 0; fi
  count="$(printf '%s\n' "$names" | grep -c . || true)"
  if [ "$count" = 1 ]; then printf '%s\n' "$names"; fi
  return 0
}

# Whether the remote has this commit as one of its branch heads. The remote answers,
# not the local tracking refs, so a clone whose fetch refspec leaves them behind does
# not see a pushed commit as unpushed. No answer counts as not pushed, so the work is kept.
repair_pushed() {
  remote_git -C "$1" ls-remote "$(repair_remote "$1")" 2>/dev/null \
    | S="$2" awk 'index($2, "refs/heads/") == 1 && $1 == ENVIRON["S"] { found = 1 } END { exit !found }'
}

# The head commit of one branch, as the remote reports it. Empty when it cannot answer.
repair_remote_head() {
  remote_git -C "$REPO" ls-remote "$(repair_remote "$REPO")" "refs/heads/$1" 2>/dev/null \
    | R="refs/heads/$1" awk '$2 == ENVIRON["R"] { print $1; exit }'
}

# Whether this machine may write to an item's pull request (gitsync/pr_owner.py).
# $1 is phase:<number> or issue:<number>. REPAIR_REFUSED names why not, and a
# check that cannot run refuses.
repair_owned() {
  REPAIR_REFUSED="$("$PYTHON" "$ARGS/gitsync/pr_owner.py" "${ARGS_CONFIG_ARGS[@]}" --root "$REPO" \
    --machine-id "$PHASE_MACHINE_ID" "--${1%%:*}" "${1#*:}" </dev/null 2>/dev/null)" && return 0
  [ -n "$REPAIR_REFUSED" ] || REPAIR_REFUSED="the owner check could not run"
  return 1
}
