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
| [`create-plan`](#create-plan) | Generate implementation plan for a GitHub issue |
| [`review-plan`](#review-plan) | Run automated review of an implementation plan |
| [`implement`](#implement) | Execute implementation workflow |
| [`rebase`](#rebase) | Automatically rebase the current branch onto its base branch |
| [`review-implementation`](#review-implementation) | Run automated review of an implementation |
| [`create-pr`](#create-pr) | Create pull request with AI-generated summary |
| [`fix-conflict`](#fix-conflict) | Rebase onto base branch to resolve a merge conflict |
| [`fix-ci`](#fix-ci) | Run the CI auto-fix loop to resolve a failing PR |
| [`coordinator`](#coordinator) | Monitor GitHub issues and dispatch automated workflows |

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
| [`gh-tool get-base-branch`](#gh-tool-get-base-branch) | Detect base branch for current feature branch |
| [`gh-tool define-labels`](#gh-tool-define-labels) | Sync workflow status labels to GitHub |
| [`gh-tool issue-stats`](#gh-tool-issue-stats) | Display issue statistics by workflow status |
| [`git-tool compact-diff`](#git-tool-compact-diff) | Generate compact git diff suppressing moved-code blocks |

## Global Options

```bash
mcp-coder --version                    # Show version information
mcp-coder --log-level LEVEL            # DEBUG, INFO, OUTPUT, WARNING, ERROR or CRITICAL; default OUTPUT, INFO for coordinator
mcp-coder help                         # Categorized command overview
```

OUTPUT shows what a user running a command needs: one line per workflow stage, the outcomes and unusual cases that ended fine; INFO adds the detail for a log file.

## Common Options

Most commands share a few options. Their exact spelling is in each command's `--help`; this section explains how they behave.

- **`--project-dir PATH`**: the repository to act on (default: current directory). Always pass it when the shell is not inside the checkout, for example on a build server.
- **`--llm-method METHOD`**: `claude`, `copilot` or `langchain`. Without it, the `MCP_CODER_LLM_PROVIDER` environment variable, then `[llm] default_provider` in `config.toml`, then `claude` apply.
- **`--mcp-config PATH`** and **`--settings PATH`**: on the commands that run an agent session, such as `prompt`, `implement` and the reviews (check a command's `--help`). See below.

### Issue label and comment flags

The workflow commands `implement`, `create-plan`, `review-plan`, `review-implementation`, `create-pr` and `fix-ci` accept `--update-issue-labels` / `--no-update-issue-labels` (move the issue's status label on success or failure) and `--post-issue-comments` / `--no-post-issue-comments` (comment on the issue when the workflow fails).

Resolution order: the flag, then `update_issue_labels` / `post_issue_comments` in the matching `[coordinator.repos.*]` section of `config.toml` (matched by the checkout's git remote URL; both are `true` unless the section sets them to `false`), then `false` for a checkout with no matching section. The coordinator does not pass the flags; the executor reads them from its own `config.toml`. See [Configuration](configuration/config.md#coordinatorrepos).

### MCP Configuration

`--mcp-config` points to the MCP servers' config file. Platform-specific files by convention:

```bash
.mcp.linux.json    # Linux environments
.mcp.windows.json  # Windows environments
.mcp.macos.json    # macOS environments
```

The flag is optional when a default is configured via the `MCP_CODER_MCP_CONFIG` environment variable or `[mcp] default_config_path` in `config.toml`. See the [Configuration Guide](configuration/config.md).

### Claude Code Settings

`--settings` pins the Claude Code settings file (`.claude/settings.local.json` or `.claude/settings.json`). The path is forwarded to Claude via its native `--settings` flag and merges with the settings Claude discovers from its cwd (it adds, it doesn't replace). The file controls permissions, `enabledMcpjsonServers`, hooks, env, model and the rest of the Claude Code settings schema.

It is optional when a default is set via `MCP_CODER_CLAUDE_SETTINGS` or `[claude] default_settings_path` in `config.toml`. With no override, mcp-coder auto-detects `<project_dir>/.claude/settings.local.json`, then `<project_dir>/.claude/settings.json`. See the [Configuration Guide](configuration/config.md#claude).

### First Time Setup

```bash
# Create the user config and deploy skills, agents and the knowledge base into the project
mcp-coder init

# Coordinator commands also auto-create the config template
mcp-coder coordinator --dry-run --repo repo_name --branch-name main
# Output: Created default config file at ~/.mcp_coder/config.toml

# After editing config.toml and setting up the repository: check everything
mcp-coder verify
```

Full setup checklist: [Repository Setup](repository-setup/README.md).

---

## Commands

### init

Create the user config file (if missing), deploy the bundled Claude Code resources (skills, knowledge base and agents) into `.claude/` of the project, add the VSCodeClaude entries to the project's `.gitignore`, gitignore its session logs (`/.mcp-coder/*`, `/logs/`), and set up the `.mcp-file-access` rules file with `.scratch/` gitignored.

```bash
mcp-coder init [--project-dir PATH] [--just-skills]
```

`--just-skills` deploys only the bundled resources (all three sets, despite the name) and skips config creation. Use it to refresh them after upgrading mcp-coder. Existing files are never overwritten; delete a file first to refresh it.

**Toolkit:** before deploying, init reads `[tool.mcp-coder.toolkit]`. With `mcp-tools-py` everything is deployed. With any other toolkit, `knowledge_base/python.md` is skipped and a reminder to adapt the generic files is printed ([Adapting Deployed Files](repository-setup/README.md#adapting-deployed-files-non-python-repos)). A missing or invalid table is logged as a warning with the config error, then handled as for another toolkit; the toolkit never makes init fail.

The `.gitignore` step runs in both modes and is idempotent. It adds the VSCodeClaude entries, then the session-log lines in a `# mcp-coder session logs` block, each time only those missing. If the file cannot be read or written it is logged as a warning, the remaining steps still run, and the command fails. Report line for the session logs: `Gitignore: /.mcp-coder/*, /logs/ added | present` (`added` lists only the lines added).

Also in both modes, init creates or completes the mcp-workspace rules file `.mcp-file-access` and then gitignores `.scratch/`:

- **Rules file:** created with the template rules (`read-only` for `/.vscodeclaude_status.txt`, `/.mcp.json`, `/.claude/settings.json`, `/.claude/settings.local.json`; `read-write /.scratch/`). An existing file gets only the template rules whose pattern it lacks, appended at the end, so they win over earlier rules; init warns when an appended rule changes the level an existing rule gives. An invalid file is left unchanged with a warning. If the file cannot be written, the command fails after the remaining steps.
- **`.scratch/`:** added to `.gitignore` only when the rules file is valid and keeps `.scratch/` writable for MCP.
- Report lines: `File access rules: created | N rules added | unchanged | invalid (<problem>)` and `Gitignore: .scratch/ added | present | skipped (<reason>)`.

Commit `.gitignore` and `.mcp-file-access` afterwards.

```bash
mcp-coder init                                   # config + bundled resources
mcp-coder init --just-skills                     # refresh deployed resources only
mcp-coder init --project-dir /path/to/project
```

---

### install

Install mcp-coder into a target environment: create `<target>/.venv`, install mcp-coder from git, PyPI or a local checkout, apply the sibling-package overrides and report the installed versions. Python packages only; staging `.mcp.json` or `.claude/` is the caller's job.

```bash
mcp-coder install TARGET [OPTIONS]
```

Options that need explaining:

- `--source {git,pypi,local}`: where to install mcp-coder from (default `git`; `--ref` picks the branch, tag or sha).
- `--local-path PATH`: local checkout; required for `--source local`. It also selects which `pyproject.toml` is read for the extras policy and the GitHub overrides (default: `<target>`).
- `--extras EXTRAS`: for example `dev` or `dev,mlflow`; `""` for none. Default: `[tool.mcp-coder.install] extras` from the pyproject.toml at `--local-path`, else `dev`.
- `--use-sync`: for `--source local`, use the `uv.lock`-honoring sequence. Requires `target == --local-path`.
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

- `--project-dir PATH`: the project to set up (default: current directory). Need not be a git repository.
- `--refresh`: pass `--refresh` to uv in the `python` built-in, bypassing cached git clones.
- `--check`: report whether setup is current against the setup record, and whether a Claude settings file overrides a launcher variable; runs no step. Together with `--refresh` it is an argparse error (exit 2).
- `--skip-overrides`: skip the `[tool.mcp-coder.install-from-github]` step in the `python` built-in. With `--check`, the flag is compared against the record, and the printed update command repeats it.

Steps run in order; the first failure stops the run. In a git repository, setup also fails when it changed tracked files or created untracked files that are not ignored. Exits 0 on success, 1 on a missing project directory, an invalid setup table, a failed step or changed files.

With `--check` the exit codes mean something else:

- `0`: setup is current (or the project has no setup steps) and no Claude settings problem.
- `10`: warnings only: setup is outdated or there is no setup record (the reason and a copy-paste `mcp-coder setup` command are printed); a missing project directory, an invalid setup table, a `check` command that cannot start or times out; an unreadable Claude settings file.
- `11`: a Claude settings file sets `VIRTUAL_ENV` or an `MCP_CODER_*` launcher variable in its `env` block ([details](environments/environments.md#claude-settings-must-not-set-launcher-variables)). Outranks `10`; checked even when the project directory or the setup table is broken.

The launchers compare these codes exactly; any other code (a traceback, an argparse error) means the check could not run.

Schema, defaults and examples: [Project setup](configuration/setup.md).

---

### verify

Check the whole local setup in one report. Run it after editing `config.toml` and after setting up a repository.

```bash
mcp-coder verify [OPTIONS]
```

The report has these sections: environment, `CONFIG` (the `config.toml` location, parse errors, missing required fields and unknown keys with a "did you mean" hint), `PROMPTS`, project configuration, `FILE ACCESS` (the `.mcp-file-access` rules file of the workspace and of each reference project passed to the mcp-workspace server in `.mcp.json`; an invalid file or a rejected reference exits 1, a reference whose path does not exist is `[WARN] path not found` when it has `url=` and `[ERR] rejected: path not found` without), `GIT` (including commit signing), `GITHUB` (token and security checks), `JENKINS` and `JENKINS JOBS` (only when `[jenkins]` is set), the Claude CLI, the active LLM provider and where it came from, LangChain (when it is the provider), the MCP servers, `LLM TEST` (MCP edit smoke test and a test prompt) and MLflow. Exits 1 when a check fails. The smoke test is skipped with a warning when `.mcp-file-access` leaves `.scratch/` hidden or read-only for MCP, or is invalid (the problems are listed in FILE ACCESS).

The project section has a `Claude settings` `[ERR]` row (with a "remove key" hint) for each Claude settings file whose `env` block sets a launcher variable, for any provider, and fails verify; an unreadable settings file is a `[WARN]` row. With the Claude provider the `--settings` file is scanned too, and `LLM TEST` is skipped while an override exists. Details: [environments.md](environments/environments.md#claude-settings-must-not-set-launcher-variables).

It also reports `[tool.mcp-coder]` keys: unknown keys, retired keys and keys in the wrong file. Most appear in the project section; unknown `prompts` keys and `prompts` defined in both files appear in `PROMPTS`. See [Checked by verify](configuration/project-config.md#checked-by-verify).

- `--llm-method METHOD` checks that provider instead of the configured one.
- `--check-models` lists the models available to the configured LangChain backend (needs network).
- `--list-mcp-tools` lists the MCP tools, grouped by server.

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

The checks before and after the rebase are the binding's requests (by default, an automated rebase tests at `test@unattended`); see [Bindings](configuration/toolkits.md#bindings). Their timeouts, and the interpreter tests run in, come from the toolkit: [mcp-tools-py](configuration/toolkits.md#mcp-tools-py), [command toolkit](configuration/toolkits.md#defaults).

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

**Auto-merge.** `--auto-merge` / `--no-auto-merge` (default: the repo's `auto_merge` flag, else off). When on and CI is green on HEAD, the PR is squash-merged after the description refresh → `status-99:merged`, or `status-99f:merge-failed` with a comment when GitHub refuses. An open code-scanning alert blocks the merge (→ `status-10:pr-created`), and so does a failed alert check (→ `status-99f` with a comment); skipped alerts (403/404) merge with a warning. Same flag and outcomes on `fix-ci` and `fix-conflict`; caveats in [Auto-merge](configuration/config.md#auto-merge).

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
- still conflicting (`dirty`), no open PR found, or still `unknown` after a failed rebase or push → `status-74:pr-merge-conflict` with a "Fix Conflict Failed" comment (verdict, rebase reason, LLM rebase reason, base, conflicting and uncommitted files). Exits 1.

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

Monitor GitHub issues and dispatch workflows (create-plan, implement, create-pr, and the optional review-plan and review-implementation) as Jenkins jobs, based on each issue's status label. It also checks open PRs and routes merge conflicts, failing CI, code-scanning alerts and review comments — only while the repo's executor job has capacity; `vscodeclaude launch` no longer runs these checks. Repositories come from `[coordinator.repos.*]` in `config.toml`; Jenkins access from `[jenkins]`.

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

See [Jenkins Setup](repository-setup/jenkins.md) for the required permissions and credentials, and [Coordinator and VSCodeClaude](coordinator-vscodeclaude.md).

```bash
mcp-coder coordinator --all
mcp-coder coordinator --repo mcp_coder
mcp-coder coordinator --dry-run --repo mcp_coder --branch-name main
mcp-coder coordinator --all --force-refresh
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

**Prerequisites:** trust the workspace base folder once in VS Code (File → Open Folder, select it, "Yes, I trust the authors"); a `[vscodeclaude]` section in `~/.mcp_coder/config.toml`; a `.mcp.json` in each repository.

- `--repo NAME` limits it to one repository; `--max-sessions N` overrides the concurrent session limit (default from config, or 3).
- `--cleanup` deletes stale clean session folders; without it they are only listed.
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
- `--store-response` saves the session to `.mcp-coder/responses/` for later continuation.
- `--continue-session-from FILE` resumes from a specific stored session file, `--continue-session` from the most recent one (the two are mutually exclusive), and `--session-id ID` from a direct session ID (overrides the file-based options). With `--llm-method langchain` the session ID is taken from the file *name*, so `--continue-session-from` works only for a langchain history file (`~/.mcp_coder/sessions/langchain/<id>.json`). A `--store-response` file (`response_<timestamp>.json`) has no matching history and the command exits 1; use `--continue-session` or `--session-id` instead. With langchain, an unknown session ID is an error, not a new conversation.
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

- `--ci-timeout SECONDS` polls until CI finishes for the current HEAD or the timeout passes (default 0: a single snapshot). A run older than local HEAD doesn't end the wait. On timeout it reports the current status. Human mode shows a start line and a "still waiting" line about every 60 s; `--llm-truncate` makes the output LLM-friendly and silences them. A `Wait:` line in the report shows how long it waited. The branch must be on `origin`; otherwise the wait is skipped with a "Push branch…" recommendation.
- `--fix [N]` tries to fix CI failures with up to N fix attempts (`--fix` alone = 4; default 0 = read-only). After each attempt it waits for the new CI run and stops as soon as CI passes. `--llm-method`, `--mcp-config` and `--settings` apply to the fixes.
- `--wait-for-pr` waits for PR creation (up to `--pr-timeout` seconds, default 600), then runs the normal check. `--pr-timeout 0` exits 1 straight away. Exits 2 when the PR lookup fails, or when there is no local `origin/<branch>` ref and no PR exists (push first); if a PR exists, the check continues.
- `--fail-on-reviews` exits non-zero unless PR reviews are proven clean and renders the Review Gate header (default: informational).

**Failure conditions.** The command exits non-zero when CI failed, `--wait-for-pr` expired without a PR, fix attempts failed, or (with `--fail-on-reviews`) PR reviews block merge or cannot be determined. The waits tolerate up to 3 consecutive API errors, each logged as a warning; after that the exit code comes from the report: 2 when CI or the PR state can't be determined. A repository with no CI configured still exits 0.

**Behaviour notes.**

- A stale run (older than local HEAD) keeps the CI wait going.
- A `--ci-timeout` below 15 s still polls.
- `--wait-for-pr` with an upstream that is not `origin/<same name>` exits 2 when no PR exists.
- `--wait-for-pr` plus `--ci-timeout` collects the report twice.
- The PR wait runs first, then the CI wait.
- Three consecutive PR-lookup errors end the PR wait early; a transient lookup error with no PR found exits 1 before `--pr-timeout` runs out.
- Ctrl+C may wait for the current GitHub call to return.
- The per-poll `WARNING` lines ("CI poll error…" / "PR poll error…") still show under `--llm-truncate`.

> **Note:** the linked-branch check is **not** gated on `--fail-on-reviews`: it applies whenever the branch name yields an issue number, so a default run can fail on a stale linked branch. GitHub's linked-branches list (the Development panel's "Create a branch" link) always wins. Only when it is empty are open PRs that close the issue (`Closes #N`) considered: one whose head is the current branch counts as `LINKED_VIA_PR` and does not block; if closing PRs exist but none matches, the state is `MISMATCH` and blocks; with no closing PR either, it is `NOT_LINKED` and blocks.

> **Known limitation:** neither `--fail-on-reviews` nor the linked-branch check is evaluated when `--fix` resolves CI. The `--fix` success path returns before that gate.

```bash
mcp-coder check branch-status
mcp-coder check branch-status --ci-timeout 300 --llm-truncate
mcp-coder check branch-status --ci-timeout 180 --fix 3

# In a script
if mcp-coder check branch-status --ci-timeout 300; then echo "ready"; else echo "not ready"; fi
```

---

### check file-size

Scan a project and report files that exceed the maximum line count. Binary files are skipped. Files listed in an allowlist are excluded.

```bash
mcp-coder check file-size [OPTIONS]
```

- `--max-lines` sets the limit (default 600; CI uses 750).
- `--allowlist-file` names the allowlist (default `.large-files-allowlist`): one path per line relative to the project directory, forward slashes; `#` starts a comment, also inline.
- Exit codes: 0 pass, 1 violations, 2 when the allowlist cannot be read, `--update-allowlist` is given without `--max-lines`, the allowlist path lies outside the project, or the allowlist cannot be written.
- `--update-allowlist` rewrites the allowlist in place. It requires `--max-lines`, and the allowlist must be inside the project. It keeps the leading comment block, writes entries sorted, adds new violations and drops entries for files under the limit, missing files, directories, paths outside the project and non-canonical spellings (`./x`, wrong case). Gitignored or unreadable files are kept. Comments between entries and inline comments are not preserved. It prints the changes, or that the file is up to date, and creates the file only when there is something to allowlist. A path containing `#` cannot be allowlisted; it gets a warning.
- `--show-allowlisted` lists every entry with its line count and marks the removable ones. It always exits 0; pass `--max-lines 750` to match CI.

> **Note:** the "Stale allowlist entries" report and `--show-allowlisted` come from the implementation shared with the `check_file_size` MCP tool. For gitignored or unreadable files, non-canonical spellings and directories they can differ from what `--update-allowlist` keeps.

```bash
mcp-coder check file-size --max-lines 400
mcp-coder check file-size --update-allowlist --max-lines 750
mcp-coder check file-size --show-allowlisted --max-lines 750
```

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

Without `--issue NUMBER`, the issue number is extracted from the branch name, which must follow `{issue_number}-title` (for example `123-feature-name`). `--from-status LABEL` is a precondition guard: it only updates when the issue's current status matches. `--force` bypasses the clean working directory check. `mcp-coder gh-tool set-status --help` lists the available labels.

Used for failure recovery (see [Failure Handling](processes-prompts/processes/failure-handling.md)).

```bash
mcp-coder gh-tool set-status status-05:plan-ready
mcp-coder gh-tool set-status status-05:plan-ready --force
mcp-coder gh-tool set-status status-05:plan-ready --issue 123 --from-status status-04:plan-review
```

---

### gh-tool merge-pr

Squash-merge an issue's open PR if no showstopper blocks it, otherwise refuse. Used by `/epic_run`.

```bash
mcp-coder gh-tool merge-pr ISSUE_NUMBER [--project-dir PATH]
```

Finds the open PR whose head branch matches `N-…` / `…/N_…`, then checks, in this order: draft, unresolved review threads, standing changes-requested reviews, real-green CI on the head SHA (waits for pending CI), code-scanning alerts, mergeable state, the review state again and the head SHA. Then it squash-merges with the SHA guard. Works through the GitHub API on the PR's head SHA only; independent of `auto_merge` and of the status label. Writes nothing else: no labels, comments, rebase or push. One result line on stdout (`merged PR #N into <base>` or `refused: <token>`), logs on stderr. Exit code 0 merged, 1 refused, 2 error (invalid project dir, no GitHub token, auth error, rate limit, branch listing failed).

Refusal tokens:

- `no-pr` — no open PR with a head SHA on a matching branch
- `several-prs` — more than one matching open PR
- `draft` — the PR is a draft
- `threads` — unresolved review threads
- `changes-requested` — a standing changes-requested review
- `review-read-failed` — the review state could not be read
- `ci-failed` — CI failed on the head SHA
- `ci-not-green` — no passed CI run on exactly the head SHA
- `alerts` — open code-scanning alerts
- `alerts-unavailable` — the alert check failed (CodeQL run or alerts read)
- `dirty` — merge conflict with the base branch
- `behind` — the branch is behind the base branch
- `not-mergeable:<state>` — any other mergeable state, e.g. `blocked` or `unknown`
- `head-moved` — the head SHA changed during the checks
- `merge-refused:<status>` — GitHub refused the merge (HTTP status, or `error`)

```bash
mcp-coder gh-tool merge-pr 123
```

---

### gh-tool get-base-branch

Detect the base branch for the current feature branch, for diffs and rebases.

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

Also available as an MCP tool in mcp-workspace.

---

### gh-tool define-labels

Sync the workflow status labels to the GitHub repository: validate the label config, then create, update and delete `status-*` label definitions. It also creates the missing ignore labels (`Epic`, `Overview` (still accepted; use `Epic` for new epics), `blocked`, `wait`) and hub labels (`favourite`) without overwriting existing ones. The optional operations are opt-in.

```bash
mcp-coder gh-tool define-labels [OPTIONS]
```

- `--dry-run` previews the changes without applying them.
- `--init` assigns the default label to open issues without a status label.
- `--validate` checks all open issues for errors (multiple status labels) and warnings (stale bot processes).
- `--generate-github-actions` writes `label-new-issues.yml` and `approve-command.yml` to `.github/workflows/`.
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
