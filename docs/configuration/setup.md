# Project setup

Each repo declares how it is set up in `[tool.mcp-coder.setup]`. One command runs
it, the same way on Windows, macOS and Linux:

```bash
mcp-coder setup --project-dir <dir> [--refresh | --check] [--skip-overrides]
```

Flags and exit codes: [below](#flags-and-exit-codes).

Callers pass only these flags, so setup changes land in mcp-coder alone:

- VSCodeClaude session launcher: `--refresh`, before the session env is built
  ([coordinator and VSCodeClaude](../coordinator-vscodeclaude.md#session-lifecycle)).
- Linux Jenkins templates (create-plan, implement, review-plan,
  review-implementation, fix-ci, fix-conflict, analyse-issue,
  analyse-issue-auto, create-pr): right after
  `git pull`. A failure moves the issue to its failed label and stops the run.
  create-plan runs setup on `main`, before the plan branch is checked out;
  analyse-issue and analyse-issue-auto run on `main` throughout.
  The coordinator test template runs setup first and stops if it fails.
- Windows Jenkins templates (all workflows and the coordinator test): `--refresh`, before the workflow command. A workflow's failure moves the issue to its failed label and stops the run.

`mcp-coder install` is unchanged; it also builds tool envs and stays Python-only.

## Flags and exit codes

- `--project-dir PATH`: the project to set up (default: current directory). Need not be a git repository.
- `--refresh`: pass `--refresh` to uv in the `python` built-in, bypassing cached git clones.
- `--check`: report whether setup is current against the setup record, and whether a Claude settings file overrides a launcher variable; runs no step. Together with `--refresh` it is an argparse error (exit 2).
- `--skip-overrides`: skip the `[tool.mcp-coder.install-from-github]` step in the `python` built-in. With `--check`, the flag is compared against the record, and the printed update command repeats it.

Steps run in order; the first failure stops the run. In a git repository, setup also fails when it changed tracked files or created untracked files that are not ignored. Exits 0 on success, 1 on a missing project directory, an invalid setup table, a failed step or changed files.

With `--check` the exit codes mean something else:

- `0`: setup is current (or the project has no setup steps) and no Claude settings problem.
- `10`: warnings only: setup is outdated or there is no setup record (the reason and a copy-paste `mcp-coder setup` command are printed); a missing project directory, an invalid setup table, a `check` command that cannot start or times out; an unreadable Claude settings file.
- `11`: a Claude settings file sets `VIRTUAL_ENV` or an `MCP_CODER_*` launcher variable in its `env` block ([details](../environments/environments.md#claude-settings-must-not-set-launcher-variables)). Outranks `10`; checked even when the project directory or the setup table is broken.

The launchers compare these codes exactly; any other code (a traceback, an argparse error) means the check could not run.

## Location

- `pyproject.toml`, else a root `mcp-coder.toml`. Both defining the table is an
  error.
- The rule applies per table: `[tool.mcp-coder.toolkit]` and
  `[tool.mcp-coder.setup]` may live in different files.

## Schema

```toml
[tool.mcp-coder.setup]
steps = [
  { builtin = "python" },
  { name = "frontend", argv = ["npm", "ci", "--prefix", "frontend"], timeout = 900 },
]
```

| Key | Required | Meaning |
|-----|----------|---------|
| `steps` | yes | Ordered list of step tables. `[]` = nothing to do. The only key of the table |
| `argv` | one of `argv` / `builtin` | Non-empty list of strings, run directly in the project directory; no shell |
| `builtin` | one of `argv` / `builtin` | Name of a built-in step: `python` |
| `name` | no | Label in logs and errors. Default: the built-in name, else `argv` joined by spaces |
| `timeout` | no, `argv` only | Seconds, positive integer, default `1800`. On a `builtin` step it is an error |
| `inputs` | no, `argv` only | Non-empty list of relative file paths inside the project, hashed by `setup --check`. On a `builtin` step it is an error |
| `check` | no, `argv` only | Non-empty list of strings: a command run by `setup --check` in the project directory; exit 0 = current. On a `builtin` step it is an error |

Loading is strict: an unknown key, a wrong type, or a step with both or neither
of `argv` and `builtin` is an error naming the file, the step and the key. An
`inputs` path that is absolute (leading `/` or `\`, or a drive letter, on every
OS) or leaves the project is an error.

An older mcp-coder rejects `inputs` and `check` as unknown keys: upgrade the
tool envs before a target repo uses them.

Steps run in order; the first failure stops the run and `setup` exits non-zero.

## Default

| Table | `pyproject.toml` | Steps |
|-------|------------------|-------|
| present | any | the table's `steps` |
| absent | yes | `[{ builtin = "python" }]` |
| absent | no | none; logged as nothing to do |

## Built-in `python`

- Today's `mcp-coder install <dir> --source local --local-path <dir> --use-sync`,
  run in-process: a `uv.lock`-honoring install into `<dir>/.venv`.
- Applies the `[tool.mcp-coder.install-from-github]` overrides (skipped with
  `--skip-overrides`), `[tool.mcp-coder.install]` `extras` and
  `post_install_checks`, all read from `pyproject.toml`. `--refresh` is passed on.
- With no extras declared (no `--extras`, no `[tool.mcp-coder.install] extras`),
  `dev` is requested when the project may define it: no `pyproject.toml`, a
  `[project]` with a static `dev` extra or `dynamic` listing
  `optional-dependencies`, or a uv workspace root. Otherwise plain `uv sync`;
  it installs a `dev` dependency group when uv's default groups include it.
  A packaged project without `[project]` (`[build-system]`, `[tool.poetry]`,
  `setup.py`, `setup.cfg` with `[metadata]`/`[options]`) still gets `dev` and
  fails: declare its extras.
- The editable install (`uv pip install -e <dir> --no-deps`) at the end is
  skipped, with a log line, for `[tool.uv] package = false`, and without
  `[project]` for a workspace root or a project that is not packaged. With
  `[project]` but no `[build-system]` it is tried; a failure is logged and
  setup continues.
- uv install/sync commands are retried once, after 10 s, on a transient PyPI network
  error or a uv-cache "Access is denied" — only when stderr is not a terminal (e.g. Jenkins).
- Steps after it run with the project venv's bin directory first on `PATH` and
  `VIRTUAL_ENV` set to `<dir>/.venv`; their `argv[0]` is resolved against that
  `PATH`.
- Run `setup` from the tool env, never from the project's own `.venv`: on
  Windows `uv sync` rewrites the running executable.

## `argv[0]` resolution

Same rules as the command toolkit:
[step fields](toolkits.md#step-fields) and [Windows](toolkits.md#windows). One
config works on every OS: on Windows `./mvnw` finds `mvnw.cmd` and `npm` finds
`npm.cmd`; with no `PATHEXT` match the step is not found.

## Changed files

In a git repository, setup fails when it changed tracked files or created
untracked, non-ignored files, since workflows would commit them. The error names
the files. Files already dirty before setup are not checked. Outside a git
repository the check is skipped with a log line.

- **Python repos must track or ignore `uv.lock`.** `uv sync` creates a missing
  `uv.lock` and rewrites a stale one, which fails setup.
- **Use lockfile-frozen commands**, which fail instead of rewriting the lockfile:
  `npm ci`, `cargo … --locked`, `pnpm install --frozen-lockfile`,
  `yarn install --frozen-lockfile`.

## Setup record

`setup` keeps a record of the last successful run in `.mcp-coder/setup.json`.

- Deleted at the start of every run that has steps; written only after every
  step and the changed-files check passed.
- Not written, with a warning, when `.mcp-coder/setup.json` is not gitignored or
  the gitignore probe fails. Written in a directory that is not a git repository.
- Content: per step, a hash of its definition (`name`, `timeout` and
  `--refresh` left out; `--skip-overrides` only in the `python` step) and a hash
  of each input file, taken after the steps ran. The `python` built-in's inputs
  are `pyproject.toml` and `uv.lock`; a missing file hashes as `absent`.

## Is setup current?

`mcp-coder setup --check` compares the project against the setup record and
runs no step. Stages, cheapest first; the first reason found wins:

1. Record: missing or unreadable → "no setup record". When the record is
   missing because `.mcp-coder/setup.json` is not gitignored, the message says
   so and names the line to add to `.gitignore` (`/.mcp-coder/*`) before
   running setup.
2. Step list: a step definition changed, or a step was added or removed →
   "setup steps changed".
3. `python` built-in: `<dir>/.venv` has no interpreter → "environment missing".
4. Inputs: an input file's hash differs from the record → "`<path>` changed".
   The `python` built-in's inputs are `pyproject.toml` and `uv.lock` (when
   present; a missing file hashes as `absent`).
5. Checks: each step's `check` command, in step order.

- A project with no steps is current.
- `check` runs with the same `PATH` overlay as the steps (the project venv
  first after the `python` built-in). Its output is shown only when it fails.
  It has a fixed 60 s timeout, not the step's `timeout`.
- The `python` built-in's environment check is the interpreter test above, not
  `uv sync --check`: the `install-from-github` overrides replace locked
  packages, so `uv sync --check` would report a correct venv as outdated.
- The launchers and `verify` check without `--skip-overrides`. After a setup
  run with `--skip-overrides` they report "setup steps changed".
- `--check` also scans the Claude settings files for an `env` block that sets
  a launcher variable (`VIRTUAL_ENV`, `MCP_CODER_*`), even when the project
  directory is missing or the setup config fails to load
  ([details](../environments/environments.md#claude-settings-must-not-set-launcher-variables)).

Exit codes of `--check` (the launchers compare them exactly):

| Code | Meaning |
|---|---|
| `0` | Setup current, no Claude settings problem |
| `10` | Warnings only: outdated, no setup record, missing project directory, invalid setup config, a `check` command that cannot start or times out, an unreadable Claude settings file |
| `11` | A Claude settings file overrides a launcher variable; outranks `10` |

## Environment

- `setup` sets `UV_GIT_SHALLOW=0` for its steps unless the caller already set it,
  so the `install-from-github` overrides resolve. Callers don't need to set it.
- Non-Python repos have no project venv, so `VIRTUAL_ENV` is unset in sessions
  and Jenkins runs. Their `.mcp*.json` must not reference `${VIRTUAL_ENV}`.

## Subdirectories

There is no per-step `cwd`. Point the tool at the subdirectory with its own flag:
`npm ci --prefix frontend`, `./mvnw -f backend/pom.xml …`,
`cargo fetch --locked --manifest-path crates/app/Cargo.toml`.

## Check the config

`mcp-coder verify` shows a `Setup` row in its PROJECT section. It loads the
config strictly, resolves every `argv[0]` and `check[0]`, then runs the same
check as `mcp-coder setup --check` (which may run `check` commands, never a
setup step). The row's summary ends with the setup state:

- `current`; `outdated: <reason>` and `no record` are warnings.
- A config error or an unresolvable `argv[0]` or `check[0]` is an error
  (exit 1).
- An unresolvable `argv[0]` or `check[0]` after the `python` built-in is only a
  warning while `<dir>/.venv` has no interpreter: setup hasn't run yet, and the
  built-in may install it.
- A declared input file that does not exist is a warning.
- A `check` command that cannot start is an error; one that times out is a
  warning.

Example: `Setup [WARN] 1 step(s) from mcp-coder.toml; outdated: package-lock.json changed`.

The Claude settings scan of `setup --check` shows up in the same section as
`Claude settings` rows: `[ERR]` per overridden launcher variable (fails
verify), `[WARN]` per unreadable settings file.

## Examples

### TypeScript (npm)

`mcp-coder.toml` in the project root:

```toml
[tool.mcp-coder.setup]
steps = [
  { name = "deps", argv = ["npm", "ci", "--no-audit", "--no-fund"], inputs = ["package-lock.json", "package.json"], check = ["npm", "ls", "--all"] },
]
```

`npm ls --all` catches a `node_modules` that is missing packages or no longer
satisfies the declared dependency ranges. It does not catch a lockfile change
that stays within those ranges; only the input hashes catch that.

### Java (Maven wrapper)

```toml
[tool.mcp-coder.setup]
steps = [ { name = "deps", argv = ["./mvnw", "-B", "-DskipTests", "test-compile"] } ]
```

### Java (Gradle wrapper)

```toml
[tool.mcp-coder.setup]
steps = [ { name = "deps", argv = ["./gradlew", "--no-daemon", "testClasses"] } ]
```

On Windows these find `mvnw.cmd` and `gradlew.bat`; commit both wrapper scripts.

### Rust

```toml
[tool.mcp-coder.setup]
steps = [ { name = "deps", argv = ["cargo", "fetch", "--locked"] } ]
```

### Python plus frontend

`pyproject.toml`:

```toml
[tool.mcp-coder.setup]
steps = [
  { builtin = "python" },
  { name = "frontend", argv = ["npm", "ci", "--prefix", "frontend"] },
]
```

Toolchains (Node, JDK, Rust) are the machine's or Docker image's job; setup does
not install them.
