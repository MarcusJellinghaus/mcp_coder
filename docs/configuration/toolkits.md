# Toolkits

Workflows never name tools: they request `action@depth` (`format`, `check` or
`test`) from the configured toolkit. Two toolkits ship: `mcp-tools-py` (Python,
`PythonToolkit`) and `command` (any stack; runs the project's own commands).

mcp-coder's side of the interface and how to write a toolkit:
[Toolkit interface](../architecture/toolkit-interface.md).

## Configure a toolkit

Add the `[tool.mcp-coder.toolkit]` table with one `toolkit` line, in
`pyproject.toml` or a root `mcp-coder.toml` (any repo).

Python:

```toml
[tool.mcp-coder.toolkit]
toolkit = "mcp-tools-py"
```

Any other stack:

```toml
[tool.mcp-coder.toolkit]
toolkit = "command"
```

`toolkit = "command"` alone is not enough: the [command toolkit](#command-toolkit)
also needs its `[tool.mcp-coder.toolkit.command]` step tables for the actions
and depths its [bindings](#bindings) request (with the default bindings more
than `format`, e.g. `test@quick` / `test@unattended`), or `mcp-coder verify`
fails and actions return `error`. Start from the [npm example](#npm).

- Full configs: [Examples](#examples).
- No table, or a table without `toolkit`, is a config error (how it surfaces:
  [below](#toolmcp-codertoolkit)); its message carries the two snippets above
  and a link to this section.
- Check the setup with `mcp-coder verify`.

## [tool.mcp-coder.toolkit]

| Key | Default | Meaning |
|-----|---------|---------|
| `toolkit` | required | Entry-point name in the `mcp_coder.toolkits` group: `mcp-tools-py` or `command` |
| `bindings` | see [Bindings](#bindings) | The requests each workflow step makes |
| `params` | — | Per-action tables (`params.<action>`, with optional `<depth>` sub-tables that override them) passed to the toolkit and validated against its schema. With both shipped toolkits any key under `params` is an error, and so is an action the toolkit doesn't declare; empty tables pass |
| `[tool.mcp-coder.toolkit.<toolkit>]` | — | The configured toolkit's own section |

Rules:

- Location: `pyproject.toml`, else a root `mcp-coder.toml`. Both defining the
  table is an error.
- Any other key is an error, including a section for a toolkit that isn't the
  configured one, e.g. a leftover `[tool.mcp-coder.toolkit.command]` after
  switching.
- A table without `toolkit` is the [no-toolkit error](#configure-a-toolkit).
- `format`, `check` and `test` are reserved keys; using one is a config error.

A config error surfaces as follows:

- Workflows that run the format pre-flight at entry stop: create-plan,
  implement, rebase, fix_ci and review; check-branch-status only in `--fix`
  mode with failed CI; fix_conflict only in its LLM-rebase fallback, which is
  then refused.
- `mcp-coder verify` shows an error Toolkit row and fails.
- LLM grant resolution and prompt-slot resolution log a warning and fall back:
  no grants, default slots.

## Bindings

`[tool.mcp-coder.toolkit.bindings]` maps each workflow entry to the requests it
makes.

| Entry | Default | Accepts | Used by |
|-------|---------|---------|---------|
| `implement_task` | `check@quick` | `check`, `test` | implement, after each task |
| `implement_final` | `check@standard`, `test@quick` | `check`, `test` | implement, after the last task (gate) |
| `commit` | `format@apply` | `format` (not `format@check`) | formatting before commits: create-plan, implement (tasks, task tracker preparation, finalisation), rebase, review, CI fix, and the rescue commit after a check-stage abort |
| `rebase` | `check@standard`, `test@unattended` | `check`, `test` | `mcp-coder rebase`: after the rebase, plus a baseline for a request with findings |
| `rebase_automated` | `check@standard`, `test@unattended` | `check`, `test` | automated rebases: the review and fix_conflict rebase fallback; checks as for `rebase` |

Rules:

- An entry's list replaces its default entirely; `[]` disables the entry.
  Unknown entries are an error. Requests are lowercase `action@depth`.
- Rebase requests run in binding order, the next only when the previous is
  clean. A request's baseline runs (at the pre-rebase commit) only when it has
  findings.
- `commit` runs only when `format_code` is on (the default). `format_code` is
  read from `pyproject.toml` or `mcp-coder.toml`
  ([Project config](project-config.md)).
- Depth fallback: an undeclared `quick` / `standard` / `full` runs the nearest
  lower declared one of these three (logged); anything else undeclared is
  `error`.
- `mcp-coder verify`:
  - calls the toolkit's `verify()` for every action a non-empty binding
    requests and the toolkit declares (`format` only while `format_code` is
    on). An undeclared requested action gets only an error depth row;
  - shows an ok row for each declared depth a binding runs (fallback
    included), naming those bindings;
  - adds a row per requested depth the toolkit doesn't declare: a warning
    naming the lower depth that runs, else an error;
  - command toolkit only: warns about a declared depth that is "not requested
    by any binding", that "no binding can request", or that is "unused while
    format_code is off", and warns about `test` steps without a JUnit report.
- When `verify()` returns for two or more actions, the items they all return
  are shown once, directly under the Toolkit row; any other `check` / `test`
  `error` item is shown as a warning. With only one returning action, every
  item keeps its severity. A `verify()` that raises is an error for `format`,
  a warning for `check` / `test`.
- `[tool.mcp-coder.implement] check_type_hints` is retired; `mcp-coder verify`
  warns about a leftover key, and fails on `false` while an implement binding
  still requests `check@*`. To skip the checks, set the bindings, e.g.
  `implement_task = []`, `implement_final = ["test@quick"]`.

### Step-to-request table

| Workflow step | Binding run | Default requests | Bash grant scope |
|---|---|---|---|
| Implement, after each task | `implement_task` | `check@quick` | task session: `implement_task` and `implement_final`; fix turns: `implement_task` |
| Implement, after the last task | `implement_final` | `check@standard`, `test@quick` | fix turns: `implement_final` |
| Implement finalisation | none | — | `implement_final` |
| Formatting before commits (only while `format_code` is on): create-plan's plan commit, implement's task tracker preparation, after each task, after the final checks and finalisation, rebase after each regression-fix attempt, review rounds and its whole-tree round-log flush, CI fix, the rescue commit after a check-stage abort | `commit` | `format@apply` | no LLM session |
| `mcp-coder rebase` | `rebase` | `check@standard`, `test@unattended` | regression-fix turns: `rebase`; conflict turns: no Bash grants |
| Automated rebase | `rebase_automated` | `check@standard`, `test@unattended` | regression-fix turns: `rebase_automated`; conflict turns: no Bash grants |
| CI fix turn (implement, fix_ci, review rounds, `mcp-coder check branch-status --fix`) | none | — | `implement_final` |
| Every other session: review's reviewer and supervisor sessions, create_plan, create-pr, review-plan, commit messages, implement's task-tracker prep, the CI analysis turn, the PR-description refresh, verify's LLM test, icoder (including its env setup), prompt | none | — | no toolkit grants |

- No toolkit grants: Bash is off for the session (`build_cli_command` adds it
  only with grants), so the repo's own Bash rules don't apply either. This
  applies to mcp-coder's own Claude sessions; vscodeclaude's interactive
  session runs under the repo's Claude settings.
- Review fix turns run in the reviewer session, which has no toolkit grants: with a command
  toolkit the reviewer prompt's `[check_instructions]` slot is empty, so review fixes run no
  checks there; CI runs them after the push.
- CI fix turns get the `implement_final` grants, which are exact argv strings: with a command
  toolkit the only test command the session may run is the whole `test@quick` suite, so the
  CI Fix prompt's "do not run the full test suite" cannot be followed there — the session
  either runs that suite or no tests; CI runs them after the push.
- A request that falls back grants the lower depth's steps.
- The Bash grant scope column applies to the command toolkit; mcp-tools-py
  passes no per-session `Bash(...)` grants.
- Every other commit runs without formatting, e.g. `mcp-coder commit`,
  create-pr's cleanup commit, review's scoped round-log commit, and the
  git-only rebase step's line-ending renormalize commit.

## Required MCP servers

- Required: `mcp-workspace`, plus every server named by an `mcp__<server>__`
  prefix in the configured toolkit's `llm_permissions` (all actions). With
  `mcp-tools-py` that adds `mcp-tools-py`; the `command` toolkit adds none. A
  toolkit that fails to load leaves only `mcp-workspace`.
- `mcp-coder verify` (provider `claude`) lists each required server with its
  `claude mcp list` status; a required server missing from that output is
  `not listed` and fails `verify`. icoder shows the same list in its banner
  and `/info`.
- A non-Python repo drops `mcp-tools-py` from its `.mcp.json`: every server in
  `.mcp.json` is still fatal at session start if it can't run.

## mcp-tools-py

- Installed by the `python` extra: `pip install "mcp-coder[python]"`. Without
  it, `toolkit = "mcp-tools-py"` is a config error with the hint
  `pip install --upgrade "mcp-coder[python]"` (if the entry point is still
  missing, reinstall the tool env).
- Settings in `[tool.mcp-tools-py]`: `formatter`, `<tool>-timeout`
  (e.g. `pytest-timeout`), `check-timeout`, `script-directories`.
  `script-directories` lists folders of scripts that get the formatter, ruff,
  pylint and mypy, but not vulture, bandit, deptry, coverage or pytest; it needs
  mcp-tools-py with #308 (earlier versions ignore it). The toolkit section
  `[tool.mcp-coder.toolkit.mcp-tools-py]` takes
  [`external-markers`](https://github.com/MarcusJellinghaus/mcp-tools-py/blob/main/docs/pyproject-configuration.md#toolmcp-codertoolkitmcp-tools-py-external-markers--testunattended-exclusions),
  which replaces the markers `test@unattended` excludes — unset = the default
  list, `[]` = exclude nothing, entries are bare marker names; it needs
  mcp-tools-py with #344 (earlier versions ignore it).
- pytest, pylint, mypy and deptry run in `VIRTUAL_ENV`'s interpreter, else
  mcp-coder's own (`sys.executable`); a `VIRTUAL_ENV` without an interpreter is
  `error`. The other tools run from mcp-tools-py's own environment.

As of mcp-tools-py's `toolkit.py`, `toolkit_checks.py`, `toolkit_pytest.py` and
`utils/project_config.py`, which are authoritative:

| Action | Depth | Runs | Default timeout |
|--------|-------|------|-----------------|
| `format` | `apply`, `check` | the configured formatter | — |
| `check` | `quick` | mypy, ruff | mypy, pylint 600 s; others 120 s |
| | `standard` | same as `quick` | |
| | `full` | + pylint, vulture, lint-imports, tach, bandit, deptry | |
| `test` | `quick` | pytest without the registered markers ending in `integration` (`error` if the marker list can't be read; unfiltered if none is registered); not affected by `external-markers`: a listed marker not ending in `integration` still runs here | 300 s |
| | `unattended` | one pytest run per marker group, each without the excluded markers (default: `claude_cli_integration`, `copilot_cli_integration`, `langchain_integration`, `llm_integration`, `jenkins_integration`, `install_integration`; overridden by `external-markers`); `strict_markers=false`; an invalid `external-markers` → `error`, no tests run | 1800 s per run |
| | `standard` | pytest, unfiltered | 1800 s |
| | `full` | pytest with coverage | 1800 s |

No tests collected → `skipped`. Timeout overrides: `<tool>-timeout`, then
`check-timeout`, take precedence over these defaults.

MCP tools: rebase sessions get mcp-tools-py's MCP tools through mcp-coder's
generated allowlist unless `--settings` replaces it. Every other session gets
them only from its Claude settings (by default the target's
`.claude/settings.local.json`).

## Command toolkit

The `command` toolkit runs the project's own commands for the `format`, `check`
and `test` actions, so any stack (npm, Rust, Java, …) can run these workflow
actions through it. Support for non-Python stacks is experimental:
[What is supported](../repository-setup/README.md#what-is-supported). Each step
runs its `argv` directly, without a shell, in the project directory. Its own settings live in `[tool.mcp-coder.toolkit.command]`;
a full config is in the [npm example](#npm).

### Config reference

#### Defaults

Apply to every step; a step can override `parser`, `exit_codes` and `timeout`.

| Key | Default | Meaning |
|-----|---------|---------|
| `llm_permissions` | `"bash"` | `"bash"`: Claude sessions get an exact `Bash(...)` grant per step and can re-run it. `"none"`: no grants; the LLM only sees results in the fix prompt |
| `parser` | `"exit-code"` | `"exit-code"` or `"junit"` |
| `exit_codes` | `{ 0 = "ok", 1 = "findings" }` | Maps exit codes to `ok`, `findings`, `skipped` or `error`. Keys are single codes or inclusive ranges `N-M`, e.g. `{ 0 = "ok", 1-125 = "findings" }`. A code no key matches is `ok` if it is `0`, else `error` |
| `timeout` | `600` | Seconds per step, positive integer. A timeout is `error` |
| `<action>.<depth>` | — | Ordered list of steps |

Rules:

- Action keys are only `format`, `check` and `test`; any other top-level key is
  an error. Depth names are free (`quick`, `standard`, `full`, `apply`,
  `unattended`, `mutation`, …).
- An undeclared `quick` / `standard` / `full` request runs the nearest lower
  declared one of these three, `error` if none is lower.
- `exit_codes` keys may not overlap: two keys sharing a code (`1 = …` and
  `1-125 = …`) are an error.
- Exit codes are 8-bit on POSIX, so a tool exiting with a count of 256 exits
  `0`. On Windows it stays 256 and falls outside `1-125`, so it is `error`.
  Windows crash codes (`0xC…`) are written in decimal, e.g. `3221225477`.
- A `format.apply` step's exit code 1 maps to `findings` by default, which fails
  formatting: implement's task and final-check commits fail; create-plan, task
  tracker preparation, finalisation, rebase, review, CI fix and the rescue
  commit log a warning and carry on. Set `exit_codes` for `apply` to match the
  formatter.

#### Step fields

| Field | Required | Meaning |
|-------|----------|---------|
| `argv` | yes | Non-empty list of strings; no shell. Also the source of the step's grant |
| `name` | no | Label in logs, fix texts and the fallback finding key. Default: `argv` joined by spaces |
| `parser` | no | Overrides the default parser |
| `exit_codes` | no | Replaces the default table — no merge; an unlisted `0` is still `ok` |
| `timeout` | no | Overrides the default timeout |
| `report` | with `junit` | JUnit XML file written by the step, relative to the project and inside it. Required with `parser = "junit"`, not allowed otherwise |

Rules:

- An `argv[0]` containing `/` (on Windows also `\`) is path-like: absolute is
  used as-is, relative is resolved against the project directory, not the
  process's working directory.
- A bare name is looked up in the absolute entries of `PATH` only; empty and
  relative entries are skipped, so the working directory is never searched.
- On POSIX a candidate must be an executable file.
- All steps of a depth run in order. The worst status wins
  (`error` > `findings` > `ok` > `skipped`) and findings are concatenated.
- Tools that exit with their finding count need a range, e.g.
  dependency-cruiser:

  ```toml
  { argv = ["npm", "run", "arch"], exit_codes = { 0 = "ok", 1-125 = "findings" } }
  ```

  - dependency-cruiser exits with its error count (plus stale baseline entries
    whose severity is `error`) only with the `err`, `err-long`, `null`,
    `teamcity` and `azure-devops` reporters.
  - It also exits `1` when it crashes, so `1` can't tell a crash from one
    finding.

### Parsers

- `exit-code`: a `findings` status gives one finding keyed by the step's label.
  Rebase can then only tell "failed before / after", and logs that regression
  detection is degraded.
- `junit`: the `report` file is deleted before the step runs and read only when
  the exit code maps to `findings`. One finding per failed or errored test case,
  keyed `classname::name`. A missing or unreadable report is `error`; a report
  without failed cases falls back to the `exit-code` finding.

The fix prompt gets, per failing step, the label, any JUnit failure messages and
the last 200 lines of stdout followed by stderr.

### LLM access

- **Grants are exact.** Each step grants `Bash(<argv joined by single spaces>)`.
  Extra arguments, added flags or changed spacing are denied, so the prompt
  tells the LLM to run each command unchanged. With `llm_permissions = "none"`
  there are no grants.
- **Which sessions.** The sessions and their grant scopes are in the
  [Step-to-request table](#step-to-request-table). The re-run list in the
  prompt lists exactly the granted commands. Other sessions keep Bash off.
  Copilot and Langchain get no grants and log a warning once when grants are
  dropped.
- **Read-only commands.** Once Bash is on, Claude Code auto-approves read-only
  commands (e.g. `ls`, `cat`) without a grant; see
  [Claude Code's docs](https://code.claude.com/docs). Nothing that writes runs
  without one.
- **Project grants merge in.** `Bash(...)` rules in the project's
  `.claude/settings.local.json` are added to the session's grants.
- **Bash timeout.** The LLM's Bash tool has its own timeout; see
  [Claude Code's docs](https://code.claude.com/docs). Steps that run longer
  can't be re-run by the LLM; their results still reach it through the fix
  prompt.

### Errors

- The format pre-flight at workflow entry reports global problems (unknown
  keys, bad defaults, bad `llm_permissions`) and problems in `format` steps,
  including an `argv[0]` that can't be found.
- `mcp-coder verify` reports the same, and also runs `verify()` for the
  requested and declared `check` and `test` actions (their errors show as
  warnings when two or more actions return). It shows an ok row per declared
  depth a binding runs, a row per requested depth that isn't declared, and,
  for the command toolkit, warns about declared depths that are not
  requested, that no binding can request, or that are unused while
  `format_code` is off. Details: [Bindings](#bindings).
- `mcp-coder verify` warns about each `test` step whose parser is not `junit`:
  its failures come back as one finding per step instead of one per failing
  test. The hint points to the [npm example](#npm). The warning doesn't fail
  verify.
- At run time a malformed `check` or `test` step still makes its depth return
  `error`, naming the problem.
- A global problem fails closed: no grants, and every request returns `error` —
  even when formatting is off and nothing else runs `verify`.
- An argument is shell-safe only if `shlex.quote` leaves it unchanged and it has
  no comma, on every platform. A non-shell-safe argument is a warning, not an
  error: the step runs, but without a grant.

### Windows

- An `argv[0]` whose extension is in `PATHEXT` is used as-is. Otherwise each
  `PATHEXT` extension is tried in `PATHEXT` order (default
  `.COM;.EXE;.BAT;.CMD`), so `npm` finds `npm.cmd` and `./mvnw` finds
  `mvnw.cmd`. An extensionless file alone is not found.
- `.sh` scripts can't run without a shell; call them through an interpreter
  that is on `PATH`, or use another script type.
- cmd.exe re-parses the arguments of `.cmd` files (such as `npm.cmd`); avoid
  arguments with `&`, `|`, `^`, `%` or quotes.
- Backslash paths (`C:\tools\lint.exe`, `scripts\lint.py`) are never shell-safe,
  so such steps get no grant. Forward-slash paths (`scripts/lint.py`) are fine.

## Examples

### Python

`pyproject.toml`:

```toml
[tool.mcp-coder.toolkit]
toolkit = "mcp-tools-py"

# Optional: turn the implement gate off
[tool.mcp-coder.toolkit.bindings]
implement_final = []

[tool.mcp-tools-py]
formatter = "ruff"
```

### npm

`mcp-coder.toml` in the project root:

```toml
[tool.mcp-coder.toolkit]
toolkit = "command"

[tool.mcp-coder.toolkit.command]
llm_permissions = "bash"
parser = "exit-code"
exit_codes = { 0 = "ok", 1 = "findings" }

[tool.mcp-coder.toolkit.command.format]
apply = [ { argv = ["npm", "run", "format"] } ]

[tool.mcp-coder.toolkit.command.check]
quick    = [ { argv = ["npm", "run", "typecheck"] },
             { argv = ["npm", "run", "lint"] } ]
standard = [ { argv = ["npm", "run", "check"] } ]

[tool.mcp-coder.toolkit.command.test]
quick      = [ { argv = ["npm", "run", "test"], parser = "junit", report = "reports/junit.xml" } ]
unattended = [ { argv = ["npm", "run", "test:ci"], parser = "junit", report = "reports/junit.xml" } ]
```

Claude sessions get grants such as `Bash(npm run lint)`, `Bash(npm run typecheck)`
and `Bash(npm run test)`.

- Every `parser = "junit"` step (`test` and `test:ci`) must run a reporter that
  writes `reports/junit.xml`. The toolkit deletes the report before each step
  and reports a missing one as `error`, so failing tests would show as
  `error`, not `findings`.
- vitest: add a `junit` reporter writing `reports/junit.xml` next to the
  default reporter, e.g.
  `--reporter=default --reporter=junit --outputFile.junit=reports/junit.xml`
  (not verified against vitest).
- Gitignore `reports/`: mcp-coder stages all changes when it commits, and its
  clean-tree checks ignore only `uv.lock`.

The `test.unattended` depth is what both rebases request (bindings `rebase` and
`rebase_automated`: `check@standard`, `test@unattended`). Declare it with tests
that need no interaction or external services.

#### Formatting off

To skip formatting before commits, and the format check of the pre-flight at
workflow entry, either turn `format_code` off (in `pyproject.toml` or
`mcp-coder.toml`):

```toml
[tool.mcp-coder]
format_code = false
```

or empty the `commit` binding:

```toml
[tool.mcp-coder.toolkit.bindings]
commit = []
```

In both cases leave out the `format` table: otherwise, with the command
toolkit, `mcp-coder verify` warns about the declared `format.apply` ("unused
while format_code is off" or "not requested by any binding").
