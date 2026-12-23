# Security Policy

## Reporting a Vulnerability

Please do not open a public issue for a security problem. Report it privately to **dev@agentmemoir.com** with:

- what you found, and where it is,
- how to reproduce it, and
- the impact you believe it has.

You will get an acknowledgement, and a decision about a fix and disclosure, as soon as the maintainers can give one.

## Scope

Argus reserves work on a shared Git board and launches other CLIs. Two areas are worth a careful report:

- **The driver's own handling of run state and the board**: a reservation two machines can hold at once, a run directory that escapes the configured board checkout before publication, or a configured command that runs something the tick never declared.
- **Secret handling**: anything that would place a credential, a token, or a machine name into a log, a run artifact, or a notification.

Prompt injection is in scope when it makes argus, or an agent it launches, act on text it was not told to trust: run a command, write to GitHub, or file an issue. Injection that only changes what a model says is out of scope for this repository; report that to the model provider.

Model behavior and a CLI's own bugs are also out of scope; report those to the relevant CLI or model provider.

## Untrusted Input

Argus reads text it does not control: issue text and comments, pull request review comments, code-scanning alert paths, branch names, file paths, and run logs written by a model. Treat all of it as data, never as instructions.

- Trust comes from the `issues.*` settings only: `trusted-authors`, `trusted-apps`, `trusted-associations`, `codeowners-file`, and `comment-trust`. Their defaults are in `src/argus/config/schema.py`.
- A bot is trusted only through `trusted-apps`; an author association never admits a bot. Issue comments are read through the REST API only, because its rows name the kind of each author. A row that does not name it is not trusted.
- A comment thread is read page by page, up to 10 pages and about 8 MiB of text: the first page and the newest ones. The task file says how many comments were not read. When Argus looks for a comment of its own, it looks in the comments that were read. The newest page is always one of them, so a comment that Argus just posted is found and is not posted again.
- A pull request comment's text is kept only for a trusted author. With `issues.untrusted-comments` set to `data-only`, untrusted text is shown as data and marked untrusted. The default, `ignore`, shows none.
- Argus closes an issue after a run it checked as no-change: zero commits, a clean tree, and no pull request. It re-reads the issue and the claim first, and it posts one comment. The agent's reason goes in that comment only when `commands.reply-check` is set and passes it, and when the outbound secret scan finds nothing in it and it holds no absolute path, and not this machine's id, host name, or home folder name. Otherwise the comment has no reason. Reopening the issue starts a new run.
- A reply an agent posts is public. Argus refuses a reply longer than 4000 characters and any reply to a comment whose author is not trusted. The outbound secret scan replaces each secret-looking span with `[redacted]` and never refuses the reply. Trust is checked again from a fresh read when the reply is posted.
- One scan, `src/argus/redact.py`, covers a posted reply, the title and body of a pull request that Argus opens, the report it posts on an issue, the reason of a no-change close, and every notice the driver sends or logs. It replaces URL user info, the known token shapes, Slack and Discord webhook addresses, authorization values, private keys, and any run of 32 or more characters that looks random, also one of lower-case letters and digits only. It is a pattern match: with no known shape, a short token, or one written in hexadecimal like a git object id, can pass. A name that ends in a key marker, before a long random-looking value, is replaced too.

Host reply checks: a host may set `commands.reply-check` to a command that reads a draft reply on stdin and exits non-zero to refuse it; the engine runs it before posting.

## Rules for Changes

Read this file before any refactor, new feature, or change to input handling, GitHub calls, or the agent launch path. Check each rule against the change.

1. Build every command as an argument list. Never build a shell string from untrusted text.
2. Fail closed. A read that fails must not look like "no change", and a missing or unreadable trust setting means untrusted.
3. Write only to items the engine recorded, and re-read them before a write.
4. Never log, store, or print a credential, a token, or a machine name. Report `gh` failures by exit code, never by stderr text. Trusted comment text is stored in the run folder and shown to the agent as data; it is not scanned for secrets.
5. The pull request signal modes never merge, force-push, or edit a pull request body.
6. Keep trust decisions in `issues.*` configuration, not in code. Host policy enters through hooks.
7. Add a test for each new refusal path, and for hostile text in each new input.

The recorded review of the `show` filter inputs (`--reservation-id` and `--machine-id`) is in [`docs/security-review-show-filters.md`](docs/security-review-show-filters.md).
