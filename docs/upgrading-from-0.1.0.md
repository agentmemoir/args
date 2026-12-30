# Upgrading from 0.1.0

Version 0.1.0 was released as `argus`. The command is now `args`, and there is no `argus` alias. The Python package is `args`, and every `ARGUS_*` variable is `ARGS_*`.

## Upgrade

Upgrade while the line is idle: no tick, phase or issue run is live.

1. Comment out the crontab lines that run `argus`.
2. Remove the old command. After `make install`, delete the `argus` link in `BINDIR` (default `~/.local/bin`). After a package install, run `uv tool uninstall argus` or `pip uninstall argus`.
3. Install the new version as the [project README](../README.md#install) describes.
4. Restore the crontab lines with `args` in place of `argus`. In crontab lines, stage scripts and hooks, call `args` and rename `ARGUS_*` variables to `ARGS_*`.
5. Run `args --config FILE --check`. A crontab line that still runs `argus` does not count as a schedule, and the report prints the line to use.

`ARGS_FENCE_TIMEOUT_S`, `ARGS_REMOTE_GIT_TIMEOUT_S` and `ARGS_JOB_RETRIES` still read the old name when the new one is unset. Stage and hook processes get `ARGS_CONFIG_FILE`, `ARGS_GIT`, `ARGS_ISSUES_REPO` and `ARGS_WORK_KIND`, and the same four under the old names. Args itself reads only the new names of these four.

## What Args does with 0.1.0 state

**Locks.** A 0.1.0 install and Args never work in one checkout, at the same time or in turns. Args takes the old lock first and refuses when another process holds it. Then it replaces the old name with a relative symbolic link to its own lock: `driver.lock` points to `args-driver.lock` in the run-state folder, and `argus-driver-checkout.lock` points to `args-driver-checkout.lock` in the Git common directory. 0.1.0 refuses a symbolic link at both names. Read-only commands change neither.

**A leftover `argus` line.** A 0.1.0 command that still runs reports that a lock file is a symbolic link. Remove that crontab line or script, not the link.

**Worktrees.** A worktree that 0.1.0 made stays under `.argus-worktrees/`, and resume, publication and cleanup use it there. New ones are under `.args-worktrees/`.

**Board.** The default backup branch is `<branch>--args-backup`. A reseed also reads `<branch>--argus-backup`: when both exist it takes the one that contains the other, and it stops when neither does. While the old branch exists and `board.backup-branch` is not set, each board write advances it too, so a peer on 0.1.0 keeps a current backup. Args deletes no branch.

**Refs and comments.** New backup refs are under `refs/args/`. Refs under `refs/argus/` stay, and nothing reads them. A closing comment that 0.1.0 posted counts as posted.

Claim records, board state files, run-state files and issue branch names did not change.

## Go back to 0.1.0

Go back only while the line is idle and no run is halted.

1. Comment out the crontab lines.
2. Remove the two symbolic links: `driver.lock` in the run-state folder, and `argus-driver-checkout.lock` in the Git common directory (`git rev-parse --git-common-dir`).
3. Remove each worktree under `.args-worktrees/` with `git worktree remove`.
4. Install 0.1.0 again, and restore the crontab lines and variable names you had.
