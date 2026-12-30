# Args Defensive Audit Playbook

Repeatable checklist for a defensive audit of Args. Every check reads something that already exists: a test result, a guard, a scanner log, a setting, a diff or a line of code. Nothing in this file attacks Args. The revision history is at the end.

## 1. Purpose

Args gives work to a coding agent while nobody watches. One tick runs from cron: it reads a shared board, claims one item, starts the agent in `tmux`, and later pushes the branch, opens the pull request and repairs it. An item is a phase file or a GitHub issue. So text that a stranger wrote can reach an agent that has a shell, and what the agent did can reach a public page. The Python package is named `argus`. A Bash driver in `src/argus/driver/` starts everything.

The audit answers one question: **which protections against orders from a stranger, a secret or a machine name on a public page, two owners of one item and lost work are shown to be in place at this commit, which are not, and which did nobody check?**

A person or an agent session can run this file. It needs a clone of the repository with its whole history, `git`, `awk`, `sed`, and `gh` with a login. Some settings can be read only by a repository administrator.

A Test row names a file of `tests/`, such as `test_redact.py`, or one test of a file, such as `test_hooks_launch.py::test_an_accepted_checkout_launches`. `tests_in <name>` (4.3) finds it. A path that starts with a package folder or names a single module, such as `issues/trust.py` or `redact.py`, is under `src/argus/`.

## 2. Rules

| Rule | Requirement |
|---|---|
| No attack | No exploit, attack run, proof of concept, crafted attack input or new fuzz run. A fail needs no reproduction: the output of the check is the evidence. |
| Fixed checks | The checks are the rows of section 5. Nobody adds, drops or rewords a check during a run. A missing check goes into the report under Proposed Checks and enters this file through a pull request. |
| Read-only | No commit, push, tag, workflow run or setting change. Builds and tests run in a separate clean worktree. |
| Secrets | Never open, request, print or copy a token, a notification address, the configuration of a real host or a CI secret. Secrets are checked by name only. |
| Live runs | No tick, no agent and no write to a board, an issue or a pull request. The audit never runs `argus` on a real project. |
| Results | Results stay outside the repository. |
| Disclosure | A fail that may be a vulnerability is reported in private, as `SECURITY.md` says. It appears in no issue, pull request, commit message, branch name or test before its fix is public. |
| Stop | A question that only an attack, a live project, a second host or a running agent could answer is `not checked`. Record it and go on. |

## 3. Results and Evidence

### 3.1 The Three Results

| Result | When |
|---|---|
| `pass` | The check ran to its end at `COMMIT`, what its row states holds, and the evidence is recorded. |
| `fail` | The check ran to its end at `COMMIT`, and what its row states does not hold. |
| `not checked` | Everything else: the check was not run, stopped with an error or a time limit, lacked a tool or a permission, could not find the place it names, has a result from another commit (4.2), got different answers from two readers, or does not apply. The report gives the reason. |

- No other word is used. `not checked` never counts as a pass, and a report always shows its number next to the passes.
- An area passes only when every check in it passes. One fail makes the area fail. Any other area is `not checked`. A critical path (6.2) follows the same rule.
- A pass shows what the row states and nothing more (section 7).

### 3.2 Evidence by Kind

| Kind | Where the answer comes from | Evidence to record | Passes when |
|---|---|---|---|
| Test | Test files in `tests/`, single tests of a file, and the self-test of the driver, as run by CI | The run ID, its commit, and the lines that the functions of 4.3 print | Every named file has at least one test, none of the named tests was skipped, every named case, fault and self-test check has its full count, and TST-01, TST-02, TST-04 and TST-05 pass |
| Guard | A script, a scanner, a CI job or a search | The command, its exit code, and its last line or full output | It exits 0, or prints what the row states |
| Setting | The GitHub API | The API path, the field, its value and the time | The field has the value the row states |
| Diff | What changed from `BASE` to `COMMIT` | The command, the number of lines, and one verdict per line with the pull request that explains it | Every line is explained |
| Review | A closed question about a named place in the code | One `file:line` per answer | The answer is yes for every place the question covers |

Review answers come from the code, not from its comments. In the areas TRU, TXT, EXE, PUB, OWN and DEL a second reader answers each question without seeing the first answer.

## 4. Running the Audit

### 4.1 Inputs

| Input | Required | Meaning |
|---|---|---|
| `COMMIT` | Yes | Full SHA of the commit under audit, on `origin/main`. Take the head commit of the newest successful run of `full-suites.yml`: `gh run list --workflow full-suites.yml --branch main --status success --limit 1 --json headSha,databaseId`. |
| `BASE` | Yes | `COMMIT` of the last audit made with this file. On the first run, the commit that `git rev-list -1 --first-parent --before='30 days ago' origin/main` prints, because Args has no release. |
| `RUN_DATE` | Yes | `yyyy-mm-dd`. |
| `REPORT_DIR` | Yes | A directory outside the repository. |
| `AREAS` | No | Area codes from section 5. Default: all. An area left out is reported as `not checked`. |

### 4.2 Evidence Runs

CI has already run the tests and the scanners. The checks read those runs; nobody starts one for the audit.

| Run | Where | What it shows |
|---|---|---|
| R1 | `verify.yml`, run for `main` | Job `lint`: lint, format, two type checkers, line limit, prose and changelog. Job `affected checks`, once for each of five Python versions: the whole test suite and the self-tests of four modules. |
| R2 | `full-suites.yml`, run for `main` | Job `self-test, run`, seven times: the self-test of the driver. Job `guard-faults`: each guard is taken out on purpose, and a test must notice. |
| R3 | CodeQL, set up in the repository settings | The analysis of the Python code and of the workflows. |
| R4 | `verify.yml`, run for a pull request | Job `self-test static checks`: the example configuration and the installed package. It runs only for a pull request. |

`run_of <workflow>` prints each finished run of `COMMIT` on `main`: ID, event and result. `pr_run` prints the newest pull request run that had the package files of `COMMIT`: ID, commit and result. `analysed` prints the CodeQL analyses of `COMMIT`: language, time and error. No output means that nothing covers `COMMIT`, and every check that reads it is `not checked`.

```bash
run_of() {
  gh run list --workflow "$1" --branch main --commit "$COMMIT" --status completed \
    --json databaseId,event,conclusion --jq '.[] | [.databaseId, .event, .conclusion] | @tsv'
}
pr_run() {
  local id sha result
  gh run list --workflow verify.yml --event pull_request --status completed --limit 100 \
    --json databaseId,headSha,conclusion --jq '.[] | [.databaseId, .headSha, .conclusion] | @tsv' |
    while read -r id sha result; do
      git diff --quiet "$sha" "$COMMIT" -- bin examples scripts src Makefile pyproject.toml uv.lock 2> /dev/null &&
        { echo "$id $sha $result"; break; }
    done
}
analysed() {
  gh api "repos/:owner/:repo/code-scanning/analyses?ref=refs/heads/main&per_page=100" \
    --jq ".[] | select(.commit_sha == \"$COMMIT\") | [.category, .created_at, .error] | @tsv"
}
steps_of() {  # steps_of <run id>: job, step and result.
  gh run view "$1" --json jobs --jq '.jobs[] | .name as $job | .steps[] | [$job, .name, .conclusion] | @tsv'
}
```

- A skipped or cancelled job or step did not run. GitHub cancels a waiting R2 when a newer change arrives, so take `COMMIT` from a run that ended.
- The logs that the checks read: `gh run view <id> --log > "$REPORT_DIR/R1.log"`, and the same for `R2.log`.
- A log is deleted after some months. A check whose log is gone is `not checked`.

### 4.3 Reading Test Results

R1 prints the name of a test only when it failed or was skipped. Three facts together replace the names of the tests that passed: the suite succeeded on every Python version (TST-01), the skipped tests are known (TST-02), and the file or the test of the row exists. `tests_in <name>...` shows the third fact. It prints one line for each name: its number of tests at `COMMIT`. `skipped` prints each test that R1 skipped. A row that names such a test, or its whole file, is `not checked`.

The driver has its own self-test, and so have four modules. A Test row names a part of them with one of three words in front:

- case: one case of the driver self-test. `cases <name>...` counts the jobs of R2 in which it passed. Full count: 7.
- fault: one guard that R2 takes out on purpose. `fault <name>...` prints 1 when a test noticed. Full count: 1.
- self-test check: one line of a module self-test. `said <text>...` counts the Python versions of R1 on which it held. Full count: 5.

```bash
tests_in() {  # tests_in <file or file::test>...
  local n f t re
  for n in "$@"; do
    f="${n%%::*}"; t="${n#"$f"}"
    [ -n "$t" ] && re="def ${t#::}\(" || re='^ *(async )?def test_'
    echo "$n $(git show "${COMMIT}:tests/$f" 2> /dev/null | grep -cE "$re")"
  done
}
skipped() { grep -oE 'SKIPPED \[[0-9]+\] [^ ]+' "$REPORT_DIR/R1.log" | sort | uniq -c; }
cases() { local n; for n in "$@"; do echo "$n $(grep -cE "driver job $n: pass " "$REPORT_DIR/R2.log")"; done; }
fault() { local n; for n in "$@"; do echo "$n $(grep -cE " $n \.\.\. ok " "$REPORT_DIR/R2.log")"; done; }
said() { local n; for n in "$@"; do echo "$(grep -F -A1 "\"check\": \"$n\"" "$REPORT_DIR/R1.log" | grep -c '"ok": true') $n"; done; }
```

### 4.4 Named Searches

Rows in section 5 name these searches. `s <name>` prints what a search finds at `COMMIT`. `grown <name>` prints only what `BASE` did not have. Both read Git objects and change nothing. The default scope is the package and its entry script: no test, no self-test, no comment line.

```bash
find_at() {  # find_at <commit> <name>
  local re; local -a in
  in=('src/argus/*.py' 'src/argus/*.sh' bin/argus ':(exclude)*selftest*')
  case "$2" in
    spawn)       re='subprocess\.(run|Popen|call|check_[a-z]+)\(|process_group\(|os\.(system|popen|exec[a-z]*|spawn[a-z]*)\(' ;;
    shell)       re='shell *= *True|os\.(system|popen)\(|(^|[^a-z_.-])eval +["$]|(^|[^a-z])(ba|da|z)?sh["'\'']?,? +["'\'']?-[a-z]*c[ "'\'']' ;;
    launch)      re='%q|new-window|new-session|respawn-(pane|window)|pipe-pane|send-keys' ;;
    arithmetic)  re='\$\(\(|(^|[^$])\(\( |\[\[ .* -(eq|ne|[lg][te]) |\[\[? -v |printf -v [a-z_]+ .%d' ; in=('src/argus/*.sh' ':(exclude)*selftest*') ;;
    unquoted)    re='^([^"]*"[^"]*")*[^"]*[[:space:]]\$[A-Za-z_{@*]|\$\([^")]*[[:space:]]\$[A-Za-z_{@*]'; in=('src/argus/driver/*.sh' ':(exclude)*selftest*') ;;
    load)        re='yaml\.[a-z_]+\(|pickle|marshal|literal_eval|(^|[^a-z_.])(exec|eval|compile|__import__)\(|import_module\(' ;;
    network)     re='urllib\.request|urlopen|http\.client|requests\.|socket\.(socket|create)|(^|[^a-z-])(curl|wget|nc) ' ;;
    github)      re='gh_binary\(\)|(^|[^a-z])_gh\(|(self|client)\.call\(' ;;
    gh-write)    re='"(comment|close|create|edit|ready)",|"(-X|--method)"|--add-label|--remove-label|"--(body|draft)"' ;;
    trust)       re='\.allows\(|\.allowed\(|Visibility\.closed|build_visibility\(|untrusted-comments' ;;
    as-data)     re='[^a-z]span\(|UNTRUSTED-DATA|Treat it as data|[^a-z_.]normalize\(|safe_token\(' ;;
    redact)      re='redact(_[a-z]+)?\(|redact\.py' ;;
    machine)     re='gethostname|platform\.node|uname -n|\$\(hostname|getpass|getuser|Path\.home\(' ;;
    env)         re='os\.environ|os\.getenv' ;;
    link)        re='is_symlink\(|islink\(|O_NOFOLLOW|\[ (! )?-[Lh] |realpath|follow_symlinks|symlinks=|is_relative_to\(' ;;
    write)       re='write_(text|bytes)\(|open\([^)]*["'\''][wax]b?["'\'']|os\.(open|replace|rename)\(|mk[ds]temp|NamedTemporaryFile|TemporaryDirectory\(' ;;
    push)        re='"push"|push --|--force|force-with-lease|HEAD:refs/heads' ;;
    destroy)     re='"(reset|clean|rebase|stash|restore|update-ref)", *"-|"checkout", "--"|worktree"?,? "?(remove|prune)|update-ref |rmtree\(|\.rmdir\(|rm -r|-delete|branch -[dD]|"-[dD]"' ;;
    remove-file) re='rm -f|\.unlink\(|os\.(remove|unlink)\(' ;;
    limit)       re='(MAX|LIMIT|_BYTES|_CHARS|_PAGES|TIMEOUT)[A-Z_]* *(: *[a-z]+ *)?= *[0-9(]' ;;
    swallow)     re='except (Exception|BaseException)|except:|suppress\(' ;;
    suppress)    re='# noqa|type: ignore|pyright: ?ignore|shellcheck disable|per-file-ignores|codeql\[|nosec'; in+=(scripts pyproject.toml pyright.json Makefile) ;;
    skip)        re='pytest\.(skip|xfail|importorskip)|mark\.(skip|xfail)|skipif|unittest\.skip|SkipTest|--deselect|--ignore|continue-on-error'; in=(tests scripts Makefile pyproject.toml .github/workflows) ;;
    workflows)   re='pull_request_target|issue_comment|workflow_run|workflow_call|permissions:|[a-z-]+: write|secrets[.:]|environment:|actions/cache|enable-cache|upload-artifact|github\.token|gh release'; in=(.github/workflows) ;;
    event-text)  re='\$\{\{[^}]*(github\.event\.|github\.head_ref|github\.base_ref|inputs\.)'; in=(.github/workflows) ;;
    unpinned)    re='uses: +[^ .][^ @]*@[0-9a-f]{0,39}([^0-9a-f]|$)'; in=(.github/workflows) ;;
    *) echo "no search named $2" >&2; return 2 ;;
  esac
  git grep -nE -e "$re" "$1" -- "${in[@]}" | sed "s/^$1://" | awk '!/^[^:]*:[0-9]+: *#/'
}
s() { find_at "$COMMIT" "$1"; }
grown() { comm -13 <(find_at "$BASE" "$1" | sed -E 's/:[0-9]+:/:/' | sort -u) <(s "$1" | sed -E 's/:[0-9]+:/:/' | sort -u); }
```

## 5. Checks

Each row is one check. The third column states what must hold; for a Review row it is a question, and yes passes. A Test row names test files or single tests for `tests_in`, and the words case, fault and self-test check of 4.3.

### 5.1 INV: The Commit and What Changed

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| INV-01 | Guard | `COMMIT` is on `main`, and the worktree is clean. | `git merge-base --is-ancestor "$COMMIT" origin/main` exits 0; `git status --porcelain` prints nothing |
| INV-02 | Guard | This file fits `COMMIT`: every path, test, search and check ID exists. | The commands of section 9 print nothing |
| INV-03 | Diff | Every change since `BASE` came through a merged pull request. | `git log --first-parent --no-merges --format='%h %s' "$BASE..$COMMIT"` prints nothing |
| INV-04 | Guard | CI and CodeQL covered `COMMIT` and succeeded. | `run_of verify.yml` and `run_of full-suites.yml` each print a line that ends in `success`; `analysed` prints a line for `/language:python` and one for `/language:actions`, both without an error |
| INV-05 | Diff | Every new line that a named search finds since `BASE` is explained. | `grown <name>` for each search in 4.4 |
| INV-06 | Diff | No suppression, allowed stop or locked library changed without a reason in its pull request. | `grown suppress`; `git diff --stat "$BASE" "$COMMIT" -- uv.lock tests/stop_allowlist.py tests/stop_allowlist_gitsync.py tests/stop_taxonomy_data.py` |
| INV-07 | Diff | No guard, workflow step or test gate was removed or weakened since `BASE`. | `git diff "$BASE" "$COMMIT" -- .github Makefile scripts pyproject.toml pyright.json tests/ci_guard.py tests/conftest.py tests/guard_faults.py tests/faults.py tests/faults_resume.py tests/issue_faults.py` |

### 5.2 GOV: Repository Settings

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| GOV-01 | Setting | Workflow tokens are read-only by default, and Actions cannot approve a pull request. | `gh api repos/:owner/:repo/actions/permissions/workflow`: `default_workflow_permissions` is `read`, `can_approve_pull_request_reviews` is `false` |
| GOV-02 | Setting | `main` takes no change without a pull request and a green `pr-ok`, no force push and no deletion. | `gh api repos/:owner/:repo/rules/branches/main`: the types `pull_request`, `required_status_checks` (it names `pr-ok`), `non_fast_forward` and `deletion` |
| GOV-03 | Setting | Nobody passes the rules of GOV-02 without a record. | `gh api repos/:owner/:repo/rulesets/<id>` for each ruleset of GOV-02: `enforcement` is `active`, and every entry of `bypass_actors` has a written reason |
| GOV-04 | Setting | A release tag cannot be moved or deleted, also before the first release. | `gh api repos/:owner/:repo/rulesets`, then the active tag ruleset by its ID: it covers `v*` with the rules `update`, `deletion` and `non_fast_forward` |
| GOV-05 | Setting | GitHub refuses a workflow with an action that is not pinned by commit. | `gh api repos/:owner/:repo/actions/permissions`: `sha_pinning_required` is `true` |
| GOV-06 | Setting | No workflow needs a stored secret, so none is stored. | `gh secret list` prints nothing. Names only |
| GOV-07 | Setting | Secret scanning and push protection are on. | `gh api repos/:owner/:repo`: `security_and_analysis.secret_scanning` and `secret_scanning_push_protection` are `enabled` |
| GOV-08 | Setting | A vulnerability can be reported in private, and `SECURITY.md` says how. | `gh api repos/:owner/:repo/private-vulnerability-reporting`: `enabled` is `true`; `SECURITY.md` |
| GOV-09 | Setting | Every open code scanning, secret scanning and Dependabot alert has a recorded decision. | The three alert lists. Counts and content go into the private report only |
| GOV-10 | Setting | A workflow run for the pull request of a new contributor waits for a person. | `gh api repos/:owner/:repo/actions/permissions/fork-pr-contributor-approval`: `approval_policy` is `first_time_contributors` or `all_external_contributors` |

### 5.3 SCN: Guards and Scanners

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| SCN-01 | Guard | The lint rules and two strict type checkers find nothing. | R1 job `lint`: step `Lint and check formatting`, step `Type-check` and step `Type-check (strict)` succeeded |
| SCN-02 | Test | No file of the repository holds a path of a host, a credential, run state, or the number of an account or a channel. The patterns find a sample of each. | `test_no_host_leak.py`, `test_identifiers.py`, `test_leak_patterns.py` |
| SCN-03 | Guard | CodeQL analysed the Python code and the workflows of `COMMIT`. | `analysed`: one line for each of the two, without an error |
| SCN-04 | Setting | Every dismissed code scanning alert has a written reason that still holds. | `gh api --paginate 'repos/:owner/:repo/code-scanning/alerts?state=dismissed'`: `dismissed_reason` and `dismissed_comment` of each alert |
| SCN-05 | Review | Does every line of search `suppress` switch off one named rule, and does its reason still hold? | Search `suppress` |
| SCN-06 | Setting | GitHub knows the libraries of the lock file, so that it reports a known vulnerability in one. | `gh api repos/:owner/:repo/dependency-graph/sbom --jq '[.sbom.packages[].externalRefs[]?.referenceLocator] \| map(select(startswith("pkg:pypi"))) \| length'` is not zero |

### 5.4 SUP: Supply Chain and Workflows

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| SUP-01 | Guard | Every library file in the lock file has a checksum, and every library comes from PyPI. | `git show "${COMMIT}:uv.lock" \| grep 'url = ' \| grep -vc 'hash = "sha256:'` prints `0`; `git show "${COMMIT}:uv.lock" \| grep -oE 'registry = "[^"]*"' \| sort -u` prints one line, with `https://pypi.org/simple` |
| SUP-02 | Guard | CI installs the project with the lock file as it is. | `git grep -n 'uv sync' "$COMMIT" -- .github/workflows \| grep -v -- --frozen` prints nothing |
| SUP-03 | Guard | The package needs one library when it runs, PyYAML. | `git show "${COMMIT}:pyproject.toml" \| grep '^dependencies'` names only `pyyaml` |
| SUP-04 | Diff | Every library that was added or changed since `BASE` is explained by its pull request. | `git diff "$BASE" "$COMMIT" -- uv.lock pyproject.toml` |
| SUP-05 | Test | Every action is pinned by commit. | `test_security_findings.py::test_workflow_actions_are_pinned_to_commit_shas`; search `unpinned` prints nothing |
| SUP-06 | Review | Does every line of search `event-text` only fill a variable under `env:`, and never a script? | Search `event-text` |
| SUP-07 | Review | Is the job that reports a red `main` the only one with a write token, and does it run no code of a pull request? | Search `workflows`; `.github/workflows/full-suites.yml` |
| SUP-08 | Test | That job closes and comments only the issue that this workflow opened. | `test_full_suites_report.py` |
| SUP-09 | Review | Does every checkout drop its token before a later step runs? | `git grep -n -A6 'actions/checkout@' "$COMMIT" -- .github/workflows` |
| SUP-10 | Guard | The built package holds the files of `src/argus/` and nothing else, and it runs in a clean environment. | R4 job `self-test static checks`: step `Check the installed package` succeeded |
| SUP-11 | Setting | PyYAML, the one library of SUP-03, has a licence that a project under Apache-2.0 can use. | `gh api repos/:owner/:repo/dependency-graph/sbom --jq '.sbom.packages[] \| select(.name == "pyyaml") \| .licenseConcluded'` prints `MIT` |
| SUP-12 | Guard | The addresses in the package data lead to this repository. | `git show "${COMMIT}:pyproject.toml" \| sed -n '/^\[project.urls\]/,/^$/p'` prints only addresses that start with `https://github.com/agentmemoir/args` |

### 5.5 TRU: Whose Text Counts

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| TRU-01 | Test | An issue counts only when its author is trusted by name, by association, by the code owners file or as a listed app. An unknown author, kind of author or association is refused. | `test_issues_boundary.py::test_trust_routes_and_default_refusals`, `test_issues_cases.py::test_contributor_is_admitted_when_its_association_is_trusted` |
| TRU-02 | Test | A trust setting that is wrong, or a code owners file that cannot be read, stops the tick. It never means "everyone". Without a setting, only owners and members are trusted. | `test_issues_boundary.py::test_codeowners_union_reports_teams_and_email`, `test_config_issues.py::test_issue_optional_defaults_are_visible_only_on_issue_machines`, `test_config_issues.py::test_phase_machine_rejects_a_bad_trust_value`, `test_config_issues.py::test_invalid_issue_values_fail_before_selector` |
| TRU-03 | Test | A bot is trusted only by its name in the list of apps, in both spellings of that name. | `test_trusted_app_spelling.py` |
| TRU-04 | Test | When the trust check is taken out, a test notices. | fault `issue-trust-disabled` |
| TRU-05 | Test | A comment of an untrusted author is left out by default. A comment whose kind of author is unknown is not trusted. | `test_issues_boundary.py::test_untrusted_comments_default_to_ignore`, `test_issue_comments.py` |
| TRU-06 | Test | Comments on a pull request go through the same trust check. Without a trust setting nothing is trusted and no text is kept. | `test_pr_signal_trust.py`, `test_pr_signals.py` |
| TRU-07 | Test | An issue whose author differs between the search and the read is refused. | `test_issue_author_login.py` |
| TRU-08 | Test | A pull request from a fork, from another repository or on a branch that Args did not record is never taken for its own. | `test_open_pr_reads.py::test_a_fork_or_other_branch_pull_request_is_never_reused`, `test_repair_listing.py`, `test_issue_pr_owns.py::test_a_branch_that_is_not_argus_own_does_not_hold`, `test_publication_pr_identity.py` |
| TRU-09 | Test | A label on GitHub cannot give an item away: the board decides who holds it, and an untrusted issue gets no label. | `test_issue_claim_label.py` |
| TRU-10 | Test | The checks of a pull request are read from the repository that the pull request is in. | `test_pr_checks_callers.py` |
| TRU-11 | Review | Does every line of search `trust` give the closed answer when an author or a setting is missing? | Search `trust`; `issues/trust.py`, `gitsync/pr_signal_trust.py` |
| TRU-12 | Diff | Every change since `BASE` to a trust rule has a test for a trusted and for an untrusted author. | `git diff "$BASE" "$COMMIT" -- src/argus/issues/trust.py src/argus/issues/filter.py src/argus/gitsync/pr_signal_trust.py src/argus/config/issue_validation.py src/argus/config/schema.py` |
| TRU-13 | Guard | Args chooses an issue by its state, author, labels and date, or by the order of the configured search. It reads no title, text or comment for that. | `git grep -nE '"(title\|body\|comments?)"' "$COMMIT" -- src/argus/issues/filter.py src/argus/issues/order.py` prints nothing |

### 5.6 TXT: Outside Text as Data

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| TXT-01 | Test | The task file marks the text of an issue as data. The text cannot end its block, and control and invisible characters in it do nothing. | `test_issues_boundary.py::test_inert_normalization_and_delimiters`, `test_issues_cases.py::test_forged_begin_token_in_body_is_escaped`, fault `issue-delimiter-unescaped` |
| TXT-02 | Test | The header of the task file holds no words of the title or the body. | `test_issues_cases.py::test_header_carries_no_title_or_body_text` |
| TXT-03 | Test | The task file has a size limit, and it names what was cut. | `test_issues_boundary.py::test_comment_caps_and_byte_omissions_are_explicit`, fault `issue-byte-cap-disabled` |
| TXT-04 | Test | The agent works from a frozen copy of the issue. A copy that changed stops the publication. | `test_issue_publication.py::test_changed_snapshot_refuses_before_any_publication`, `test_issue_rerender.py`, `test_issue_takeover_snapshot.py` |
| TXT-05 | Test | Text of a failed check is marked as data in a repair task, cannot end its block, and stays on one line in a notice. | `test_repair_round.py::test_task_names_failing_checks_and_marks_ci_text_as_data`, `test_repair_round.py::test_log_backticks_cannot_close_the_task_fence`, `test_pending_limit.py::test_a_check_name_is_data_kept_on_one_line` |
| TXT-06 | Test | The terminal shows text of files and issues as plain text. | `test_command_text.py`, `test_idle_pane_text.py`, `test_tmux_title.py` |
| TXT-07 | Review | Does all text of an issue, a comment, a pull request, an alert or a CI log pass a function of search `as-data` before an agent reads it? One `file:line` for each kind of text. | Search `as-data`; `issues/task.py`, `gitsync/repair_round.py`, `gitsync/pr_signal_fetch.py` |
| TXT-08 | Diff | Every new kind of outside text since `BASE` has a test with hostile text. | `grown github`, `grown as-data`; `git diff "$BASE" "$COMMIT" -- src/argus/issues/task.py src/argus/gitsync/repair_round.py src/argus/gitsync/pr_signal_fetch.py` |

### 5.7 EXE: Commands and Arguments

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| EXE-01 | Review | Does every line of search `spawn` start a program with a list of arguments and a time limit, or replace the current process? | Search `spawn` |
| EXE-02 | Review | Does every `eval` and every shell string of search `shell` hold only text that Args or Bash wrote and quoted itself? | Search `shell`; `config/render.py` |
| EXE-03 | Test | Values of the configuration reach the driver quoted. | `test_config_cli.py::test_shell_format`, `test_config_issues.py::test_issue_shell_and_report_render_structured_values` |
| EXE-04 | Test | The command that `tmux` starts takes a session name and a log path as text. | `test_security_findings.py::test_tmux_launch_quotes_session_name`, `test_security_findings.py::test_pipe_pane_log_path_with_quote_is_a_valid_command`, case `launch` |
| EXE-05 | Review | Does every value in a line of search `launch` go through `%q` before it becomes part of a command? | Search `launch`; `driver/lib-driver-launch.sh` |
| EXE-06 | Test | Text of an issue and the name of a branch are never read as an option or as a second argument. | `test_issues_boundary.py::test_external_argv_keeps_remote_text_out`, `test_driver_repair.py::test_a_hostile_branch_name_is_only_an_argument`, `test_driver_repair_basesync.py::test_branch_is_one_argument_even_when_hostile`, `test_gitsync_base_sync.py::test_hostile_branch_name_is_data_and_fails` |
| EXE-07 | Test | A number that the driver reads from a file is used only when it has digits and nothing else. | `test_issue_launch_fault.py::test_the_recorded_count_is_read_as_digits_only`, `test_issue_branch_refused.py::test_the_recorded_refusals_are_read_as_digits_only` |
| EXE-08 | Review | Is every value in the shell arithmetic of search `arithmetic` counted by the driver itself, or checked for digits first? | Search `arithmetic` |
| EXE-09 | Test | The driver never loads Python code from the folder it works in. | `test_inline_python_path.py`, `test_driver_lock.py::test_a_module_in_the_checkout_cannot_stand_in_for_the_lock` |
| EXE-10 | Review | Does every line of search `load` use the safe YAML loader, or import a module from a fixed list? | Search `load` |
| EXE-11 | Test | No agent starts in a checkout whose git hooks are missing or refuse. Args installs hooks only with the configured command. | `test_hooks_launch.py`, `test_hooks_setup.py`, `test_prerun_hook.py`, `test_check_pre_run.py` |
| EXE-12 | Test | A hook command that is stopped leaves no process that goes on. | `test_hooks_stop.py` |
| EXE-13 | Test | No agent starts when a launch check fails: when these checks are taken out, a test notices. | fault `launchability-guard-removed`, fault `launchability-guard-below-reservation`, fault `issue-preflight-disabled` |
| EXE-14 | Test | Args refuses a Bash, Python or Git that is too old, with one line that names it. | `test_driver_bash_floor.py`, `test_entry_python_floor.py`, `test_check_git_version.py`, `test_gitsync_git_version.py` |
| EXE-15 | Review | Does every program that a tick starts come from the package, the `PATH` of the operator or the `commands.*` settings, and never from an issue, a branch or a run file? | Search `spawn`; `config/schema.py`, `prerun_hook.py` |
| EXE-16 | Review | Does every line of search `env` read a value that the driver set or the name of a folder, or set a value for a child process? Does `git` never wait for a password? | Search `env` |
| EXE-17 | Review | Is every `-F` field of a `gh api` call a number or a fixed word, and does every text go with `-f`, which reads no file? | `git grep -nE '"-[fF]"' "$COMMIT" -- src/argus ':(exclude)*selftest*'` |
| EXE-18 | Diff | Every new setting since `BASE` that names a command or a path has a check and a test for a wrong value. | `git diff "$BASE" "$COMMIT" -- src/argus/config config.sample.jsonc` |
| EXE-19 | Guard | A value of the shell reaches inline Python as an argument or as input, never as text of the program. | `git grep -nE '(PYTHON\|python3).* -c +["$]\|[^<]<<-? *"?PY' "$COMMIT" -- 'src/argus/*.sh'` prints nothing |
| EXE-20 | Review | On every line of search `unquoted`, is the value without quotes a number, a setting of the operator or the text of a message, so that the shell never splits outside text into several arguments? | Search `unquoted`; `src/argus/driver/` |

### 5.8 PTH: Paths, Links and Files

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| PTH-01 | Test | Run state and board files are written whole or not at all, and never through a link. | `test_run_file_writers.py`, `test_state_file_writers.py`, `test_run_file_writer_scan.py` |
| PTH-02 | Test | The folder for task files and the board file for issues stay inside their checkout, also when a link points out of it. | `test_config_issues.py::test_task_directory_cannot_escape_checkout_through_symlink`, `test_config_issues.py::test_issue_board_symlink_cannot_reach_outside_board`, `test_config_issues.py::test_issue_board_file_is_required_safe_and_distinct`, fault `issue-task-containment-disabled` |
| PTH-03 | Test | The folders for runs and phases stay inside the checkout that the configuration names. | `test_config_runs.py`, `test_config.py::test_phases_folder_must_stay_inside_the_phases_repo`, `test_phases_nested_checkout.py` |
| PTH-04 | Test | The number and the title of an issue cannot become an unsafe path or branch name. | `test_issue_publication.py::test_issue_branch_rejects_unsafe_or_mismatched_task_name`, `test_issues_boundary.py::test_atomic_replacement_and_bounded_filename`, `test_issue_board.py::test_issue_key_rejects_invalid_numbers` |
| PTH-05 | Test | A lock file is never opened through a link. | `test_driver_lock.py`, `test_driver_checkout_lock.py`, `test_board_fetch_lock.py`, `test_schedule_check.py::test_the_line_runs_a_tick_without_flock_on_a_linked_cron_lock`, `test_pr_signals.py::test_watch_refuses_a_linked_lock_name_and_makes_nothing_at_its_target` |
| PTH-06 | Test | A link in a worktree cannot move a write or a commit out of it. | `test_phase_worktree.py::test_a_linked_exclude_file_or_info_folder_is_not_written_through`, `test_driver_repair.py::test_a_link_git_would_commit_refuses_the_round`, `test_driver_repair.py::test_a_linked_exclude_file_or_info_folder_refuses_the_round` |
| PTH-07 | Test | A stage takes its temporary folder from the state of its run, never from the caller, and the folder can run a file. | `test_stage_tmpdir.py`, `test_stage_env.py`, `test_repair_stage_env.py` |
| PTH-08 | Test | A relative path in the configuration means the same folder from every place that Args starts in. | `test_config.py::test_relative_path_resolves_against_config_dir`, fault `config-paths-anchored-on-cwd` |
| PTH-09 | Review | Does every line of search `write` write through the whole-file writer, or into a file that only this process knows? | Search `write`; `atomic_file.py`, `driver/lib-driver-run-file.sh` |
| PTH-10 | Review | Is every path that comes from the board, a run file or a setting checked for a link and for its parent folder before it is used? | Search `link`; `gitsync/issue_paths.py` |
| PTH-11 | Diff | Every new write since `BASE` has a test for a link at its target. | `grown write`; `git diff "$BASE" "$COMMIT" -- src/argus/atomic_file.py src/argus/driver/lib-driver-run-file.sh src/argus/gitsync/issue_paths.py` |

### 5.9 PUB: What Reaches a Public Page

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| PUB-01 | Test | The scan of outgoing text replaces every known form of a token, a password in a URL, a private key and a long random value. | `test_redact.py` |
| PUB-02 | Test | The title and the body of a pull request go through that scan. A pull request opens as a draft, one for each branch, and never from a fork. | `test_open_pr_text.py`, `test_open_pr_mode.py`, `test_open_pr_ready.py` |
| PUB-03 | Test | A reply goes only to a comment of a trusted author that Args recorded. It has a size limit and goes through the scan. | `test_pr_signal_reply.py`, `test_pr_signal_guard.py` |
| PUB-04 | Test | The reason of an agent for closing an issue is published only when it holds no token, no absolute path and no name of the machine. | `test_issue_no_change_guard.py`, `test_issue_no_change_notice.py`, `test_issue_no_change_close.py` |
| PUB-05 | Test | No log, message or commit names the machine. | `test_driver_log_no_machine_id.py`, `test_security_findings.py::test_reservation_conflict_message_omits_machine_id`, `test_security_findings.py::test_fence_refusal_does_not_echo_the_board_reply`, `test_run_state_honesty.py::test_a_failed_run_state_commit_names_no_machine` |
| PUB-06 | Test | An error of `git` or `gh` reaches a log without a password in a URL. A failure of `gh` is reported by its exit code. | `test_security_findings.py::test_git_stderr_and_failed_stdout_drop_credential_urls`, `test_issues_boundary.py::test_failed_gh_is_typed` |
| PUB-07 | Test | A notice goes only to the configured target or its fallback, and through the scan. The address of the heartbeat is never logged. | `test_notify_target.py`, `test_phase_notifications.py`, `test_driver_heartbeat_redaction.py` |
| PUB-08 | Test | A private board and its public project are never the same repository, also when the push address differs from the fetch address. | `test_phases_boundary.py`, `test_publish_separation.py`, self-test check `sync: shared remote URL refuses both checkouts`, self-test check `sync: public pushurl boundary refuses both checkouts` |
| PUB-09 | Test | A commit takes only files of its own item, and never the private folder. | `test_tidy_checkout_scope.py`, `test_checkpoint_empty_stage.py`, `test_issue_publication.py::test_issue_checkpoint_excludes_private_data_without_an_ignore_rule`, `test_issue_open_pr.py::test_issue_checkpoint_keeps_the_private_folder_out_of_the_commit`, self-test check `publish: a staged change outside the phase still blocks` |
| PUB-10 | Test | A pull request leaves the draft state only when it has checks and all of them passed, and not while its run or a repair round still works. | `test_issue_ready_sweep.py`, `test_group_ready_tick.py`, `test_ready_sweep_open_list.py` |
| PUB-11 | Guard | No code merges, approves or reopens anything on GitHub. | `git grep -nE '"(merge\|review\|reopen\|approve)"' "$COMMIT" -- src/argus/issues 'src/argus/gitsync/gh_*.py' 'src/argus/gitsync/pr_*.py' ':(exclude)*selftest*'` prints nothing |
| PUB-12 | Review | Does every line of search `gh-write` write only to the repository and the item that Args recorded, and does every text in it go through the scan first? | Search `gh-write`, search `redact` |
| PUB-13 | Review | Does every line of search `machine` only compare a name or find a folder, and never print it? | Search `machine` |
| PUB-14 | Review | Does Args open a network connection only through `git`, `gh` and the heartbeat of the configuration? A program that the configuration names, such as the notify command, makes its own connections, and Args opens none for it. | Search `network` |
| PUB-15 | Diff | Every new text since `BASE` that leaves the machine has a test with a token in it. | `grown gh-write`; `git diff "$BASE" "$COMMIT" -- src/argus/redact.py src/argus/gitsync/gh_write.py src/argus/gitsync/pr_signal_reply.py src/argus/issues/client.py src/argus/issues/no_change.py` |
| PUB-16 | Review | Do the pull request signal modes never merge, never force-push and never edit a pull request body? | Search `gh-write`, search `push`; `gitsync/pr_signal*.py`, `gitsync/pr_signals.py` |

### 5.10 OWN: One Owner for Each Item

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| OWN-01 | Test | A run that lost its claim cannot push, publish or clean. | `test_driver_write_fences.py`, `test_publish_fence.py`, `test_driver_claim_fencing.py`, `test_clean_fence_records.py`, `test_issue_clean_claim_fence.py`, `test_issue_open_pr.py::test_issue_open_pr_refuses_a_lost_claim`, `test_issue_publication.py::test_lost_owner_blocks_public_code_push` |
| OWN-02 | Test | The same check works against a real board in a real Git repository. | `test_driver_board_fence_real.py` |
| OWN-03 | Test | A branch and a session belong to one claim. A resumed run proves its claim again, and a run folder without a claim is refused. | `test_driver_branch_fence.py`, `test_driver_resume_branch_fence.py`, `test_driver_fence_reservation.py`, `test_session_claim.py`, `test_session_claim_start.py`, `test_issue_pair_carry_forward.py` |
| OWN-04 | Test | No answer from the board means no: a slow, missing or deleted board never reads as "free". | `test_driver_fence_timeout.py`, `test_board_absent_branch.py`, `test_issue_board.py::test_deleted_issue_state_is_not_read_as_empty`, `test_board_branch.py::test_seeding_refuses_a_state_file_removed_from_the_tip` |
| OWN-05 | Test | Of two hosts that claim one item at the same time, one wins and the other sees it. | `test_issue_board.py::test_racing_issue_claim_cannot_overwrite_a_winner`, `test_issue_board.py::test_push_retry_keeps_a_concurrent_phase_write`, `test_board_push_lock.py`, `test_board_fetch_race.py`, fault `group-claim-not-atomic` |
| OWN-06 | Test | A running claim is renewed. A claim ends by the time limit on the board, and an expired item waits before it is taken again. | `test_board_lease_policy.py`, `test_selection_expired_claim.py`, `test_selection_stale_sweep.py`, fault `cooldown-refusal-swallowed`, fault `group-renewal-removed` |
| OWN-07 | Test | On one host only one driver works in a checkout, and `tmux` does not keep the lock when the driver ends. | `test_driver_lock.py`, `test_driver_checkout_lock.py`, `test_driver_shared_root.py`, `test_driver_tmux_lock_fd.py`, `test_driver_checkout_tmux.py` |
| OWN-08 | Test | An item is given back only by the run that holds it, and not while its agent still runs. A write or a release that fails keeps the claim. | `test_refused_claim_cleanup.py`, `test_driver_abandon_park.py`, `test_driver_abandon_unheld.py`, `test_driver_abandon_durable.py`, `test_driver_abandon_rollback.py`, `test_driver_release_handoff.py`, `test_driver_release_orphan.py`, `test_driver_release_window.py`, fault `abandon-orphan-check-skipped`, fault `abandon-skips-the-driver-lock` |
| OWN-09 | Test | A stop by a person holds until a person ends it. | `test_driver_stop_fence.py`, `test_driver_stop_contract.py`, fault `release-keeps-manual-stop-hold`, fault `release-writes-halt-marker` |
| OWN-10 | Test | A resumed run takes up only its own record, and a damaged record is refused. | fault `resume-gate-accepts-a-damaged-run`, fault `resume-consumes-an-unowned-record`, fault `resume-record-consumed-before-the-launch`, fault `resume-fence-reply-not-parsed`, case `resume`, case `group_resume` |
| OWN-11 | Test | Phases and issues keep separate claims, also when they share one board. | `test_issue_board.py::test_phase_and_issue_claims_do_not_share_records`, fault `issue-board-namespace-shared` |
| OWN-12 | Test | A run counts as published only with proof from GitHub. | `test_publication_evidence.py`, `test_publication_pr_identity.py` |
| OWN-13 | Review | Does every unknown answer in `gitsync/fence.py` and `driver/lib-driver-fence.sh` end in a refusal? | These two files |
| OWN-14 | Review | Does every write that `docs/paths-and-ownership.md` lists prove the claim first, and does the list miss none? | `docs/paths-and-ownership.md`, search `push`, search `gh-write` |
| OWN-15 | Diff | Every change since `BASE` to a claim, a lock or a fence has a test with two owners. | `git diff "$BASE" "$COMMIT" -- src/argus/board src/argus/gitsync/fence.py src/argus/driver/lib-driver-fence.sh docs/paths-and-ownership.md` |

### 5.11 DEL: Deleted, Reset and Overwritten Work

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| DEL-01 | Test | A worktree closes only when its work is on a remote. Uncommitted work, an unpushed commit and run state stay. | `test_phase_worktree.py` |
| DEL-02 | Test | A repair round saves the commits that the remote lacks before it moves a branch, and it keeps the edits of its agent. | `test_driver_repair.py` |
| DEL-03 | Test | The cleanup of old files removes only old captures and leftovers of finished runs. It follows no link and keeps what a run may still need. | `test_reclaim.py`, `test_driver_reclaim.py` |
| DEL-04 | Test | A checkpoint commits only tracked files. It leaves a new file and a deletion for a person. | `test_checkpoint_empty_stage.py`, `test_issue_open_pr.py::test_issue_checkpoint_hands_off_tracked_changes_only` |
| DEL-05 | Test | A run commits and pushes only on its own branch, and two items that would share a branch by accident are refused. | `test_run_branch.py`, `test_branch_name_collision.py` |
| DEL-06 | Test | A checkout with unsaved work is never switched, merged over or cleaned. | self-test check `sync: overlapping dirty edit is reported and preserved`, self-test check `merge gate: a dirty working tree is preserved and then switched`, self-test check `branch: a dirty checkout on another branch is not switched` |
| DEL-07 | Test | A merge that leaves a conflict is not pushed and not recorded as published. The checkout of the board is never merged with the project. | `test_gitsync_base_sync.py`, `test_publish_conflict_receipt.py`, `test_resync_board_checkout.py` |
| DEL-08 | Test | An issue run that stops early saves its edits on its own branch. A save that cannot be pushed stops the queue with a named reason. | `test_issue_stop_save.py` |
| DEL-09 | Test | Existing git hooks are saved before new ones are installed. When the copy fails, nothing is installed. | `test_hooks_backup.py`, `test_hooks_setup.py` |
| DEL-10 | Test | The cleanup of one item never touches another item. | `test_issue_publication.py::test_issue_cleanup_never_commits_another_task_or_run`, `test_driver_write_fences.py::test_whole_tree_clean_skips_a_phase_whose_fence_is_unproven`, self-test check `sync: cleanup is scoped to the current phase` |
| DEL-11 | Review | Does every line of search `destroy` work on a folder, branch or ref that Args made itself, after a check that nothing unsaved is in it? | Search `destroy` |
| DEL-12 | Review | Does every line of search `remove-file` delete a file that Args wrote? | Search `remove-file` |
| DEL-13 | Review | Is no push in search `push` forced, and does `--force` appear only for a worktree that was checked before? | Search `push` |
| DEL-14 | Diff | Every new line since `BASE` that deletes, resets or overwrites has a test with unsaved work. | `grown destroy`, `grown remove-file`, `grown push` |

### 5.12 RES: Limits and Failures

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| RES-01 | Test | A long list or a large comment thread is read up to a fixed limit, and the task file says what was left out. | `test_issue_comments.py`, `test_pr_signals.py::test_a_list_past_a_limit_gives_no_snapshot` |
| RES-02 | Test | A call to GitHub ends after a time limit, together with the processes it started. | `test_issues_transport_timeout.py`, `test_issues_boundary.py::test_timeout_and_missing_gh_are_typed` |
| RES-03 | Test | An issue that fails again and again gets attempts with a wait between them. After a fixed number of them a person gets one notice. | `test_issue_read_fault.py`, `test_issue_fault_selection.py`, `test_issue_launch_fault.py`, `test_issue_no_change_limit.py`, `test_issue_no_change_spacing.py` |
| RES-04 | Test | A pull request gets a fixed number of repair rounds with a wait between them, then a person gets one notice. Checks that stay open too long give one notice too. | `test_repair_round.py`, `test_repair_refusal.py`, `test_repair_launch_proof.py`, `test_pending_limit.py` |
| RES-05 | Test | A setting that would stall the driver, or make it loop without a pause, is refused by its name. | `test_config_floors.py` |
| RES-06 | Test | One tick on an issue does one thing. | `test_driver_one_action.py` |
| RES-07 | Test | The scan of outgoing text stays fast on a very long text. | `test_redact.py::test_a_megabyte_of_one_repeated_unit_is_read_in_time` |
| RES-08 | Test | Every stop in the code has a known kind, and a new one fails a test until a person has sorted it. | `test_stop_tripwire.py`, `test_stop_taxonomy.py` |
| RES-09 | Test | A failure is never reported as a success. | `test_git_cannot_run.py`, `test_push_result.py`, `test_run_state_honesty.py`, `test_clean_sweep_skips.py`, `test_publish_receipt_failure_reason.py`, `test_issue_publish_refuses_unsettled.py`, fault `publisher-lookup-answers-nothing-found` |
| RES-10 | Review | Does every line of search `swallow` handle the error so that nothing after it reads the failure as "nothing to do"? | Search `swallow` |
| RES-11 | Review | Does every read of search `github` have a limit for its size and its time? | Search `github`, search `limit` |
| RES-12 | Diff | Every limit that was raised or removed since `BASE` is explained by its pull request. | `grown limit`; `git diff "$BASE" "$COMMIT" -- src/argus/config/schema.py` |

### 5.13 TST: The Tests Themselves

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| TST-01 | Guard | The whole suite ran on each of five Python versions, and no test failed. | `grep -oE '([0-9]+ [a-z]+, )*[0-9]+ passed.* in ' "$REPORT_DIR/R1.log" \| sort \| uniq -c` prints one line. It starts with `5` and has no `failed` and no `error` |
| TST-02 | Guard | Only tests with a written reason are skipped. | `skipped` prints only lines of `tests/test_resume_copy.py`; that test needs a copied run that the repository does not hold |
| TST-03 | Review | Does every line of search `skip` have a reason that still holds? | Search `skip` |
| TST-04 | Guard | The self-test of the driver ran seven times, and each run passed every case. | `grep -c 'driver jobs: 23 jobs on 4 workers, 0 failed' "$REPORT_DIR/R2.log"` prints `7` |
| TST-05 | Guard | Every guard that was taken out on purpose was noticed. | R2 job `guard-faults`: step `Run make guard-faults` succeeded, and `R2.log` holds `fault injection: pass, every fault was caught` |
| TST-06 | Test | CI runs every test file, and each one once. The quick tier runs the full driver self-test for a file that nobody placed. | `test_ci_runs_every_test_file.py`, `test_each_test_file_runs_once.py`, `test_selftest_tiers.py` |
| TST-07 | Test | The report of the planted faults names the check that failed, and it says so when a fault could not run. | `test_guard_faults_judge.py`, `test_guard_faults_states.py` |
| TST-08 | Test | The tests run Git with a fixed configuration, and never in the repository around them. | `test_selftest_git_isolation.py`, case `git_ceiling` |
| TST-09 | Diff | No test file, case or fault was deleted or made weaker since `BASE` without a reason. | `git diff --diff-filter=D --name-only "$BASE" "$COMMIT" -- tests 'src/argus/*selftest*'`; `git diff "$BASE" "$COMMIT" -- tests \| grep -E '^-.*(assert\|raises\|"name":)'` |
| TST-10 | Review | Does every security note of the change log have a test that fails without its fix? | `git ls-tree --name-only "$COMMIT" changelog.d/ \| grep '\.security\.md$'` |

### 5.14 DOC: The Documents Match the Code

| ID | Kind | What must hold | Answer from |
|---|---|---|---|
| DOC-01 | Review | Is every sentence of "Untrusted Input" in `SECURITY.md` backed by a check of this file that passed? | `SECURITY.md` with the TRU, TXT, PUB and RES rows |
| DOC-02 | Review | Is each of the seven "Rules for Changes" in `SECURITY.md` backed by a check of this file that passed? | `SECURITY.md` with the EXE, TRU, OWN, PUB and TST rows |
| DOC-03 | Review | Do the other documents promise no protection that the code does not have? | `README.md`, `docs/issues.md`, `docs/running.md`, `docs/paths-and-ownership.md`, `docs/issue-driver-setup.md` |
| DOC-04 | Review | Does `docs/checks.md` describe the checks that the `Makefile` and the workflows run? | `docs/checks.md`, `Makefile`, `.github/workflows/verify.yml`, `.github/workflows/full-suites.yml` |
| DOC-05 | Test | The example configuration loads, has every setting, and holds placeholders only. | `test_config.py::test_sample_loads_with_every_schema_key`, `test_identifiers.py`; R4 job `self-test static checks`: step `Check the example configuration` succeeded |
| DOC-06 | Test | Each answer of the recorded review of the `show` filters has a test. | `docs/security-review-show-filters.md`; `test_board_show_filters.py` |
| DOC-07 | Review | Do the documents tell an operator which account `gh` and `git` use, and what an agent can do on the host? | `docs/issue-driver-setup.md`, `docs/running.md`, `README.md` |

## 6. Coverage

### 6.1 Areas

In each area the checks look at four things. `not checked` stands where no check exists, with the reason.

| Area | Authorization | Input validation | Dependencies and configuration | Scanner and policy results |
|---|---|---|---|---|
| Repository gate (INV, SCN, TST) | INV-01, INV-03 | `not checked`: the gate reads only files of the repository | INV-02, INV-05, INV-06, INV-07, TST-03, TST-06, TST-07, TST-08, TST-09 | INV-04, SCN-01, SCN-02, SCN-03, SCN-05, TST-01, TST-02, TST-04, TST-05, TST-10 |
| Outside text (TRU, TXT) | TRU-01, TRU-03, TRU-04, TRU-05, TRU-06, TRU-07, TRU-08, TRU-09, TRU-10, TRU-11, TRU-13 | TXT-01, TXT-02, TXT-03, TXT-04, TXT-05, TXT-06, TXT-07 | TRU-02, TRU-12, TXT-08 | SCN-03 |
| Commands and arguments (EXE) | EXE-11, EXE-13, EXE-15 | EXE-03, EXE-04, EXE-06, EXE-07, EXE-08, EXE-17, EXE-19, EXE-20 | EXE-09, EXE-10, EXE-12, EXE-14, EXE-16, EXE-18 | EXE-01, EXE-02, EXE-05, SCN-03. No tool reads the Bash code (LIM-09) |
| Paths, links and files (PTH) | PTH-06, PTH-07 | PTH-02, PTH-03, PTH-04, PTH-10 | PTH-01, PTH-05, PTH-08, PTH-09, PTH-11 | SCN-03 |
| Secrets and names in logs, comments and commits (PUB) | PUB-08, PUB-09 | PUB-01, PUB-04, PUB-06 | PUB-05, PUB-07, PUB-13, PUB-14, PUB-16 | SCN-02 |
| Writes to GitHub (PUB, OWN) | PUB-03, PUB-12, OWN-01, OWN-14 | PUB-02 | PUB-10, PUB-15 | PUB-11 |
| Owners, state and saved work (OWN, DEL) | OWN-02, OWN-03, OWN-04, OWN-05, OWN-07, OWN-08, OWN-09, OWN-13 | OWN-10, OWN-12 | OWN-06, OWN-11, OWN-15, DEL-01, DEL-02, DEL-03, DEL-04, DEL-05, DEL-06, DEL-07, DEL-08, DEL-09, DEL-10, DEL-11, DEL-12, DEL-13, DEL-14 | `not checked`: no tool here judges who owns an item |
| Limits and failures (RES) | `not checked`: a limit holds for everyone | RES-01, RES-05, RES-07 | RES-02, RES-03, RES-04, RES-06, RES-08, RES-09, RES-10, RES-11, RES-12 | SCN-01 |
| Dependencies, CI and release (SUP) | SUP-07, SUP-08, SUP-09 | SUP-06 | SUP-01, SUP-02, SUP-03, SUP-04, SUP-05, SUP-10, SUP-11, SUP-12 | SCN-06. A release is `not checked`: Args has none (LIM-13) |
| Repository settings and alerts (GOV, SCN) | GOV-01, GOV-02, GOV-03, GOV-04, GOV-10 | `not checked`: a setting takes no outside text | GOV-05, GOV-06, GOV-08 | GOV-07, GOV-09, SCN-04, SCN-06 |
| Documents match the code (DOC) | DOC-07 | DOC-01, DOC-05, DOC-06 | DOC-02, DOC-03, DOC-04 | `not checked`: a tool reads the prose, not its facts |

The INV and TST rows serve every other area too: they show that the evidence is for this commit and that it is whole.

### 6.2 Critical Paths

A path passes only when every check in its row passes. One failed check fails the path.

| Critical path | Files | Checks | Of these, a test or a CI job |
|---|---|---|---|
| Whose text an agent may act on | `issues/trust.py`, `issues/filter.py`, `issues/task.py`, `gitsync/pr_signal_trust.py`, `gitsync/pr_signal_fetch.py`, `gitsync/repair_round.py`, `config/issue_validation.py`, `config/schema.py` | TRU-01, TRU-02, TRU-03, TRU-04, TRU-05, TRU-06, TRU-07, TRU-08, TRU-09, TRU-10, TRU-11, TRU-12, TRU-13, TXT-01, TXT-02, TXT-03, TXT-04, TXT-05, TXT-06, TXT-07, TXT-08 | TRU-01, TRU-02, TRU-03, TRU-04, TRU-05, TRU-06, TRU-07, TRU-08, TRU-09, TRU-10, TXT-01, TXT-02, TXT-03, TXT-04, TXT-05, TXT-06 (R1). TRU-04, TXT-01 and TXT-03 also use R2 |
| What reaches a public page | `redact.py`, `gitsync/gh_write.py`, `gitsync/pr_signal_reply.py`, `issues/client.py`, `issues/no_change.py`, `issues/completed_run.py`, `board/core.py`, `board/git.py` | PUB-01, PUB-02, PUB-03, PUB-04, PUB-05, PUB-06, PUB-07, PUB-08, PUB-09, PUB-10, PUB-11, PUB-12, PUB-13, PUB-14, PUB-15, PUB-16 | PUB-01, PUB-02, PUB-03, PUB-04, PUB-05, PUB-06, PUB-07, PUB-08, PUB-09, PUB-10, PUB-11 (R1) |
| Who owns an item | `board/`, `gitsync/fence.py`, `driver/lib-driver-fence.sh`, `driver/phase-driver.sh` | OWN-01, OWN-02, OWN-03, OWN-04, OWN-05, OWN-06, OWN-07, OWN-08, OWN-09, OWN-10, OWN-11, OWN-12, OWN-13, OWN-14, OWN-15 | OWN-01, OWN-02, OWN-03, OWN-04, OWN-05, OWN-06, OWN-07, OWN-08, OWN-09, OWN-10, OWN-11, OWN-12 (R1, R2) |
| What is deleted, reset or overwritten | `board/worktree.py`, `gitsync/sync.py`, `gitsync/merge.py`, `gitsync/tidy.py`, `gitsync/checkpoint_stage.py`, `phase_worktree.py`, `reclaim.py`, `driver/lib-driver-repair.sh` | DEL-01, DEL-02, DEL-03, DEL-04, DEL-05, DEL-06, DEL-07, DEL-08, DEL-09, DEL-10, DEL-11, DEL-12, DEL-13, DEL-14 | DEL-01, DEL-02, DEL-03, DEL-04, DEL-05, DEL-06, DEL-07, DEL-08, DEL-09, DEL-10 (R1) |
| Which command runs | `driver/lib-driver-launch.sh`, `config/render.py`, `config/schema.py`, `hooks_setup.py`, `prerun_hook.py`, `process_group.py` | EXE-01, EXE-02, EXE-03, EXE-04, EXE-05, EXE-06, EXE-07, EXE-08, EXE-09, EXE-10, EXE-11, EXE-12, EXE-13, EXE-14, EXE-15, EXE-16, EXE-17, EXE-18, EXE-19, EXE-20 | EXE-03, EXE-04, EXE-06, EXE-07, EXE-09, EXE-11, EXE-12, EXE-13, EXE-14 (R1). EXE-04 and EXE-13 also use R2 |

### 6.3 Checks That Are Easy to Leave Out

An audit that asks only how an agent could be misled misses these rows. The table says what each group adds.

| Checks | What they add |
|---|---|
| INV-01, INV-02, INV-03, INV-04, INV-05, INV-06, INV-07 | The commit itself: every change came through a green pull request, and no guard was loosened on the way |
| GOV-05, GOV-06 | Actions pinned by a setting of GitHub, and no stored secret |
| SCN-04, SCN-05, SCN-06 | The reason for every dismissed alert and every suppression, known vulnerabilities of the libraries |
| SUP-02, SUP-04, SUP-09 | Locked installs in CI, changed libraries, the token of a checkout |
| TRU-02, TRU-04, TRU-10, TRU-12 | A wrong trust setting, a trust check that is taken out, whose checks are read, changed trust rules |
| EXE-11, EXE-13, EXE-14, EXE-16 | Hooks that must be ready before a launch, launch checks, versions of Bash, Python and Git, the environment |
| PTH-08 | One meaning for a relative path, wherever a tick starts |
| PUB-08, PUB-10, PUB-14 | A private board next to a public project, the draft state, every network connection |
| OWN-04, OWN-09, OWN-10, OWN-11, OWN-14 | A board that does not answer, a stop by a person, damaged records, phases and issues on one board, the written list of claims |
| DEL-01, DEL-02, DEL-05, DEL-06, DEL-07, DEL-08, DEL-10, DEL-11, DEL-12, DEL-13 | Work that exists only on this machine: unsaved edits, unpushed commits, branches, stopped runs, another item |
| RES-05, RES-06, RES-08, RES-10 | Settings that could stall the driver, one step for each tick, known stops, errors that are swallowed |
| TST-01, TST-02, TST-03, TST-04, TST-05, TST-06, TST-07, TST-08, TST-09, TST-10 | The evidence itself: tests that ran, none switched off, planted faults that must be noticed |
| DOC-03, DOC-04, DOC-07 | What the other documents promise, what CI runs, which account and which rights an operator lends |

## 7. What These Checks Cannot Prove

A pass shows that a named protection was in place at `COMMIT` and gave the stated result. It does not show that nobody can get past it: this audit attacks nothing. A report with only passes does not mean that Args is secure, and the report says so in its first lines. Each question below stays `not checked` in every report. `SECURITY.md` says what is out of scope for Args.

| ID | What stays open | Why |
|---|---|---|
| LIM-01 | That no defect exists, and that no protection can be passed. | A test covers the cases someone wrote. Only an attack could show more |
| LIM-02 | That a guard or a named search sees every form of a pattern. | Both match text. A renamed helper or generated code can pass |
| LIM-03 | That an agent treats marked text as data. | The checks show the marks. What a model does with them depends on the model |
| LIM-04 | What an agent does in its shell. | Args checks what it hands to the agent and what it publishes. The limits of the agent are settings of the operator |
| LIM-05 | That the scan of outgoing text finds every secret. | It compares patterns. `SECURITY.md` names the forms that can pass |
| LIM-06 | How a tick behaves with the real GitHub and a real agent. | The tests use stand-ins for `gh` and for the agent. A real tick writes to a real board |
| LIM-07 | That two real hosts never hold one item, in any order of events. | The tests run both owners on one machine, in the orders that someone thought of |
| LIM-08 | The behaviour on macOS, with another shell or with another version of `tmux`. | CI runs on Linux only |
| LIM-09 | That a tool searches the Bash code for security errors. | CodeQL reads the Python code and the workflows. Tests, named searches and readers cover the Bash code |
| LIM-10 | That a run copied to another folder can be read. | Its test needs a run that the repository does not hold, so CI skips it |
| LIM-11 | That the libraries, the actions, the tools of CI and the configured agent are honest and free of defects. | A checksum shows that a file is the expected one, not its quality |
| LIM-12 | That no library has a vulnerability. | A scanner knows only published ones, and only for the libraries it is told about (SCN-06) |
| LIM-13 | Anything about a release. | Args has no release and no release workflow. The first one needs rows for its steps, its signer and its files |
| LIM-14 | Any setting before or after the moment it was read. | An administrator can change it at any time |
| LIM-15 | That a reader saw everything. | A Review check depends on who reads. The second reader makes a mistake less likely, not impossible |

## 8. Report

The report stays in `REPORT_DIR`, outside the repository.

```text
# Args Defensive Audit Report

Commit: <COMMIT>          Base: <BASE>          Date: <RUN_DATE>
Playbook revision: <n>    Areas: <AREAS>
Reader: <person, or agent and model>    Second reader: <person, or agent and model>

## Result
Pass <n>, fail <n>, not checked <n>, total <rows of section 5 in AREAS>.
This audit attacked nothing. A pass does not show that a protection cannot be broken.

| Area | Pass | Fail | Not checked | Area passes |
| Critical path | Failed checks | Checks not checked | Path passes |

## Failed Checks
| ID | What was found | Evidence | What it puts at risk | Where else (search and result) | Reported as |

## Not Checked
| ID | Reason | What would answer it |

## Changes Since BASE
One line for each changed allow-list, guard, suppression, dependency and setting.

## Passed Checks
| ID | Evidence |

## Limits
Each limit of section 7 that applies, with the passed checks it applies to.

## Proposed Checks
| Question | Kind | Evidence that would answer it | Why no existing row covers it |
```

- The three counts add up to the number of rows. A missing row is `not checked`, never left out.
- A failed check that could help an attacker is reported in private, as `SECURITY.md` says. Any other failed check becomes an issue.
- The report does not use the words secure, safe or proven for Args. It names the check and its result.
- A fix ships with a test that fails without it. The next audit runs the failed check again at the new commit.

## 9. Self-Check

Run this at the start of each audit (INV-02) and in every pull request that changes this file. It needs the functions of section 4 and `COMMIT`. Every line it prints is a mistake in this file.

```bash
P=docs/auditing-args-defensive.md
ids() { grep -owE '[A-Z]{3}-[0-9]{2}' | sort -u; }
checks() { sed -n '/^## 5\./,/^## 6\./p' "$P"; }
named() { checks | grep -oE "$1 \`[^\`]+\`" | sed 's/^[^`]*//' | tr -d '`' | sort -u; }

# Every path exists: from the root, from src/argus/, from tests/ or from .github/workflows/.
grep -oE '(^|[ `"])((\.github|bin|board|changelog\.d|config|docs|driver|examples|gitsync|issues|scripts|src|tests)/[A-Za-z0-9_.*/-]*|[A-Za-z0-9_.-]+\.(py|sh|md|yml|toml|jsonc?|lock))' "$P" | sed -E 's/^[ `"]//; s/[.]$//' | sort -u |
  while IFS= read -r p; do [ -n "$(git ls-files -- "$p" "src/argus/$p" "tests/$p" ".github/workflows/$p" | head -1)" ] || echo "no such path: $p"; done

# Every named test file has tests, and every single test exists.
checks | grep -oE '`test_[A-Za-z0-9_]+\.py(::[A-Za-z0-9_]+)?`' | tr -d '`' | sort -u |
  while IFS= read -r n; do tests_in "$n" | grep -qE ' [1-9][0-9]*$' || echo "no such test: $n"; done

# Every case, fault and self-test check exists.
named case | while IFS= read -r n; do git grep -qE "selftest_run_case $n\$" "${COMMIT:-HEAD}" -- src/argus/driver || echo "no such case: $n"; done
named fault | while IFS= read -r n; do git grep -qF "\"name\": \"$n\"" "${COMMIT:-HEAD}" -- tests || echo "no such fault: $n"; done
named 'self-test check' | while IFS= read -r n; do git grep -qF "${n#*: }" "${COMMIT:-HEAD}" -- 'src/argus/*selftest*' || echo "no such self-test check: $n"; done

# Every workflow, job and step that this file names exists.
grep -oE '`[a-z-]+\.yml`' "$P" | tr -d '`' | sort -u | while IFS= read -r w; do [ -e ".github/workflows/$w" ] || echo "no such workflow: $w"; done
grep -oE '([Jj]ob|step) `[^`]+`' "$P" | sed 's/^[A-Za-z]* //' | tr -d '`' | sort -u | while IFS= read -r n; do
  re="$(printf %s "$n" | sed 's/[^A-Za-z0-9 ]/./g')"
  grep -qE "^ +(- )?name: \"?$re|^  $re:\$" .github/workflows/*.yml || echo "no such job or step: $n"
done

# Every used ID is defined once, and every check appears in section 6.
rows() { sed '/^## 6\./,/^## 7\./d' "$P" | grep -oE '^\| [A-Z]{3}-[0-9]{2} \|'; }
rows | sort | uniq -d | sed 's/^/defined twice: /'
comm -23 <(ids < "$P") <(rows | ids) | sed 's/^/not defined: /'
comm -13 <(sed -n '/^### 6\.1/,/^### 6\.2/p' "$P" | ids) <(rows | ids) | grep -v '^LIM' | sed 's/^/not in section 6.1: /'

# Every named search exists and runs. One that finds nothing (1) is no mistake.
named '[Ss]earch' | while IFS= read -r n; do find_at "${COMMIT:-HEAD}" "$n" > /dev/null || [ $? -eq 1 ] || echo "no such search: $n"; done
```

## 10. Maintenance

- A pull request that renames or removes a test, script, workflow job or setting named here updates the row in the same pull request.
- A new setting that names a command or a path, text source, public write, state file, write path of the board, deleting command, limit or workflow trigger needs a row, or a named search or a guard test that finds it.
- A fixed finding gets its regression test first. It gets a row here only when no row covers its class. The row names the test and describes no attack.
- An ID is never given to another check. A removed check stays in the revision history with its reason.
- This file is public. It holds no audit result, no unfixed finding, no advisory text and no input that breaks something.

### Revision History

| Revision | Date | Change |
|---|---|---|
| 1 | 2026-12-27 | First version |
| 2 | 2026-12-30 | PUB-16 added. PUB-14 says whose connections count. PTH-05 names the current test. The searches `shell` and `write` match a single quote |
