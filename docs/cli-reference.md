# CLI Reference

What each `mcp-coder` command is for, when to run it by hand, and what it does to your repository and issues.

For the complete option list of any command, run `mcp-coder <command> --help`. This page documents only what `--help` cannot say: purpose, prerequisites, behaviour, label effects and examples. A test (`tests/docs/test_cli_reference.py`) fails when a command is missing here, a table description drifts from the CLI, or a flag mentioned on this page does not exist.

`mcp-coder help` prints the same command overview grouped by category.

## Command List

### Setup

| Command | Description |
|---------|-------------|
| [`init`](#init) | Initialize project: create config, deploy Claude skills and agents, write .mcp-file-access |
| [`install`](#install) | Install mcp-coder into a target environment |
| [`setup`](#setup-1) | Set up the project as declared in [tool.mcp-coder.setup] |
| [`verify`](#verify) | Check config, git, GitHub, Jenkins, Claude CLI, LLM provider and MCP servers |

### Background development

Automated stages, normally dispatched by the coordinator. See the [Development Process](processes-prompts/development-process.md).

| Command | Description |
|---------|-------------|
| [`analyse-issue`](#analyse-issue) | Analyse a GitHub issue and rewrite its body in the review layout |
| [`create-plan`](#create-plan) | Generate implementation plan for a GitHub issue |
| [`review-plan`](#review-plan) | Run automated review of an implementation plan |
| [`implement`](#implement) | Execute implementation workflow |
| [`rebase`](#rebase) | Automatically rebase the current branch onto its base branch |
| [`review-implementation`](#review-implementation) | Run automated review of an implementation |
| [`create-pr`](#create-pr) | Create pull request with AI-generated summary |
| [`fix-conflict`](#fix-conflict) | Rebase onto base branch to resolve a merge conflict |
| [`fix-ci`](#fix-ci) | Run the CI auto-fix loop to resolve a failing PR |
| [`coordinator`](#coordinator) | Monitor GitHub issues and dispatch automated workflows |
| [`watch`](#watch) | Watch issues' builds and labels until something needs a look |

### Interactive development

| Command | Description |
|---------|-------------|
| [`icoder`](#icoder) | Interactive terminal chat for LLM-assisted coding |
| [`vscodeclaude launch`](#vscodeclaude-launch) | Launch VSCode/Claude session for issues |
| [`vscodeclaude status`](#vscodeclaude-status) | Show current VSCode/Claude sessions |
| [`hub`](#hub) | Open the hub window over all configured repos |

### Tools

| Command | Description |
|---------|-------------|
| [`prompt`](#prompt) | Send prompt to configured LLM |
| [`commit`](#commit) | Auto-generate commit message using LLM |
| [`check branch-status`](#check-branch-status) | Check branch readiness status and optionally apply fixes |
| [`check file-size`](#check-file-size) | Check file sizes against maximum line count |
| [`gh-tool checkout-issue-branch`](#gh-tool-checkout-issue-branch) | Checkout or create a branch linked to a GitHub issue |
| [`gh-tool set-status`](#gh-tool-set-status) | Update GitHub issue workflow status label |
| [`gh-tool merge-pr`](#gh-tool-merge-pr) | Squash-merge an issue's PR if nothing blocks it |
| [`gh-tool epic-run-hook`](#gh-tool-epic-run-hook) | Allow hook of the epic-run-operator agent: decide one tool call from stdin |
| [`gh-tool get-base-branch`](#gh-tool-get-base-branch) | Detect base branch for current feature branch |
| [`gh-tool define-labels`](#gh-tool-define-labels) | Sync workflow status labels to GitHub |
| [`gh-tool issue-stats`](#gh-tool-issue-stats) | Display issue statistics by workflow status |
| [`git-tool compact-diff`](#git-tool-compact-diff) | Generate compact git diff suppressing moved-code blocks |
| [`config get`](#config-get) | Print readable config.toml values with their source |
| [`issue-timeline`](#issue-timeline) | Print an issue's timeline as text or JSON |

## Global Options

```bash
mcp-coder --version                    # Show version information
mcp-coder --log-level LEVEL            # DEBUG, INFO, OUTPUT, WARNING, ERROR or CRITICAL; default OUTPUT, INFO for coordinator
mcp-coder help                         # Categorized command overview
```

OUTPUT is the default level. Which level each kind of line uses: [Logging](architecture/logging.md).

## Common Options

Most commands share a few options. Their exact spelling is in each command's `--help`; this section explains how they behave.

- **`--project-dir PATH`**: the repository to act on (default: current directory). Always pass it when the shell is not inside the checkout, for example on a build server.
- **`--llm-method METHOD`**: `claude`, `copilot` or `langchain`. Without it, the `MCP_CODER_LLM_PROVIDER` environment variable, then `[llm] default_provider` in `config.toml`, then `claude` apply.
- **`--mcp-config PATH`** and **`--settings PATH`**: on the commands that run an agent session, such as `prompt`, `implement` and the reviews (check a command's `--help`). Defaults and resolution: [`[mcp]`](configuration/config.md#mcp) and [`[claude]`](configuration/config.md#claude).

First-time setup: [Repository Setup](repository-setup/README.md).

### Issue label and comment flags

The workflow commands `implement`, `create-plan`, `review-plan`, `review-implementation`, `create-pr` and `fix-ci` accept `--update-issue-labels` / `--no-update-issue-labels` (move the issue's status label on success or failure) and `--post-issue-comments` / `--no-post-issue-comments` (comment on the issue when the workflow fails).

Resolution order: the flag, then `update_issue_labels` / `post_issue_comments` in the matching `[coordinator.repos.*]` section of `config.toml` (matched by the checkout's git remote URL; both are `true` unless the section sets them to `false`), then `false` for a checkout with no matching section. The coordinator does not pass the flags; the executor reads them from its own `config.toml`. See [Configuration](configuration/config.md#coordinatorrepos).

---

## Commands

### init

Create the user config file (if missing), deploy the bundled Claude Code resources (skills, knowledge base and agents) into `.claude/` of the project, add the VSCodeClaude entries to the project's `.gitignore`, gitignore its session logs (`/.mcp-coder/*`, `/logs/`), and set up the `.mcp-file-access` rules file with `.scratch/` gitignored.

```bash
mcp-coder init [--project-dir PATH] [--just-skills] [--update [--dry-run]]
```

Details: [CLI command details](cli-details.md#init).

---

### install

Install mcp-coder into a target environment: create `<target>/.venv`, install mcp-coder from git, PyPI or a local checkout, apply the sibling-package overrides and report the installed versions. Python packages only; staging `.mcp.json` or `.claude/` is the caller's job.

```bash
mcp-coder install TARGET [OPTIONS]
```

Options that need explaining:

- `--source {git,pypi,local}`: where to install mcp-coder from (default `git`; `--ref` picks the branch, tag or sha).
- `--local-path PATH`: local checkout; required for `--source local`. It also selects which `pyproject.toml` is read for the extras policy and the GitHub overrides (default: `<target>`).
- `--extras EXTRAS`: for example `dev` or `dev,mlflow`; `""` for none. Default: `[tool.mcp-coder.install] extras` from the pyproject.toml at `--local-path`, else `dev`; with `--source local --use-sync`, plain `uv sync` when the project is known not to define `dev` ([details](configuration/setup.md#built-in-python)).
- `--use-sync`: for `--source local`, use the `uv.lock`-honoring sequence; the editable install is skipped when the project is not a package ([details](configuration/setup.md#built-in-python)). Requires `target == --local-path`.
- `--check`: dry run, prints every command without executing it.

After the version report, install runs the `[tool.mcp-coder.install] post_install_checks` declared in the pyproject.toml at `--local-path`. Any failing check fails the install; `--check` only prints them.

uv install/sync commands are retried once, after 10 s, on a transient PyPI network error or a uv-cache "Access is denied" — only when stderr is not a terminal (e.g. Jenkins).

```bash
# GitHub HEAD, siblings pinned from a checkout
mcp-coder install ~/mcp-coder-env --source git --local-path ~/src/mcp_coder

# Editable install of a local checkout
mcp-coder install ~/src/mcp_coder --source local --local-path ~/src/mcp_coder
```

See the [Installation Guide](getting-started/installation.md) for which form to pick.

---

### setup

Run the project's setup steps: the ordered `steps` list of `[tool.mcp-coder.setup]` in `pyproject.toml` (else root `mcp-coder.toml`), each a command line or a built-in. Without the table, a project with a `pyproject.toml` gets the `python` built-in: a local, `uv.lock`-honoring install into `<project>/.venv`.

```bash
mcp-coder setup [--project-dir PATH] [--refresh | --check] [--skip-overrides]
```

Flags, exit codes and schema: [Project setup](configuration/setup.md).

---

### verify

Check the whole local setup in one report. Run it after editing `config.toml` and after setting up a repository.

```bash
mcp-coder verify [OPTIONS]
```

Report sections, checks and options: [CLI command details](cli-details.md#verify).

---

### analyse-issue

Analyse a GitHub issue, rewrite its body in the issue-conversation layout (upper part for you, original idea kept verbatim, lower part for the LLM) and set `status-11q:issue-your-turn` with the open questions. The coordinator dispatches it for `status-11:issue-analysis-bot` only with `issue_conversation = true` (set by the `/analyse` GitHub command), and as `analyse-issue-auto` (with `--auto-approve`) for `status-11a:issue-analysis-auto-bot` (set by `/analyse_auto`); otherwise run it by hand.

```bash
mcp-coder analyse-issue ISSUE_NUMBER [OPTIONS]
```

- **`--auto-approve`**: approve the issue (`status-02`, or `status-01b` with an open native blocker) when no open questions remain and every approval condition holds; otherwise `status-11q` with the reason in the summary comment ([conditions](processes-prompts/processes/11-automated-issue-analysis.md#analyse_auto)).
- **Accepted statuses**: the issue must be open and at `status-01:created`, `status-01b:analysed-awaiting-blocker`, `status-11:issue-analysis-bot`, `status-11i:issue-analysing`, `status-11a:issue-analysis-auto-bot`, `status-11ai:issue-analysing-auto`, `status-11q:issue-your-turn` or one of the `status-11f*` failure labels. The run sets `status-11i:issue-analysing` while it works, `status-11ai:issue-analysing-auto` with `--auto-approve`.
- **Config**: `update_issue_labels` and `post_issue_comments` must be on for the repository (`[coordinator.repos.*]` in `config.toml`); otherwise the command refuses to start. It has no flags to switch them on.
- **Checkout**: a clean working tree is not required; the summary comment says when the checkout changed during the run.
- **Exit codes**: `0` when the body was rewritten, and also when nothing was written because the body changed during the run (a "please run again" comment is posted), the issue was closed or its status changed. `1` for a refused start (wrong status, closed issue, config off) or a failed run (a `status-11f*` label and a comment).

See [Automated issue analysis](processes-prompts/processes/11-automated-issue-analysis.md).

```bash
mcp-coder analyse-issue 123
mcp-coder analyse-issue 123 --project-dir /path/to/project
mcp-coder analyse-issue 123 --auto-approve
```

---

### create-plan

Generate an implementation plan for a GitHub issue: a summary and step files in `pr_info/`.

```bash
mcp-coder create-plan ISSUE_NUMBER [OPTIONS]
```

Normally dispatched by the coordinator for `status-02:awaiting-planning`. See [Plan creation](processes-prompts/processes/02-plan-creation.md).

On an untrusted issue body it logs a warning and still runs. See [Issue body trust](repository-setup/github.md#issue-body-trust).

```bash
mcp-coder create-plan 123
mcp-coder create-plan 456 --update-issue-labels --post-issue-comments
mcp-coder create-plan 789 --project-dir /path/to/project
```

---

### review-plan

Run an automated review of the implementation plan on the current branch. The issue number is derived from the branch (no positional argument).

```bash
mcp-coder review-plan [OPTIONS]
```

A multi-round loop pairs a fresh reviewer session each round with a persistent supervisor session (rounds cap: 5) and ends in a 3-way decision: **success** advances the issue to `status-05:plan-ready`; **needs-human** routes to `status-04:plan-review` for the interactive supervisor; **error** sets a `status-14f-*` failure label. Each round appends to `pr_info/plan_review_log_{n}.md`. The coordinator dispatches it only with `auto_review_plan = true`; otherwise run it manually.

```bash
mcp-coder review-plan
mcp-coder review-plan --update-issue-labels --post-issue-comments
```

---

### implement

Execute the implementation workflow: read the tasks from `pr_info/TASK_TRACKER.md` and implement them step by step, running the quality checks and committing after each step.

```bash
mcp-coder implement [OPTIONS]
```

Normally dispatched by the coordinator for `status-05:plan-ready`. See [Implementation](processes-prompts/processes/05-implementation.md).

```bash
mcp-coder implement
mcp-coder implement --update-issue-labels --post-issue-comments
mcp-coder implement --llm-method langchain --mcp-config .mcp.linux.json
mcp-coder implement --mcp-config .mcp.json --settings .claude/settings.local.json
```

---

### rebase

Rebase the current feature branch onto its base branch, resolving conflicts with LLM assistance where needed. `review-implementation` and `fix-conflict` run a git-only rebase first and fall back to this LLM rebase on a conflict or failed rebase, passing the detected base explicitly; that automated rebase runs the `rebase_automated` binding, `mcp-coder rebase` the `rebase` binding.

```bash
mcp-coder rebase [OPTIONS]
```

The base branch is auto-detected. A base named in the issue's `### Base Branch` section is used as-is, but only when the issue body is trusted (see [Trust and Validation](repository-setup/github.md#trust-and-validation)); otherwise detection falls back. A base found from an open PR, git merge-base or the default branch is accepted automatically only when it is `main` or `master`; otherwise pass `--base-branch`. The command fails if the base does not exist on origin.

The checks after the rebase are the binding's requests (by default, both rebases test at `test@unattended`); see [Bindings](configuration/toolkits.md#bindings). Their timeouts, and the interpreter tests run in, come from the toolkit: [mcp-tools-py](configuration/toolkits.md#mcp-tools-py), [command toolkit](configuration/toolkits.md#defaults). A failing request also runs at the pre-rebase commit as a baseline, so only new failures count. While a baseline runs, the folder shows the pre-rebase commit; edits to tracked files in that time are lost.

```bash
mcp-coder rebase
mcp-coder rebase --base-branch develop
```

---

### review-implementation

Run an automated review of the implemented code on the current branch. The issue number is derived from the branch (no positional argument).

```bash
mcp-coder review-implementation [OPTIONS]
```

A multi-round loop pairs a fresh reviewer session each round with a persistent supervisor session (rounds cap: 5), applies fixes via MCP edit tools, and re-runs the shared rebase and CI steps between rounds. The rebase gate falls back to the [LLM rebase](#rebase) when the git-only rebase hits a conflict or fails, and hands off to a human (with the LLM rebase's reason in the comment) only if that fails too. It ends in a 3-way decision: **success** advances the issue to `status-08:ready-pr`; **needs-human** routes to `status-07:code-review` for the interactive supervisor; **error** sets a `status-17f-*` failure label (`status-17f-ci:code-review-ci-fix-needed` when CI is still red at the rounds cap, or when the branch moved during a CI fix: the comment's Category line names the cause; check the new commit on the branch, then set `status-17:code-review-bot`).

Two gates can also fail the run before it advances: `status-17f-tasks:code-review-open-tasks` when `## Tasks` in `pr_info/TASK_TRACKER.md` still has unchecked items (recover with `/implementation_finalise`), and `status-17f-ci-unknown:code-review-ci-unknown` when the final gate cannot prove CI green because the status is pending, not configured, unknown or unavailable (recover with `/check_branch_status`). Each round appends to `pr_info/implementation_review_log_{n}.md`. The coordinator dispatches it only with `auto_review_implementation = true`; otherwise run it manually.

```bash
mcp-coder review-implementation
mcp-coder review-implementation --update-issue-labels --post-issue-comments
```

---

### create-pr

Create a pull request with an AI-generated summary of the changes. Rebases first when the branch is behind its base.

```bash
mcp-coder create-pr [OPTIONS]
```

**Prerequisites:** clean working directory; all tasks complete in `pr_info/TASK_TRACKER.md`; on a feature branch (not main); GitHub credentials configured.

**Post-creation checks.** Once the PR exists, `create-pr` polls its `mergeable_state` (one rebase-and-push on `dirty`), then waits for the CI run of the pushed HEAD without fixing anything. The outcome sets the final label: `status-10:pr-created`, `status-71:merge-conflict` (still conflicting; picked up by `fix-conflict`) or `status-81:failing-ci`. The checks also run with `--no-update-issue-labels`; the outcome is then only logged, and a still-conflicting PR exits 1 because nothing hands it to `fix-conflict`. If the branch already has an open PR, `create-pr` resumes at these checks instead of creating a new one.

**Description refresh.** If the post-creation rebase pushed new commits, the PR title and body are regenerated from the compact branch diff (closing references kept). This is best-effort and never changes the label or exit code. `fix-ci` refreshes the same way when its fixes pushed commits.

**Auto-merge.** `--auto-merge` / `--no-auto-merge` (default: the repo's `auto_merge` flag, else off). When on and CI is green on HEAD, the PR is squash-merged after the description refresh → `status-99:merged`, or `status-99f:merge-failed` with a comment when GitHub refuses. An open code-scanning alert blocks the merge (→ `status-10:pr-created`), and so does a failed alert check (→ `status-99f` with a comment); skipped alerts (403/404) merge with a warning. An unresolved review thread or a standing changes-requested review, by any author, blocks the merge too (→ `status-10:pr-created`, exit 0); an unreadable review state → `status-10:pr-created` with a comment, exit 1. Same flag and outcomes on `fix-ci` and `fix-conflict`; caveats in [Auto-merge](configuration/config.md#auto-merge).

**Exit codes** (create-pr, fix-ci, fix-conflict): 0 for `status-99`, `status-10`, `status-81`, and for `status-71` once create-pr has written it; 1 for `status-74` and `status-99f`, and for a create-pr run that leaves a still-conflicting PR with no label written.

```bash
mcp-coder create-pr
mcp-coder create-pr --update-issue-labels --post-issue-comments
mcp-coder create-pr --auto-merge
```

---

### fix-conflict

Rebase a PR onto its base branch to resolve a merge conflict. Jenkins-dispatched for `status-71:merge-conflict` (see [PR follow-up](processes-prompts/processes/71-pr-follow-up.md)); normally run by the coordinator, not by hand.

```bash
mcp-coder fix-conflict [--project-dir PATH] [--llm-method METHOD] [--mcp-config PATH] [--settings PATH] [--auto-merge | --no-auto-merge]
```

Runs a git-only rebase first. On a conflict or failed rebase it falls back to the [LLM rebase](#rebase), then pushes with a plain push. The LLM session uses least-privilege rebase permissions; `--settings` overrides them (there is no settings auto-detection). It then re-reads the PR's `mergeable_state` (polling every 5 s, up to 30 s, while GitHub reports `unknown`) and sets the label itself:

- settled and not `dirty`, or still `unknown` after a successful rebase → `status-10:pr-created`;
- `dirty` after a successful rebase and push (the base moved during the run) → one more round (rebase, checks, push), then the verdict again;
- no open PR, but a merged PR found by head commit → `status-99:merged`, exits 0, no auto-merge; with no issue number in the branch name → a warning, no label, exits 0;
- still conflicting (`dirty`) after the second round, no open and no merged PR found, or still `unknown` after a failed rebase or push → `status-74:pr-merge-conflict` with a "Fix Conflict Failed" comment (verdict, rebase reason, LLM rebase reason, base, conflicting and uncommitted files). When the checks could not run or still fail after the LLM rebase, the verdict says so instead of naming a conflict. Exits 1.

If the rebase stops because `origin/<branch>` has commits this checkout does not have, the "Fix Conflict Failed" comment gains a next step. On the settled-state path, where no verdict comment is posted, a separate comment gives the same reason and next step. The label and exit code do not change.

With `--auto-merge`, the success path then waits for CI on HEAD and squash-merges → `status-99:merged` / `status-99f:merge-failed` (see [create-pr](#create-pr)).

Crashes are caught by `run_guarded()`, which comments and sets `status-73:merge-conflict-failed`.

---

### fix-ci

Run the CI auto-fix loop on a PR with failing CI. Jenkins-dispatched for `status-81:failing-ci` (see [PR follow-up](processes-prompts/processes/71-pr-follow-up.md)); normally run by the coordinator, not by hand.

```bash
mcp-coder fix-ci [OPTIONS]
```

Reuses the same `check_and_fix_ci` loop as `implement`. CI passing returns the issue to `status-10:pr-created`; with `--auto-merge`, it squash-merges instead → `status-99:merged` / `status-99f:merge-failed`, or `status-81:failing-ci` if CI on HEAD turns out red (see [create-pr](#create-pr)). Exhausted fix attempts, an LLM timeout, an unavailable MCP server or a branch that moved during the fix post a comment (the Category line gives the reason) and set `status-84:pr-ci-failed`. For a moved branch, check the new commit on the branch, then set `status-10:pr-created`. Unexpected crashes are caught by `run_guarded()`, which comments and sets `status-83:ci-fix-failed`.

---

### coordinator

Monitor GitHub issues and dispatch workflows (create-plan, implement, create-pr, and the optional review-plan, review-implementation, analyse-issue and analyse-issue-auto — the last two for `status-11` / `status-11a` with `issue_conversation` on) as Jenkins jobs, based on each issue's status label. It also checks open PRs and routes merge conflicts, failing CI, code-scanning alerts and review comments — only while the repo's executor job has capacity; `vscodeclaude launch` no longer runs these checks. Repositories come from `[coordinator.repos.*]` in `config.toml`; Jenkins access from `[jenkins]`.

```bash
mcp-coder coordinator (--all | --repo REPO_NAME) [OPTIONS]
```

- `--all` processes every configured repository; `--repo NAME` one (the section name under `[coordinator.repos.*]`). They are mutually exclusive.
- `--dry-run` runs a real Jenkins build of the executor job against `--branch-name`, without touching GitHub issues or labels. It needs `--repo` and `--branch-name`, and is the recommended first-run check for a newly configured repository. `--log-level-coordinator` sets the log level of the `mcp-coder` commands in that test script (default `DEBUG`).
- `--force-refresh` bypasses the GitHub cache. See `cache_refresh_minutes` in the [Configuration Guide](configuration/config.md).
- Issues with an untrusted body are skipped (no comment, no label change). See [Issue body trust](repository-setup/github.md#issue-body-trust).
- The eligible issues of all repositories are dispatched from one list in reverse pipeline order (closest to done first).
- A build starts only while the executor job has no build waiting for an agent, with `dispatch_delay_seconds` between starts. See [Jenkins Setup → Executor Capacity Gate](repository-setup/jenkins.md#executor-capacity-gate) and the [Configuration Guide](configuration/config.md#coordinator).
- A wrong `executor_job_path` (missing, unreadable, or a folder) ends the run with one error line, exit 1.
- `--all` skips the run (one line, exit 0) on a low GitHub budget or during a rate-limit pause, as saved by the last run; `--repo` and `--force-refresh` never skip. See [`coordinator --all` slowdown](coordinator-vscodeclaude.md#coordinator---all-slowdown).

See [Jenkins Setup](repository-setup/jenkins.md) for the required permissions and credentials, and [Coordinator and VSCodeClaude](coordinator-vscodeclaude.md).

```bash
mcp-coder coordinator --all
mcp-coder coordinator --repo mcp_coder
mcp-coder coordinator --dry-run --repo mcp_coder --branch-name main
mcp-coder coordinator --all --force-refresh
```

---

### watch

Watch issues' Jenkins builds and GitHub labels, print one line per event, and end with one `RESULT:` line when something needs a look. Read-only: it never changes GitHub, Jenkins or sessions. Covers the executor jobs (`executor_job_path`) of the repos with a `[coordinator.repos.*]` section. Specification: [watch contract](hub/watch-contract.md).

```bash
mcp-coder watch [--issue N | --issues LIST] [--epic N] [--repo NAME] [OPTIONS]
mcp-coder watch --follow FILE [--important-only]
```

| Mode | Option | Ends on |
|---|---|---|
| issue | `--issue N` | the issue's first result |
| issues | `--issues 43,owner/repo#12` | the first entry's result; results name their entries |
| epic | `--epic N` | the epic done; other results are `EVENT:` lines; never ends on a Jenkins outage |
| all builds | none of the above | the first result of any executor build |

- A bare `N` is in the repo of `--repo` (section name or `owner/repo`), else of the current folder's git remote. `--repo` needs `--issue`, `--issues` or `--epic`.
- `--idle MINUTES` (20): nothing running and no label holding the watch → `idle`. `--stall MINUTES` (60): a running build without log output → `stalled`. `--report MINUTES` (120): a build still running → `heartbeat`.
- `--since MINUTES|HH:MM[:SS]` (not with `--issue`) also reports failures since then. `--watch-only` reports only what happens after start.
- Failed and stalled builds' logs are saved to `--log-dir` (default `.scratch`). `--output FILE` also writes stdout to FILE, which must not exist.
- `--epic N` keeps its run folder `.scratch/epic_run_<N>/` (an epic in another repo than the git remote: `.scratch/epic_run_<owner>_<repo>_<N>/`), created at start: `run.toml` (written by `/epic_run`), `status.md` and the saved logs. `--issues`, `--watch-only` and `--since` are not allowed with `--epic`, nor `--log-dir` unless it is the default.
- Needs a GitHub token and the Jenkins settings. Engine log records stay off stdout.
- `--follow FILE` prints the event lines (`[HH:MM:SS] …` and `  label:` lines) of a watch's `--output` FILE as it grows, resuming from `FILE.cursor`, and ends after the `RESULT:` line; no other watch option allowed. Exit codes: 0 after `RESULT:`, 1 FILE gone or stdout failed, 3 its parent process is gone or 35 min without a new line.
- `--important-only` (only with `--follow`, else exit 2) also hides the quiet and heartbeat `still …` lines, `running` build lines, `label:` and `waiting:` lines; `EVENT:` and `RESULT:` lines always pass, and hidden lines still count as new lines for the 35-min limit.

Exit codes: 0 a result, 2 bad arguments / no GitHub token / config problem / `--output` exists / an entry not in the issue cache, 3 Jenkins not configured or failing for 5 minutes (not in epic mode), 1 crash.

```bash
mcp-coder watch --issue 43
mcp-coder watch --issues 43,owner/repo#12 --output .scratch/watch_43.out
mcp-coder watch --epic 1879 --repo mcp_coder
mcp-coder watch --since 60
```

---

### icoder

Interactive terminal chat (a Textual TUI) for LLM-assisted coding, with streaming responses, slash commands and session persistence. **Prototype.** See the [iCoder User Guide](iCoder.md) and [TUI Reference](icoder/icoder.md).

```bash
mcp-coder icoder [OPTIONS]
```

- Session options `--continue-session-from FILE` (a `.jsonl` event log), `--continue-session` (a session picker over prior iCoder logs in the project) and `--session-id ID` are mutually exclusive.
- `--initial-color COLOR` sets the prompt border colour at startup (named colour or hex code).
- A structured event log is written to `logs/icoder_<timestamp>.jsonl`.
- Built-in commands: `/help`, `/clear`, `/quit`. Shift+Enter inserts a newline, Enter submits.

```bash
mcp-coder icoder
mcp-coder icoder --llm-method langchain
mcp-coder icoder --project-dir /path/to/project --mcp-config .mcp.linux.json
```

---

### vscodeclaude launch

Launch VS Code sessions with Claude Code for the issues that need you: `status-01:created`, `status-04:plan-review`, `status-07:code-review`, and the review-comment and failure labels. **Only issues assigned to you** (the GitHub user your token authenticates as) get a session.

```bash
mcp-coder vscodeclaude launch [OPTIONS]
```

**Prerequisites:** trust the workspace base folder once in VS Code (File → Open Folder, select it, "Yes, I trust the authors"); a `[vscodeclaude]` section in `~/.mcp_coder/config.toml`; a `.mcp.json` (Windows) or the platform MCP file (`.mcp.macos.json`, `.mcp.linux.json`) in each repository ([which file](repository-setup/claude-code.md#platform-specific-configuration)).

- `--repo NAME` limits it to one repository; `--max-sessions N` overrides the concurrent session limit (default from config, or 3).
- `--cleanup` deletes stale clean session folders; without it they are only listed. Records whose folder is missing (and their `.code-workspace` file) are removed even without `--cleanup`.
- `--intervene --issue NUMBER` force-opens a `bot_busy` issue for debugging.
- `--no-install-from-github` skips installing packages from GitHub even when configured in `pyproject.toml`.

Details, session states and troubleshooting: [Coordinator and VSCodeClaude](coordinator-vscodeclaude.md).

```bash
mcp-coder vscodeclaude launch
mcp-coder vscodeclaude launch --repo mcp_coder
mcp-coder vscodeclaude launch --cleanup
mcp-coder --log-level debug vscodeclaude launch
```

---

### vscodeclaude status

Show a table of all tracked VS Code Claude sessions with their state (active, closed, stale, dirty, orphaned).

```bash
mcp-coder vscodeclaude status [OPTIONS]
```

`--repo NAME` filters to one repository. `--explain` dumps the detection signals and the decision per session (read-only).

---

### hub

A PySide6 window listing the active issues of all configured repos, refreshed in the background, with the next action per row. Needs `pip install "mcp-coder[hub]"`. Only one instance runs at a time.

```bash
mcp-coder hub [--no-launch] [--minimized]
```

`--no-launch` turns Launch interactive / bot off for this run; it is not saved. `--minimized` starts with only the tray icon visible; without a system tray the window is shown. Not saved.

Settings and window state are kept in `hub.json`, the log in `logs/hub.log`, both in the user app data folder.

---

### prompt

Send a prompt to the configured LLM.

```bash
mcp-coder prompt "Your prompt here" [OPTIONS]
```

- `--output-format FORMAT`: `rendered` (default, human-friendly streaming), `text` (plain streaming), `ndjson` (streaming NDJSON events), `json-raw` (streaming raw events), `json` (blocking, complete response including `session_id`) or `session-id` (blocking, only the session ID). Under `--llm-method langchain` in agent mode, a turn whose history was not recorded reports `"session_id": null`; that id is not resumable, so do not chain it into a later `--session-id`.
- `--store-response` saves the response to `<project-dir>/.mcp-coder/responses/` (the current folder without `--project-dir`), for every output format.
- `--continue-session-from FILE` resumes from a specific stored response, `--continue-session` from the newest stored response of the same project and provider (it needs an earlier `--store-response`; the two are mutually exclusive), and `--session-id ID` from a direct session ID (overrides the file-based options). With `--llm-method langchain`, `--continue-session-from` accepts a stored response (id read from its content) or a history file (`~/.mcp_coder/sessions/langchain/<id>.json`, id from the name). With langchain, an unknown session ID is an error (exit 1), not a new conversation.
- `--add-system-prompts` injects the system and project prompts from `[tool.mcp-coder.prompts]` (or the shipped defaults). See [Project config — Prompts](configuration/project-config.md#prompts).

```bash
mcp-coder prompt "Analyze this code structure"
mcp-coder prompt "Start project planning" --store-response
mcp-coder prompt "What's next?" --continue-session
mcp-coder prompt "Review my implementation" --output-format json --mcp-config .mcp.linux.json
mcp-coder prompt "Analyze code" --add-system-prompts --llm-method langchain
```

---

### commit

Generate a commit message with the LLM, commit, and push.

```bash
mcp-coder commit [OPTIONS]
```

- `--preview` shows the generated message and asks for confirmation; cancelling exits 0 without committing.
- Pushing to origin is on by default; `--no-push` skips it. If the push fails, including when there is no `origin` remote, the commit is kept and the command exits 2.
- The command refuses to commit (exit 1, no commit) on a protected branch (`main`, `master`, or the detected default branch) or when HEAD is detached or unreadable. Switch to a feature branch and rerun.

```bash
mcp-coder commit
mcp-coder commit --preview
mcp-coder commit --no-push
```

---

### check branch-status

Check comprehensive branch readiness: CI status, rebase requirements, task completion and GitHub labels.

```bash
mcp-coder check branch-status [OPTIONS]
```

Details: [CLI command details](cli-details.md#check-branch-status).

---

### check file-size

Scan a project and report files that exceed the maximum line count.

```bash
mcp-coder check file-size [OPTIONS]
```

Details: [CLI command details](cli-details.md#check-file-size).

---

### gh-tool checkout-issue-branch

Check out the branch for a GitHub issue, creating a linked branch only when none exists. Used by the automated workflows to land on the right branch before running.

```bash
mcp-coder gh-tool checkout-issue-branch ISSUE_NUMBER [--project-dir PATH]
```

Resolution order: linked branch, open PR referencing the issue, closed PR whose branch still exists, then branch-name pattern (`N-...` / `.../N_...`). Otherwise it collects linked branches, open closing-PR heads and matching remote branches and checks out the single candidate; only when none exist is a new linked branch created. An existing PR's head branch is checked out rather than a duplicate branch created.

If two or more candidate branches are found, the command stops and lists them in the log instead of choosing.

```bash
mcp-coder gh-tool checkout-issue-branch 123
```

---

### gh-tool set-status

Set the workflow status label on a GitHub issue. Removes any existing status labels before applying the new one.

```bash
mcp-coder gh-tool set-status [LABEL] [OPTIONS]
```

Without `--issue NUMBER`, the issue number is extracted from the branch name, which must follow `{issue_number}-title` (for example `123-feature-name`). `--from-status LABEL` is a precondition guard: it only updates when the issue's current status matches. `--force` bypasses the clean working directory check. `mcp-coder gh-tool set-status --help` lists the available labels. Used for failure recovery (see [Failure Handling](processes-prompts/processes/failure-handling.md)).

```bash
mcp-coder gh-tool set-status status-05:plan-ready
mcp-coder gh-tool set-status status-05:plan-ready --force
mcp-coder gh-tool set-status status-05:plan-ready --issue 123 --from-status status-04:plan-review
```

---

### gh-tool merge-pr

Squash-merge an issue's open PR if no showstopper blocks it, otherwise refuse. Used by `/epic_run`: `mcp-coder gh-tool merge-pr ISSUE_NUMBER [--project-dir PATH | --repo REPO]`. `--repo` takes a `[coordinator.repos.<name>]` section name or `owner/repo` and merges without a checkout. After a merge into a non-default branch it closes the PR's issues and comments on each (needs Issues write); output line and exit codes are unchanged. Checks, output, exit codes and refusal tokens: [Auto-merge](configuration/config.md#auto-merge).

---

### gh-tool epic-run-hook

The `PreToolUse` hook of the `epic-run-operator` agent. Reads the hook payload JSON on stdin and prints an allow decision for the agent's three MCP write tools (`git_branch`, `git_branch_delete`, `github_issue_set_status`) and for the exact redirected `merge-pr` commands, the forms with and without a repo option ([patterns](repository-setup/agent-permissions.md)). Any other `Bash` call gets a deny decision; other tools and unreadable input get no output. Always exits 0. Not for manual use.

```bash
mcp-coder gh-tool epic-run-hook < payload.json
```

[Details](cli-details.md#gh-tool-epic-run-hook)

---

### gh-tool get-base-branch

Detect the base branch for the current feature branch, for diffs and rebases. Also available as an MCP tool in mcp-workspace.

```bash
mcp-coder gh-tool get-base-branch [--project-dir PATH]
```

Priority order:

1. **Linked issue's base branch**: the issue number is taken from the branch name and the `### Base Branch` section of the issue body is used, if the body is trusted (see [Trust and Validation](repository-setup/github.md#trust-and-validation)).
2. **GitHub PR base branch**: if an open PR exists for the current branch.
3. **Git merge-base**: the branch point found via `git merge-base`.
4. **Default branch**: the repository's default branch (main or master).

```bash
BASE_BRANCH=$(mcp-coder gh-tool get-base-branch)
git diff ${BASE_BRANCH}...HEAD
```

---

### gh-tool define-labels

Sync the workflow status labels to the GitHub repository: validate the label config, then create, update and delete `status-*` label definitions. It also creates the missing ignore labels (`Epic`, `blocked`, `wait`) and hub labels (`pinned`) without overwriting existing ones. The optional operations are opt-in.

```bash
mcp-coder gh-tool define-labels [OPTIONS]
```

- `--dry-run` previews the changes without applying them.
- `--init` assigns the default label to open issues without a status label.
- `--validate` checks all open issues for errors (multiple status labels) and warnings (stale bot processes).
- `--generate-github-actions` writes `label-new-issues.yml` and `approve-command.yml` to `.github/workflows/`, plus `analyse-command.yml` (`/analyse` and `/analyse_auto`) when `issue_conversation` is on for the repo; with the flag off and no `analyse-command.yml`, it prints that `/analyse` is not set up.
- `--all` enables all three optional operations.

The summary reports both label sets:

```text
Summary:
  Labels synced: Created=N, Updated=N, Deleted=N, Unchanged=N
  Create-only labels: Created=N, Unchanged=N, Differs=N
```

See [Label Setup](getting-started/label-setup.md).

```bash
mcp-coder gh-tool define-labels --dry-run
mcp-coder gh-tool define-labels
mcp-coder gh-tool define-labels --init --validate
mcp-coder gh-tool define-labels --all
```

---

### gh-tool issue-stats

Display issue statistics grouped by workflow status category.

```bash
mcp-coder gh-tool issue-stats [OPTIONS]
```

`--filter` limits the output to `all` (default), `human` or `bot` issues; `--details` lists the individual issues with links.

```text
=== Human Action Required ===
  status-01:created           5 issues
  status-04:plan-review       2 issues

=== Validation Errors ===
  No status label: 2 issues
  Multiple status labels: 1 issue

Total: 16 open issues (13 valid, 3 errors)
```

---

### git-tool compact-diff

Generate a diff between the current branch and its base branch, then apply a two-pass pipeline that replaces moved code blocks with concise summary comments. This reduces token usage when an LLM reviews large refactorings.

```bash
mcp-coder git-tool compact-diff [OPTIONS]
```

- `--base-branch BRANCH` overrides the auto-detected base.
- `--exclude PATTERN` excludes matching paths from both committed and uncommitted changes (repeatable).
- `--committed-only` shows only committed changes. By default, uncommitted changes (staged, unstaged, untracked) follow in full diff format, not subject to compact suppression, under `=== STAGED CHANGES ===`, `=== UNSTAGED CHANGES ===` and `=== UNTRACKED FILES ===`. The section is skipped when the working directory is clean; with no committed changes, "No committed changes" is shown first.

```bash
mcp-coder git-tool compact-diff
mcp-coder git-tool compact-diff --committed-only --project-dir /path/to/project
mcp-coder git-tool compact-diff --exclude "*.log" --exclude "*.lock"
```

---

### config get

Print the effective value of allowlisted `config.toml` keys, for skills that cannot read the file: `mcp-coder config get [SECTION[.KEY]] [--json]`. One key prints the bare value; a section or no argument prints `key = value` lines; `--json` adds each value's `source`. Other keys exit 2. Readable keys, output and exit codes: [Configuration](configuration/config.md#config-get).

---

### issue-timeline

Print one issue's timeline — its status periods, state changes and executor builds, as the hub shows them — without opening the hub, for a terminal or an LLM session.

```bash
mcp-coder issue-timeline ISSUE [--repo REPO] [--json]
```

- `--repo` takes a `[coordinator.repos.<name>]` section name (exact) or `owner/repo` (case-insensitive). Without it, the origin remote of the current directory is matched by `owner/repo` against the sections. When no section matches the origin remote, only the GitHub part loads and the Jenkins part reports `no executor_job_path for <owner/repo>`.
- Text output (default) is one line per row and per build, with a note for each part that failed.
- `--json` prints the timeline model as compact JSON: every object carries `kind` (its type name, e.g. `IssueTimeline`, `Period`, `BuildEntry`, `PrEvent`), times are UTC ISO 8601 (`+00:00`), durations are seconds. A field that is itself named `kind` is written under another name: `pr_kind` on a `PrEvent` (`opened` / `merged` / `closed`), `failure_kind` on a `FailureComment`. The top-level object has `rows`, `now`, `github_error`, `jenkins_error`, `comments_error` and `pr_error` (the reason a part failed, `null` when it loaded), `jenkins_note` (which builds were searched) and `github_not_found` (GitHub answered 404 / 410).
- Only the timeline goes to stdout; errors and logging go to stderr.

Exit codes:

| Code | Meaning |
|------|---------|
| 0 | Timeline printed; the issue exists and at least one part loaded |
| 1 | Timeline printed, but the issue does not exist or every part failed |
| 2 | Error: unknown `--repo`, no git repo or origin remote in the current directory, usage error |

```bash
mcp-coder issue-timeline 1838
mcp-coder issue-timeline 1838 --repo mcp_coder --json
```

---

## Common Patterns

**Run the stages by hand:**

```bash
mcp-coder create-plan 123
mcp-coder implement --update-issue-labels --post-issue-comments
mcp-coder create-pr --update-issue-labels --post-issue-comments
```

**Continue a prompt session:**

```bash
mcp-coder prompt "Let's plan feature X" --store-response
mcp-coder prompt "What's the next step?" --continue-session
```
