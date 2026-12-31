<p align="center"><img src="docs/assets/banner.jpg" alt="Args" width="100%"></p>

# Args

Args is an unattended phase driver for developers who run coding-agent pipelines without a person at the keyboard. A tick selects one work item, reserves it on the shared Git board, launches the pipeline in tmux, watches the run, and publishes the result.

## Install

With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install git+https://github.com/agentmemoir/args@v0.2.0
```

With pip, inside a virtual environment:

```sh
pip install git+https://github.com/agentmemoir/args@v0.2.0
```

Releases are published on [GitHub](https://github.com/agentmemoir/args/releases).

Args needs Bash 4.4 or newer, Git, tmux, and Python 3.11 or newer. macOS ships Bash 3.2 as `/bin/bash`, so install a newer one (for example `brew install bash`) and put it first on PATH. The publisher uses the `gh` you configure; notifications are optional.

Then check your configuration:

```sh
args --config ~/etc/project-args.jsonc --check
```

<p><img src="docs/assets/demo.gif" alt="Terminal: make example-check prints the Args readiness report; the next_phase and coordination self-tests pass." width="816"></p>

A blocked or failed run writes a halt marker, and a later tick checks published work before it starts more. When a phase's remedy loop runs out of rounds with findings still open, that run ends `remedy_escalated`, records the open findings for a person, and releases its claim, so the line continues to the next phase.

## Quickstart

The repository ships a worked example, so you can read a real readiness report before you write a configuration of your own:

```sh
git clone https://github.com/agentmemoir/args.git
cd args
make example-check
# → prints the readiness report for examples/args-config.jsonc
```

`make example-check` loads the bundled configuration and runs the readiness report. Exit status is the verdict. It needs no Glide installed, because the report only asks whether the configured command resolves.

## Why Args?

Reach for Args when you already run a coding-agent pipeline and want the work to move without a person at the keyboard. It owns the loop around your pipeline: picking the next item, holding a claim so two machines never run the same item, watching for a stall, and publishing the finished branch. Your pipeline, its stages, and its hooks stay project content, so Args needs no project `scripts/` folder.

## Documentation

Full documentation is in [`docs/`](docs/README.md). Beyond a plain run, the modes are `--check`, `--dry-run`, `--self-test`, `--stop`, `--release`, `--resume [NUMBER]`, `--session NUMBER FILE`, `--merge-check-only`, and `abandon NUMBER [--reason TEXT]`.

| I want to… | Go to |
|---|---|
| Install, run, and use the modes and the one-run override flags | [docs/running.md](docs/running.md) |
| Configure a tick | [docs/configuration.md](docs/configuration.md) |
| Understand run directories, the board, and reservation groups | [docs/paths-and-ownership.md](docs/paths-and-ownership.md) |
| Map the program files | [docs/program-files.md](docs/program-files.md) |
| Work the GitHub issue source | [docs/issues.md](docs/issues.md) |
| Run the checks | [docs/checks.md](docs/checks.md) |
| Follow a worked example | [examples/README.md](examples/README.md) |

## Contributing and license

PRs are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems through [SECURITY.md](SECURITY.md). Args carries the [Apache License 2.0](LICENSE).
