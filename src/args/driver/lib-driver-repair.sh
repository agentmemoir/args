#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# CI repair rounds for pull requests that wait on review.
#
# Each tick, before new work, gitsync/repair_cli.py reads the checks of every
# awaiting-review pull request and decides. A "repair" decision starts one run of
# `repair.pipeline` in the phase window, so one active run stays the rule. The
# run works in its own temporary git worktree on the pull request's branch: the
# main checkout never moves. The session pushes the agent's commit to that
# branch only (never force) and removes the worktree when it ends. A worktree
# that a crash left behind is removed on the next tick. Which folder a round uses,
# and when one is kept, is in lib-driver-repair-keep.sh. The reads, worktree
# step, launch and refusal steps, tick, and session are in the other
# lib-driver-repair-*.sh files.

# shellcheck disable=SC1091
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib-driver-lockfree.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-run-file.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-worktree.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-repair-keep.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-repair-reads.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-repair-worktree.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-repair-launch.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-repair-tick.sh"
. "${BASH_SOURCE[0]%/*}/lib-driver-repair-session.sh"
