# Claude Code Setup

MCP Coder currently uses Claude Code as the primary LLM backend, with optional langchain support for connecting to other LLM providers. This file covers the required configuration files and Claude-related repo conventions.

Installing Claude Code itself: [Claude Code Configuration](../configuration/claude-code.md).

Minimal file list: [README.md](README.md#minimal-file-list).

## `.claude/CLAUDE.md` - Project Instructions

> **Customize:** Tool list, project conventions, and allowed bash commands.

This file contains mandatory instructions that Claude reads at the start of every session. Use it for code quality requirements, project conventions and mandatory tool use (for example the MCP tools `run_ruff_check`, `run_pytest_check`, `run_mypy_check`). `implement` assumes Claude can read files and run the checks of the configured toolkit (for Python projects, the `mcp-tools-py` MCP tools).

Example: mcp-coder's own [CLAUDE.md](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/.claude/CLAUDE.md).

## `.claude/skills/` - Skills

> **Customize:** Repo-specific paths and commands inside individual `SKILL.md` files.

Skills provide structured workflows for common tasks. Run `mcp-coder init` to deploy skills automatically. To deploy only skills (without config creation), use `mcp-coder init --just-skills`. To refresh deployed skills after upgrading mcp-coder, use `mcp-coder init --just-skills --update` (preview with `--dry-run`).

**Available commands** (see [Claude Code Cheat Sheet](../processes-prompts/claude_cheat_sheet.md) for details):

**Issue stage:**

| Command | Purpose |
|---------|---------|
| `/issue_create` | Create a new GitHub issue from discussion context |
| `/issue_analyse` | Analyse issue requirements, feasibility, and approaches |
| `/issue_requirements` | Refocus discussion on open requirements |
| `/issue_update` | Update issue with refined content from analysis |
| `/issue_approve` | Approve issue and transition to next status |

**Plan stage:**

| Command | Purpose |
|---------|---------|
| `/plan_review` | Review implementation plan for completeness, simplicity, risks |
| `/plan_review_supervisor` | Autonomous plan review (delegates to the `plan-engineer` agent) |
| `/plan_update` | Update plan files based on discussion |
| `/plan_approve` | Approve plan and transition to plan-ready |

**Implementation stage:**

| Command | Purpose |
|---------|---------|
| `/implement_direct` | Implement an issue directly |
| `/implementation_review` | Code review with compact diff analysis |
| `/implementation_review_supervisor` | Autonomous code review (delegates to the `code-engineer` agent) |
| `/implementation_needs_rework` | Return issue to plan-ready after major review issues |
| `/implementation_new_tasks` | Add implementation steps after review findings |
| `/implementation_finalise` | Complete remaining unchecked tasks in tracker |
| `/implementation_approve` | Approve implementation, transition to PR-ready |

**Branch operations:**

| Command | Purpose |
|---------|---------|
| `/check_branch_status [issue or PR] [--repo owner/repo]` | Check CI, rebase needs, tasks, labels (current branch, another issue's or pull request's branch, or a reference project's issue or pull request) |
| `/commit_push` | Format, commit, and push changes |
| `/rebase` | Rebase feature branch onto base branch with conflict resolution |

**PR stage:**

| Command | Purpose |
|---------|---------|
| `/pr_comment_triage` | Triage new PR comments, review threads and code-scanning alerts: fix, reply or decline, resolve threads, then return the issue to `status-10:pr-created` once no alert is open |

**Meta:**

| Command | Purpose |
|---------|---------|
| `/discuss` | Step-by-step discussion of open questions and suggestions |
| `/jenkins_watch` | Follow an issue's (or all) Jenkins builds until something needs a look, then analyse it. `init` does not deploy the `tools/jenkins_*` scripts. |
| `/epic_run` | Work through an epic's sub-issues in work order, or a list of issues (`--issues <N,N,...>`), in one session: analysis, human steps, Jenkins watching; you review and merge, unless merging is on for the run ([`[epic_run] merge`](../configuration/config.md#epic_run), default: asks at start; through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr)) |

## Knowledge Base & Agents

Supporting files referenced by skills. Deployed automatically by `mcp-coder init`:

- `.claude/knowledge_base/planning_principles.md` — Used by plan creation, plan review and the other step-writing skills
- `.claude/knowledge_base/refactoring_principles.md` — Used by code review skills
- `.claude/knowledge_base/software_engineering_principles.md` — Used by code review skills
- `.claude/knowledge_base/python.md` — Python-specific knowledge for code review (see [python.md](python.md)) — deployed only with the `mcp-tools-py` toolkit
- `.claude/agents/` — agents launched by the supervisor skills (wiring and permissions: [agent-permissions.md](agent-permissions.md)):
  - `issue-analyst.md` — analyses the issue (`/issue_analyse_supervisor`, `/epic_run`)
  - `issue-updater.md`, `issue-approver.md` — edit and approve the issue (`/issue_analyse_supervisor`, `/epic_run`)
  - `plan-engineer.md` — reviews and updates the plan (`/plan_review_supervisor`)
  - `code-engineer.md` — reviews and fixes the code, reports branch status (`/implementation_review_supervisor`)
  - `commit-pusher.md` — commits and pushes (`/plan_review_supervisor`, `/implementation_review_supervisor`, `/epic_run`)
  - `epic-run-operator.md` — runs `/epic_run`'s merge, branch switch / delete and status writes (its hook runs `mcp-coder gh-tool epic-run-hook`)

## `.mcp.json` - MCP Server Configuration

> **Customize:** Server paths, project name, `--test-folder`, reference projects.

**Model Context Protocol (MCP)** enables Claude Code to use specialized servers. Two MCP servers are used with mcp-coder:

- **`mcp-workspace`** — Workspace file operations (read, write, edit, list) for the project plus optional reference projects. Installed with mcp-coder; every repo needs it.
- **`mcp-tools-py`** — Python code-quality tools (pylint, pytest, mypy, vulture, formatting, etc.). Installed by the `python` extra (`pip install "mcp-coder[python]"`); only repos with `toolkit = "mcp-tools-py"` list it in `.mcp.json`. A non-Python repo drops it — every `.mcp.json` server is fatal at session start ([Required MCP servers](../configuration/toolkits.md#required-mcp-servers)).

### Platform-Specific Configuration

Commit `.mcp.json` (Windows form), plus `.mcp.macos.json` / `.mcp.linux.json` for each
system you use. Use `${...}` variables, no personal absolute paths.

`mcp-coder init` neither creates nor checks these files; it only protects them with
read-only rules ([MCP file access rules](repo.md#mcp-file-access-rules-mcp-file-access)).

| Who | File used |
|---|---|
| `claude.sh`, `claude_local.sh` | the platform file; `.mcp.json` if it is missing |
| VSCodeClaude | the platform file (Windows: `.mcp.json`); no fallback |
| `claude.bat`, `claude_local.bat` | `.mcp.json` |
| `mcp-coder` commands, including `verify` | the platform file; `.mcp.json` if it is missing — unless `--mcp-config`, `MCP_CODER_MCP_CONFIG` or `[mcp] default_config_path` is set |

**File location:** Project root directory.

**Reference Implementation:** See this repository's `.mcp.json` for a complete working configuration.

**Path conventions:**

- **Windows**: Use double backslashes (`\\`) and `.exe` extensions
- **Unix**: Use forward slashes, no extensions

### Environment Variables

Set by the launcher scripts (`claude.bat`, `claude.sh`, `claude_local.bat`, `claude_local.sh`, `icoder_local.bat`) or `mcp-coder icoder` before Claude Code starts:

| Variable | Set by launcher | Purpose |
|---|---|---|
| `MCP_CODER_PROJECT_DIR` | `%CD%` (Windows) / `$PWD` (POSIX), the current dir | Absolute path to your project directory |
| `MCP_CODER_VENV_PATH` | Yes | Path to the venv's `Scripts/` directory containing `mcp-workspace.exe` (Windows) / `bin/` directory containing `mcp-workspace` (POSIX), plus `mcp-tools-py` with the `python` extra |
| `MCP_CODER_VENV_DIR` | Parent of `MCP_CODER_VENV_PATH` | The venv root |
| `VIRTUAL_ENV` | Set if no venv was active | Standard Python venv variable |

Without a launcher (e.g., running Claude Code directly), set these manually before launch. Do not set them in the `env` block of a Claude settings file: launchers and mcp-coder refuse to start Claude then ([details](../environments/environments.md#claude-settings-must-not-set-launcher-variables)).

### `mcp-tools-py` Server

Provides Python code-quality MCP tools.

**Arguments:**

- `--project-dir`: Project root (typically `${MCP_CODER_PROJECT_DIR}`)
- `--python-executable`: Python interpreter in your venv
- `--test-folder`: Test directory (usually `tests`)
- `--log-level`: Log verbosity (`DEBUG`, `INFO`)

**Required env:**

- `PYTHONPATH`: `${MCP_CODER_PROJECT_DIR}/src` — needed for src-layout imports

### `mcp-workspace` Server

Provides workspace file MCP tools (`read_file`, `save_file`, `edit_file`, `list_directory`, etc.) for files in your project, plus reference projects: their files are read-only, but their GitHub issues can be created, edited and commented on through `reference_name`.

**Arguments:**

- `--project-dir`: Project root (typically `${MCP_CODER_PROJECT_DIR}`)
- `--log-level`: Log verbosity
- `--reference-project name=<name>,path=<path>[,url=<url>]` (repeatable): Make additional repositories readable from MCP, as `.mcp.json` does. Useful for cross-repository development and learning from examples. `url` is the explicit `url=` or, when omitted, auto-detected from the checkout's git `origin`. A reference project with neither has a null `url`, so its issues can't be written and it never matches cross-repo approval. The old `name=<path>` form is skipped with a warning.

**Required env:**

- `PYTHONPATH`: `${MCP_CODER_VENV_DIR}\Lib\` (Windows only) — for finding installed packages

**File access rules (`.mcp-file-access`):** the server refuses gitignored paths unless a rule in the root `.mcp-file-access` exposes them, and a `read-only` rule blocks writes to committed files. `mcp-coder init` creates the file with the template rules ([repo.md](repo.md#mcp-file-access-rules-mcp-file-access)) — commit it. Needs mcp-workspace ≥ `f626cf8`.

### Example for using MCP Configuration

**With mcp-coder commands:**

```bash
# Use specific MCP config
mcp-coder prompt "Analyze code" --mcp-config .mcp.json

# Pin both MCP config and Claude Code settings file
mcp-coder prompt "Analyze code" --mcp-config .mcp.json --settings .claude/settings.local.json
```

## Launcher Scripts

> **Customize:** Path to `claude.exe` (Windows) or `CLAUDE_BIN` (POSIX, default `~/.local/bin/claude`) if installed in a non-standard location.

Two launchers are provided, each as a Windows `.bat` and a POSIX `.sh` script. All auto-activate the venv and set the MCP environment variables before starting Claude Code:

- **`claude.bat`** / **`claude.sh`** — Standard launcher using the installed mcp-coder package (recommended for general use)
- **`claude_local.bat`** / **`claude_local.sh`** — Development launcher using local source, for testing changes to mcp-coder itself

All check the tool env for `mcp-workspace` and `mcp-tools-py` (`.exe` on Windows). A missing `mcp-tools-py` prints a warning ("only Python projects need it") with an install hint, and the launcher continues.

`claude.bat` and `claude.sh` also run `mcp-coder setup --check` before Claude starts. Its exit code decides what happens:

- `0` — setup current, no Claude settings problem: Claude starts.
- `10` — warnings only (setup outdated, no setup record, a setup error, an unreadable Claude settings file): the message stays on screen and the launcher pauses with "Press Enter to start Claude anyway".
- `11` — a Claude settings file sets a launcher variable in its `env` block ([details](../environments/environments.md#claude-settings-must-not-set-launcher-variables)): the launcher stops; Claude does not start.
- any other code — the check could not run: the launcher stops with "setup check could not run (exit N), fix or upgrade the tool env".

Details: [environments.md](../environments/environments.md#how-claudebat-does-it). Repos with copied launchers can add the same block themselves, after the env vars are set and before Claude starts (the `.bat` block needs `setlocal enabledelayedexpansion`). An older copied block using `if errorlevel 1` / `if !` treats `10` and `11` alike as pause-and-continue until replaced.

```bat
REM === Step 5b: Project setup check (mcp-coder setup --check) ===
REM Exit codes: 0 OK, 10 warnings, 11 a Claude settings file overrides a launcher variable.
"!MCP_CODER_VENV_PATH!\mcp-coder.exe" setup --check --project-dir "%CD%"
set "SETUP_RC=!errorlevel!"
if "!SETUP_RC!"=="0" goto :setup_checked
if "!SETUP_RC!"=="10" goto :setup_warned
if "!SETUP_RC!"=="11" goto :setup_blocked
echo ERROR: setup check could not run ^(exit !SETUP_RC!^), fix or upgrade the tool env
exit /b 1
:setup_blocked
echo ERROR: Claude not started - remove the key named above from the Claude settings file.
exit /b 1
:setup_warned
echo.
set /p "_SETUP_PAUSE=Press Enter to start Claude anyway "
:setup_checked
```

```sh
# === Step 5b: Project setup check (mcp-coder setup --check) ===
# Exit codes: 0 OK, 10 warnings, 11 a Claude settings file overrides a launcher variable.
# printf, not read -p: read -p shows no prompt when stdin is not a terminal.
"$MCP_CODER_VENV_PATH/mcp-coder" setup --check --project-dir "$PWD"
rc=$?
case "$rc" in
    0) ;;
    10)
        echo
        printf "Press Enter to start Claude anyway "
        read -r _ || true
        ;;
    11)
        echo "ERROR: Claude not started - remove the key named above from the Claude settings file."
        exit 1
        ;;
    *)
        echo "ERROR: setup check could not run (exit $rc), fix or upgrade the tool env"
        exit 1
        ;;
esac
```

## Enhanced Claude Permissions

> **Customize:** Permissions list (`.claude/settings.local.json`) — tracked in each repo.

- **Purpose:** Pre-approve safe tools while maintaining security
- **Principles:** Only allow tools that change the project folder (git-tracked) or only read. MCP tools before Bash: allow-list the MCP tool (e.g. `mcp__mcp-workspace__git` for `git diff`), Bash only where no MCP tool exists, narrowly (e.g. `Bash(tools/jenkins_builds.sh:*)`)
- **Security:** No system-wide edits, no file deletion outside project. Never allow unrestricted `Bash(*)`
- **Reference:** `.claude/settings.local.json` in this repository. Commit it in each repo (Claude Code may list it in the global git excludes → add it once with `git add -f`). A gitignored personal layout: backlog [#1433](https://github.com/MarcusJellinghaus/mcp_coder/issues/1433)

```json
{
  "permissions": {
    "allow": [
      "mcp__mcp-workspace__read_file",
      "mcp__mcp-workspace__save_file",
      "mcp__mcp-workspace__edit_file",
      "mcp__mcp-workspace__git",
      "mcp__mcp-workspace__github_issue_view",
      "mcp__mcp-tools-py__run_format_code",
      "Skill(check_branch_status)"
    ]
  },
  "enableAllProjectMcpServers": true,
  "enabledMcpjsonServers": ["mcp-tools-py", "mcp-workspace"]
}
```

`permissions.allow` pre-approves tools. `Skill(<name>)` only matters for model-invocable skills; it does not lift `disable-model-invocation` ([agent-permissions.md](agent-permissions.md#agents-cannot-invoke-disable-model-invocation-skills)). `enableAllProjectMcpServers` and `enabledMcpjsonServers` enable the servers defined in `.mcp.json`.

The issue write tools (`github_issue_create`, `github_issue_edit`, `github_issue_comment`, `github_issue_set_status`) are deliberately left out so issue writes prompt in the main session (see [agent-permissions.md](agent-permissions.md)).

This repository commits no `.claude/settings.json` and no `deny` rules. Protected config files rest on Claude Code's built-in protection (native writes to `.mcp.json` and `.claude/` prompt), `.mcp-file-access` (MCP tools refuse writes) and git review ([design concept §3](claude-permissions/design-concept.md#3-mechanisms); deny-rule facts: [How Claude permissions work §4](claude-permissions/how-it-works.md#4-rule-evaluation)).

### Pinning the settings file with `--settings`

Claude Code reads `.claude/settings*.json` from its working directory only, no
walk-up ([How Claude permissions work §2](claude-permissions/how-it-works.md#2-settings-files)).
mcp-coder runs Claude with `cwd = --project-dir`, so your repo's files are found
whatever shell you launch from. Start interactive sessions at the repo root.

mcp-coder commands that drive Claude Code accept `--settings <path>` to
forward a settings file via Claude's native `--settings` flag; it is merged
with the cwd files, not a replacement. The file is not limited to
permissions — it also controls `enabledMcpjsonServers`, `hooks`, `env`,
`model`, `outputStyle`, and the rest of the Claude Code settings schema.

```bash
# Force Claude to use the repo's settings file regardless of cwd
mcp-coder prompt "Analyze code" \
    --mcp-config .mcp.json \
    --settings .claude/settings.local.json
```

With no `--settings` argument, mcp-coder auto-detects
`<project_dir>/.claude/settings.local.json` then
`<project_dir>/.claude/settings.json`. Set a default via
`MCP_CODER_CLAUDE_SETTINGS` or `[claude] default_settings_path` in
`config.toml`. See [Configuration Guide](../configuration/config.md#claude)
for the full resolution chain.

#### Both settings files apply

`--settings` pins **one** file, and mcp-coder passes only one — its
auto-detection prefers `settings.local.json` when both exist. Claude
*additionally* discovers `<project_dir>/.claude/settings.json` and
`.claude/settings.local.json` from its cwd and **merges** them with the
pinned file. A repo holding both files gets both: review a checked-in
`settings.json` for entries you don't want in effect (stale `hooks`, a pinned
`model`, permissive `permissions`).

The copilot provider anchors the same way: `_read_settings_allow` in
`llm/providers/copilot/copilot_cli.py` reads
`<cwd>/.claude/settings.local.json` — the driven project's file, not the
launching shell's.

## Architecture Documentation

> **Customize:** Write your own `docs/architecture/architecture.md` — required by `/implementation_review`.

The `/implementation_review` and `/implementation_review_supervisor` commands check code against `docs/architecture/architecture.md`. This file must exist for code reviews to work. Architecture documentation also enables LLM-assisted codebase navigation.

### Recommended Structure

```
docs/
├── README.md                              (optional)
├── architecture/
│   ├── architecture.md                    (mandatory - used by /implementation_review)
│   ├── architecture-maintenance.md        (optional - when to update architecture.md)
│   └── dependencies/
│       ├── readme.md
│       ├── dependency_graph.html          (generated)
│       ├── pydeps_graph.html              (generated)
│       └── pydeps_graph.dot               (generated)
└── [project-specific docs]
```

**Reference:** See this repository's own [`docs/`](..) folder for a working example of this structure.
