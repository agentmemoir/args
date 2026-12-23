#!/usr/bin/env bash
# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
#
# How the driver shell starts git, hermes and tmux (issue 445).
#
# Sourced by each library that calls one of them; not executable on its own.

# Run a command without the lock descriptors: 9 (the driver lock), 8 (the checkout
# lock) and 3 (cron's flock). A command can leave a child behind, as `git
# maintenance`, a credential cache or a hook does, and a child that inherits one of
# them keeps that lock after the driver is gone.
lockfree() { "$@" 3>&- 8>&- 9>&-; }
