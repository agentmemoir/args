#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# The v0.1.0 names that the driver still reads or writes. Every such name is here or
# in legacy.py, so one search finds them.
#
# A v0.1.0 install and Args never work in one checkout, at once or in turns. v0.1.0
# takes a lock by its name, refuses a symbolic link there, and checks after each take
# that the name still holds the locked file. So Args takes the old lock and leaves a
# relative link to its own lock under the old name, in one rename.
#
# Sourced by the libraries that use it; not executable on its own. The lock helpers
# it calls are in lib-driver-checkout.sh.

# The variables of v0.1.0 that still apply when the new name is unset.
ARGS_FENCE_TIMEOUT_S="${ARGS_FENCE_TIMEOUT_S:-${ARGUS_FENCE_TIMEOUT_S:-}}"
ARGS_REMOTE_GIT_TIMEOUT_S="${ARGS_REMOTE_GIT_TIMEOUT_S:-${ARGUS_REMOTE_GIT_TIMEOUT_S:-}}"
ARGS_JOB_RETRIES="${ARGS_JOB_RETRIES:-${ARGUS_JOB_RETRIES:-}}"

# An operator's stage or hook may read a stage variable under its v0.1.0 name, so it
# goes out under both. Args reads only the new names.
driver_legacy_env_pairs() {   # <suffix> <value>
  printf ' ARGS_%s=%q ARGUS_%s=%q' "$1" "$2" "$1" "$2"
}

driver_legacy_stage_run() {   # <config file> <git> <command...>
  local config="$1" git="$2"
  shift 2
  ARGS_CONFIG_FILE="$config" ARGUS_CONFIG_FILE="$config" \
    ARGS_GIT="$git" ARGUS_GIT="$git" "$@"
}

# Retire the v0.1.0 lock <old>: take it, and put a link to <new> at its name while
# it is held. Returns 0 when the link is there, 1 when the old lock is not won or
# the link cannot be made, 3 for a link to anything else, and 4 for a name that is
# not a regular file.
driver_legacy_retire() {   # <old> <new name>
  if [ -L "$1" ]; then
    [ "$(readlink "$1")" = "$2" ] || return 3
    return 0
  fi
  [ ! -e "$1" ] || [ -f "$1" ] || return 4
  (
    { exec 7<>"$1"; } 2>/dev/null && driver_fd_is_regular 7 || exit 4
    driver_flock 7 && driver_lock_fd_holds_the_name 7 "$1" || exit 1
    "${PYTHON:-python3}" -I -c 'import os, sys
temp = f"{sys.argv[1]}.{os.getpid()}"
os.symlink(sys.argv[2], temp)
os.replace(temp, sys.argv[1])' "$1" "$2" 2>/dev/null && exit 0
    printf 'args: no link could be made at the v0.1.0 lock name %s\n' "${1##*/}" >&2
    exit 1
  )
}

# The same for driver.lock beside $LOCK, with the refusal lines and notices that a
# name at $LOCK gets.
driver_legacy_driver_retire() {
  local old="${LOCK%/*}/driver.lock" shown="driver.lock in the run-state folder" rc=0
  driver_legacy_retire "$old" "${LOCK##*/}" || rc=$?
  case "$rc" in
    0) [ ! -e "$RUN_DIR/log-last-notice-driver.lock" ] || rm -f "$RUN_DIR/log-last-notice-driver.lock" ;;
    3) driver_lock_linked "$old" "$shown" || : ;;
    4) driver_lock_nonregular "$old" "$shown" || : ;;
  esac
  return "$rc"
}

# Retire it for a command that takes the driver lock. A lock that is not won or a
# name that is not ours refuses like the lock itself, and a link ends the command.
driver_legacy_driver_take() {
  local old=0
  driver_legacy_driver_retire || old=$?
  case "$old" in
    1) log "another driver instance holds the lock; skip" ;;
    3) exit 1 ;;
  esac
  return "$old"
}

# How a log line names the v0.1.0 checkout lock.
DRIVER_LEGACY_CHECKOUT_SHOWN="argus-driver-checkout.lock in the git directory"

# Retire it for the run that takes the checkout, beside the checkout lock <new>.
driver_legacy_checkout_retire() {   # <new>
  driver_legacy_retire "${1%/*}/argus-driver-checkout.lock" "${1##*/}"
}

# Print that name when it keeps a run out: the old lock is held, or the name is
# neither a regular file nor the link to <new>. The probe opens the old lock read
# only, so it makes and writes nothing.
driver_legacy_checkout_blocker() {   # <new>
  local old="${1%/*}/argus-driver-checkout.lock"
  if [ -L "$old" ]; then
    [ "$(readlink "$old")" != "${1##*/}" ] || return 1
  elif [ ! -e "$old" ]; then
    return 1
  elif [ -f "$old" ] && ( exec 7<"$old" && driver_fd_is_regular 7 && driver_flock 7 ) 2>/dev/null; then
    return 1
  fi
  printf '%s\n' "$old"
}

# True, after the refusal line and its notice, when that name is a link to anything
# else or is not a regular file. The tick asks before it takes a claim.
driver_legacy_checkout_bad() {
  local lock old sent="$RUN_DIR/log-last-notice-argus-driver-checkout.lock"
  lock="$(driver_checkout_lock)" || return 1
  old="${lock%/*}/argus-driver-checkout.lock"
  if [ ! -L "$old" ]; then
    driver_lock_nonregular "$old" "$DRIVER_LEGACY_CHECKOUT_SHOWN"
    return
  fi
  if [ "$(readlink "$old")" = "${lock##*/}" ]; then
    [ ! -e "$sent" ] || rm -f "$sent"
    return 1
  fi
  driver_lock_linked "$old" "$DRIVER_LEGACY_CHECKOUT_SHOWN"
}
