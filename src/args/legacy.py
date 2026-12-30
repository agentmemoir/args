# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The v0.1.0 names that the Python code still reads or writes.

Every such name is here or in driver/lib-driver-legacy.sh, so one search finds them.
"""

# The v0.1.0 command: a crontab line that runs it schedules nothing now.
COMMAND = "argus"
# A v0.1.0 install takes this board fetch lock and no other.
BOARD_FETCH_LOCK = "argus-board-fetch.lock"
# Where a v0.1.0 run made its worktree, and the record in that worktree's git folder.
WORKTREES = ".argus-worktrees"
WORKTREE_RECORD = "argus-phase-worktree.json"
# The default board backup branch is the board branch's name plus this.
BACKUP_SUFFIX = "--argus-backup"
# The marker of a no-change closing comment.
NO_CHANGE_MARKER = "argus-no-change"
