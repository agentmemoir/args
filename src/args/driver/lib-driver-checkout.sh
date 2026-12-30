#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# One checkout, one driver. Two driver configs that name the same repository root
# must not change its working tree at the same time (issue 199).
#
# The lock is an exclusive flock on args-driver-checkout.lock in the repository's
# git common directory, so every worktree of one repository shares it. The phase
# process takes it when it starts, on descriptor 8, and holds it until it exits.
# The kernel releases a flock when its last descriptor closes, so a crash cannot
# leave a stale lock behind. The file's text names the holding config's basename
# for the refusal line; the lock itself, not the text, decides. A lock file is
# never replaced, removed or written through: a symbolic link at a lock name stops
# the work, so two processes never hold two different files for one lock. The one
# exception is a v0.1.0 lock name, which lib-driver-legacy.sh turns into a link.
#
# The tick does not keep the lock. It probes it in a subshell and lets go at once,
# so a tick that refuses holds nothing. The phase takes the lock inside its own
# process: the tmux server forks each phase window, so a descriptor the tick
# opened would never reach the phase.
#
# Descriptor 8 is new. Descriptor 9 is the driver lock, and descriptor 3 is cron's
# flock. A tmux server that inherits an open lock descriptor keeps the lock for as
# long as the server lives (#224, #234). The tick's own tmux calls never run while
# this descriptor is open, and a phase only uses tmux after it has taken the lock.

# shellcheck disable=SC1091
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib-driver-lockfree.sh"

# The lock file in the checkout's git common directory. Fails when REPO is not a
# git checkout, so there is no shared checkout to guard.
driver_checkout_lock() {
  local common
  common="$(lockfree ${CMD_GIT:-git} -C "$REPO" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || return 1
  [ -n "$common" ] || return 1
  printf '%s/args-driver-checkout.lock\n' "$common"
}

# Try an exclusive lock on an open descriptor. Returns 0 when it is won. The caller
# must hold the descriptor open, or the lock is released when this returns. Python
# takes it, not flock(1), because macOS has no flock command. -I keeps the working
# directory, which is the checkout, off the import path. The driver lock and the
# checkout lock both use this.
driver_flock() {   # <descriptor>
  "$PYTHON" -I -c 'import fcntl, sys; fcntl.flock(int(sys.argv[1]), fcntl.LOCK_EX | fcntl.LOCK_NB)' "$1" 2>/dev/null
}

# True when the open descriptor is a regular file. A named pipe or a device is not.
driver_fd_is_regular() {   # <descriptor>
  "${PYTHON:-python3}" -I -c 'import os, stat, sys
raise SystemExit(0 if stat.S_ISREG(os.fstat(int(sys.argv[1])).st_mode) else 1)' "$1" 2>/dev/null
}

# True when the descriptor holds the file that its name names now: device and
# inode, not text, so a fresh file at the name is seen even when it is empty. A
# link at the name never matches. A lock won on a file the name has left keeps no
# one out, so the caller does not go on.
driver_lock_fd_holds_the_name() {   # <descriptor> <file>
  "${PYTHON:-python3}" -I -c 'import os, sys
held = os.fstat(int(sys.argv[1]))
named = os.lstat(sys.argv[2])
raise SystemExit(0 if (held.st_dev, held.st_ino) == (named.st_dev, named.st_ino) else 1)' \
    "$1" "$2" 2>/dev/null
}

# The error line for a symbolic link at a lock name. <shown> names the lock by its
# folder, so no host path reaches a log.
driver_lock_link_line() {   # <shown>
  printf 'args: lock file %s is a symbolic link; remove it and run again\n' "$1"
}

# True, after the error line, when the lock name <file> is a symbolic link. One
# Needs You notice goes out for it, and the next only after the link was gone. A
# send that failed is tried again.
driver_lock_linked() {   # <file> <shown>
  local sent="$RUN_DIR/log-last-notice-${1##*/}"
  [ -L "$1" ] || { [ ! -e "$sent" ] || rm -f "$sent"; return 1; }
  log_print "$(driver_lock_link_line "$2")"
  [ -f "$sent" ] && return 0
  notify "Needs You. Lock file $2 is a symbolic link, so Args starts no work. Action: remove the link."
  [ "${NOTIFY_DEAD:-0}" = 1 ] || run_file_write "$sent" date
  return 0
}

# The error line for a lock name that is neither a link nor a regular file, such as
# a named pipe. <shown> names the lock as driver_lock_link_line does.
driver_lock_nonregular_line() {   # <shown>
  printf 'args: lock file %s is not a regular file; remove it and run again\n' "$1"
}

# True, after the error line, when the lock name <file> is neither a link nor a regular
# file: a named pipe, a folder, or another entry. One Needs You notice goes out for it, as
# for a link, and the next only after the name is fixed.
driver_lock_nonregular() {   # <file> <shown>
  local sent="$RUN_DIR/log-last-notice-${1##*/}"
  { [ -e "$1" ] && [ ! -L "$1" ] && [ ! -f "$1" ]; } || { [ ! -e "$sent" ] || rm -f "$sent"; return 1; }
  log_print "$(driver_lock_nonregular_line "$2")"
  [ -f "$sent" ] && return 0
  notify "Needs You. Lock file $2 is not a regular file, so Args starts no work. Action: remove it."
  [ "${NOTIFY_DEAD:-0}" = 1 ] || run_file_write "$sent" date
  return 0
}

# The same for the driver lock.
driver_lock_is_link() {
  driver_lock_linked "$LOCK" "args-driver.lock in the run-state folder"
}

# Open the driver lock file on descriptor 9, read and write. A write-only open of a
# named pipe waits for a reader, so the open is never write-only, and the text is never
# written. A name that is not a regular file is refused with a message, as the Python
# lock opens refuse it.
driver_lock_open() {
  # A folder fails this open with bash's own error line, which names the host path, so
  # that error is dropped and the refusal line below is printed instead.
  if { exec 9<>"$LOCK"; } 2>/dev/null && driver_fd_is_regular 9; then
    return 0
  fi
  exec 9>&- || true
  log_print "$(driver_lock_nonregular_line "args-driver.lock in the run-state folder")"
  return 1
}

# Returns 0 when another driver holds the checkout lock. The probe takes the lock
# inside a subshell and drops it on exit. A checkout with no lock file path is not
# held. A link at the lock name is not opened, and the checkout counts as held.
driver_checkout_held() {
  local lock
  lock="$(driver_checkout_lock)" || return 1
  ! driver_legacy_checkout_blocker "$lock" >/dev/null || return 0
  [ ! -L "$lock" ] || return 0
  if ( exec 8<>"$lock" && driver_fd_is_regular 8 && driver_flock 8 && driver_lock_fd_holds_the_name 8 "$lock" ) 2>/dev/null; then
    return 1
  fi
  return 0
}

# The lock's first line, read through a descriptor that cannot follow the name.
# A symbolic link at the name exits 3 and is never read. Another name that is not a
# regular file exits 4, and a named pipe is never waited on. A name with no readable
# regular file prints nothing and exits 0.
driver_checkout_holder() {   # <lock>
  "${PYTHON:-python3}" -I -c 'import errno, os, stat, sys
try:
    descriptor = os.open(sys.argv[1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
except OSError as exc:
    raise SystemExit(3 if exc.errno == errno.ELOOP else 0) from None
if not stat.S_ISREG(os.fstat(descriptor).st_mode):
    os.close(descriptor)
    raise SystemExit(4)
try:
    with os.fdopen(descriptor, "rb") as handle:
        sys.stdout.buffer.write(handle.readline())
except OSError:
    raise SystemExit(0) from None' "$1" 2>/dev/null
}

# The one refusal line. It names the holding config by basename only, so no host
# path reaches a log, a notice, or a check report. The holder line comes from a
# descriptor that cannot follow the name, so a symbolic link at the lock name is
# never read through: it gets the line that says to remove it.
driver_checkout_refusal() {
  local lock old holder="" rc=0 shown="args-driver-checkout.lock in the git directory"
  if lock="$(driver_checkout_lock)"; then
    # A v0.1.0 lock that keeps the run out names the holder instead.
    ! old="$(driver_legacy_checkout_blocker "$lock")" || { lock="$old"; shown="$DRIVER_LEGACY_CHECKOUT_SHOWN"; }
    holder="$(driver_checkout_holder "$lock")" || rc=$?
    # 3 says the name is a link and 4 that it is not a regular file. Any other failed
    # read names no holder.
    if [ "$rc" = 3 ]; then
      driver_lock_link_line "$shown"
      return 0
    fi
    if [ "$rc" = 4 ]; then
      driver_lock_nonregular_line "$shown"
      return 0
    fi
    holder="$(printf '%s' "$holder" | tr -cd 'A-Za-z0-9._-')"
  fi
  printf 'args: checkout is in use by driver config %s; give each driver its own checkout\n' \
    "${holder:-another config}"
}

# Phase process: take the lock for the whole run. Returns 1 when another driver
# holds it or the name is a link, and the caller stops before any work. Writes
# this config's basename into the lock file, through the locked descriptor, so a
# refused driver can name it.
driver_checkout_take() {
  local lock
  lock="$(driver_checkout_lock)" || return 0
  driver_legacy_checkout_retire "$lock" || return 1
  [ ! -L "$lock" ] || return 1
  { exec 8<>"$lock"; } 2>/dev/null || return 1
  driver_fd_is_regular 8 || return 1
  driver_flock 8 || return 1
  driver_lock_fd_holds_the_name 8 "$lock" || return 1
  "$PYTHON" -I -c 'import os, sys
os.ftruncate(8, 0)
os.pwrite(8, os.fsencode(sys.argv[1]) + b"\n", 0)' "$(basename "${ARGS_CONFIG_FILE:-config}")"
}

# Readiness report (`--check`): print the refusal line when another driver holds
# the checkout. Reports only, and never changes the check's exit status.
driver_checkout_report() {
  if driver_checkout_held; then
    driver_checkout_refusal
  else
    echo "checkout lock: free"
  fi
}
