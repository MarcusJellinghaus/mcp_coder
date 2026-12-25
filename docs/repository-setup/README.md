# Repository Setup Guide

Complete guide for setting up repositories to use MCP Coder development workflows.

## Overview

This guide covers the **mandatory** and **optional** components for integrating MCP Coder workflows into your repository.

**Mandatory** - Required for MCP Coder workflows to function:
- GitHub token configuration
- Workflow status labels
- GitHub Actions for automation
- Claude Code configuration

**Optional** - Enhance your development workflow:
- Architecture enforcement tools
- Code quality CI checks
- Development convenience scripts

## What Is Supported

| Project | Support |
|---|---|
| Python, code in `src/` and `tests/` or in the folders named in `pyproject.toml` ([Source layout](python.md#source-layout)) | Supported; `src/<package>/` plus `tests/` recommended |
| Python, code elsewhere (e.g. `server.py` in the root; [Source layout](python.md#source-layout)) | Workflow with checks off; full run untested |
| Other languages | Experimental: `command` toolkit and setup steps in `mcp-coder.toml`; adapt skills and agents by hand. Plan review and part of implement were run on one npm repo |

## Quick Setup Checklist

- [ ] Configure a GitHub token in `~/.mcp_coder/config.toml` ([Configuration Guide](../configuration/config.md)). The token's GitHub user is "you" for `vscodeclaude`: it only opens issues assigned to that user
- [ ] Set up workflow labels with `mcp-coder gh-tool define-labels` ([Label Setup](../getting-started/label-setup.md))
- [ ] Install the GitHub Actions workflows that label new issues and handle `/approve` (generate them with `mcp-coder gh-tool define-labels --generate-github-actions`)
- [ ] Configure a toolkit in `[tool.mcp-coder.toolkit]` ([Toolkits](../configuration/toolkits.md#configure-a-toolkit)) before running `init`: `init` deploys `.claude/knowledge_base/python.md` only when the `mcp-tools-py` toolkit is already configured
- [ ] Deploy Claude skills and agents with `mcp-coder init`; commit the `.gitignore` and `.mcp-file-access` it writes (`/.mcp-coder/*`, `/logs/` and `.scratch/` gitignored, `.scratch/` kept MCP-writable by a rule — [repo.md](repo.md#mcp-file-access-rules-mcp-file-access)). Needs mcp-workspace ≥ `f626cf8` wherever the MCP server runs
- [ ] Add `.claude/CLAUDE.md`, `.mcp.json` plus the platform MCP file for each system you use (`.mcp.macos.json`, `.mcp.linux.json` — [which file](claude-code.md#platform-specific-configuration)) and `docs/architecture/architecture.md` to the repository (the architecture document is required by `/implementation_review` and `/implementation_review_supervisor`)
- [ ] For interactive sessions: add a `[vscodeclaude]` section (`workspace_base`, `max_sessions`) to `config.toml` and trust the workspace folder once in VS Code ([VSCodeClaude guide](../coordinator-vscodeclaude.md))
- [ ] For unattended runs: add a `[jenkins]` section and a `[coordinator.repos.<name>]` section (`repo_url`, `executor_job_path`, `github_credentials_id`), and set up the Jenkins executor job ([Jenkins setup](jenkins.md)). Without Jenkins, run the stages by hand
  - Labels advance and failures are commented on the issue by default. Set `update_issue_labels = false` or `post_issue_comments = false` for the repo to opt out
  - Optional: `auto_review_plan` and `auto_review_implementation` (default `false`) replace the interactive review with an automated one that hands over to you when it needs a human
  - Optional: `issue_conversation` (default `false`) turns on the `/analyse` and `/analyse_auto` GitHub commands and coordinator pickup of `status-11` / `status-11a` ([process 11](../processes-prompts/processes/11-automated-issue-analysis.md))
  - Optional: `auto_merge` (default `false`) squash-merges the PR once CI is green on HEAD — read the [caveats](../configuration/config.md#auto-merge) first
- [ ] Declare the setup steps in `[tool.mcp-coder.setup]`, or rely on the Python default, and check them with `mcp-coder setup` ([Project setup](../configuration/setup.md))
- [ ] Run `mcp-coder verify` in the repository, then test the workflow with a sample issue (see [Testing Your Setup](#testing-your-setup))

## Adopting an Existing Project

1. Add only the mcp-coder files, with checks off.
2. Turn the checks on.

**Checks off** means all of:

- empty `implement_task`, `implement_final`, `rebase` and `rebase_automated` bindings;
- `format_code = false`;
- a line in the repo's `.claude/CLAUDE.md` saying that checks are off.

A toolkit is still required. `toolkit = "command"` alone does not turn checks off.

A Python repo configures the `mcp-tools-py` toolkit from the start. Step 2 is then only:
remove the empty bindings and the "checks are off" line in `.claude/CLAUDE.md`.
`format_code = false` can go once a formatter is declared.

```toml
# mcp-coder.toml
[tool.mcp-coder]
format_code = false

[tool.mcp-coder.toolkit]
toolkit = "mcp-tools-py"

[tool.mcp-coder.toolkit.bindings]
implement_task = []
implement_final = []
rebase = []
rebase_automated = []

# Only if the default install doesn't fit:
[tool.mcp-coder.setup]
steps = [
  { name = "venv", argv = ["uv", "venv", "--allow-existing", "--python", "3.11", ".venv"] },
  { name = "deps", argv = ["uv", "pip", "install", "--python", ".venv", "-r", "requirements.txt"], inputs = ["requirements.txt"] },
]
```

Why start with checks off:

- Existing findings cost up to 3 fix turns per task, pull unrelated fixes into the diff and
  stop the run at the final checks.
- The formatter rewrites the source, test and script folders, and fails if no formatter is
  declared.

If the default `python` setup step doesn't fit, declare `[tool.mcp-coder.setup]` steps
([Project setup](../configuration/setup.md)).

### Forks

- Issues are off by default in a fork. Enable them in the repo settings; the documented
  fine-grained token can't.
- GitHub may keep Actions disabled in a fork until you enable them. Both issue workflows
  need them.
- Keep upstream files unchanged where possible.
- Start upstream PR branches from `upstream/main`.

## Non-Python Repos

- **Config.** A root `mcp-coder.toml` with the `command` toolkit ([Command toolkit](../configuration/toolkits.md#command-toolkit)) and `[tool.mcp-coder.setup]` ([Project setup](../configuration/setup.md)). All keys: [Project config](../configuration/project-config.md). A root `mcp-coder.toml` works for Python repos too; example: [Adopting an Existing Project](#adopting-an-existing-project).
- **`verify` PROJECT rows** for a repo with only `mcp-coder.toml`, in order:
  - `Project config`: `[OK] mcp-coder.toml` (`[WARN] none` only without any project config file);
  - `.mcp-file-access`;
  - `format_code`;
  - `Toolkit`, naming its source (e.g. `command (mcp-coder.toml)`), with its action groups;
  - `Setup`, with the setup state (`current`, `outdated: <reason>`, `no record`) and a sub-row per problem ([Check the config](../configuration/setup.md#check-the-config));
  - the key-warning rows, labelled with the file.

  The `legacy format_code` and `check_type_hints` rows don't appear: they read `pyproject.toml` only.
- **Setup commands** must be lockfile-frozen: [Changed files](../configuration/setup.md#changed-files).
- **Exit codes.** `npm run` passes a script's exit code on unchanged, also across `&&`. Tools that exit with a count need a range: [`exit_codes`](../configuration/toolkits.md#defaults) and the dependency-cruiser note in [Step fields](../configuration/toolkits.md#step-fields).
- **JUnit reports:** [npm example](../configuration/toolkits.md#npm).
- **Deployed skills:** adapt them to your stack: [Adapting Deployed Files](#adapting-deployed-files-non-python-repos).

### Adapting Deployed Files (Non-Python Repos)

`mcp-coder init` deploys generic skills, agents and knowledge base; it adds
`.claude/knowledge_base/python.md` only with the `mcp-tools-py` toolkit. In any other repo,
adapt:

- `.claude/CLAUDE.md`: map formatting, checks and tests (and any dead-code or architecture
  checks) to your tools. The skills and agents refer to them by purpose.
- Agents' `tools:` and skills' `allowed-tools`: they name `mcp__mcp-tools-py__*` tools;
  replace or remove them.
- Knowledge base: add language notes for your stack if reviews should apply them.

This is a reminder, not a complete list. Refresh deployed files with
`mcp-coder init --just-skills --update` (preview with `--dry-run`).

## Detail Documentation

| Topic | File | Applies to |
|---|---|---|
| GitHub-side: tokens, labels, actions, CI, badges, dependabot | [github.md](github.md) | Any target repo |
| Jenkins: API user permissions, credentials, coordinator job setup | [jenkins.md](jenkins.md) | Repos dispatched by the coordinator |
| Claude Code: `.claude/`, `.mcp.json`, launchers, architecture docs | [claude-code.md](claude-code.md) | Any target repo |
| Agent permissions: how `.claude/agents/*.md` are wired, and what their allow hooks do and do not enforce | [agent-permissions.md](agent-permissions.md) | Any target repo — reference only, `mcp-coder init` does not deploy `docs/` |
| Copilot CLI: file compatibility, Copilot-specific flags | [copilot.md](copilot.md) | Any target repo |
| Generic repo conventions: `.gitattributes`, `.gitignore`, `.mcp-file-access`, file size | [repo.md](repo.md) | Any target repo |
| Python-specific: `pyproject.toml`, linters, formatters, architecture enforcement | [python.md](python.md) | Python target repos only |
| Quality and security checks: which automated checks run, and why | [quality-and-security-checks.md](quality-and-security-checks.md) | Reference setup for Python repos: the MCP tools work anywhere, the CI jobs and config are mcp-coder's |
| mcp-coder maintainer tools: design docs, mlflow tools, internal scripts | [internal.md](internal.md) | mcp-coder repo only |

## Minimal File List

The smallest set of files a repo needs for the workflows:

- the rows marked **Mandatory = Yes** in [Files Shared With Other Projects](#files-shared-with-other-projects);
- the toolkit table `[tool.mcp-coder.toolkit]` in `pyproject.toml` or `mcp-coder.toml` ([Toolkits](../configuration/toolkits.md#configure-a-toolkit));
- the MCP file for each system you use ([which file](claude-code.md#platform-specific-configuration));
- `[tool.mcp-coder.setup]` steps, only if the default doesn't fit ([Project setup](../configuration/setup.md)).

## Files Shared With Other Projects

The following files in this repository serve as references/templates for other projects adopting MCP Coder workflows. The **Category** column tells you whether a file applies to your project.

**Categories:**
- **G** = General — applies to any target repo using mcp-coder
- **P** = Python — only applies to Python target repos
- **I** = Internal — used in mcp-coder repo only, not for target repos

| File / Folder | Cat | Mandatory? | Copy as-is? | What to adjust |
|---|---|---|---|---|
| `.claude/CLAUDE.md` | G | Yes | No | Project conventions, tool list, allowed commands; requires an mcp-workspace version with the git-write tools (mcp-workspace#220) and `github_issue_set_status` |
| `.claude/skills/` | G | Yes | Mostly | Repo-specific paths/commands inside individual SKILL.md files; requires an mcp-workspace version with the git-write tools (mcp-workspace#220) and `github_issue_set_status` |
| `.claude/agents/commit-pusher.md` | G | No | Yes | Requires an mcp-workspace version with the git-write tools (mcp-workspace#220). Its frontmatter hook allows `git_commit` / `git_push` only in a trusted folder; untrusted or `-p` → they prompt (interactive) or are denied (`-p`) |
| `.claude/agents/issue-updater.md` | G | No | Yes | Requires an mcp-workspace version with `github_issue_edit`; cross-repo updates also need `get_reference_projects` and the target configured as an mcp-workspace reference project with a `url`. Its frontmatter hook allows `github_issue_edit` only in a trusted folder |
| `.claude/agents/issue-approver.md` | G | No | Yes | Requires the status labels and an mcp-workspace version with `github_issue_set_status` and `get_reference_projects`; cross-repo approval also needs the target configured as an mcp-workspace reference project with a `url` (explicit `url=` or detected from its checkout's git `origin`). Its frontmatter hook allows `github_issue_set_status` only in a trusted folder |
| `.claude/agents/epic-run-operator.md` | G | No | Yes | Launched by `/epic_run`; deployed by `init` — its hook runs `mcp-coder gh-tool epic-run-hook`. The hook allows `git_branch`, `git_branch_delete`, `github_issue_set_status` and `Bash` only for exactly `mcp-coder gh-tool merge-pr <N>`, optionally with `--repo`, redirected to its log file ([patterns](agent-permissions.md)), in a trusted folder |
| `.claude/skills/epic_run/` | G | No | Yes | Deployed by `init`; routes merges, branch and status writes through `epic-run-operator`. What another repo needs to run it: [Running `/epic_run` in another repo](agent-permissions.md#deployment) |
| `.claude/agents/issue-analyst.md` | G | No | Yes | Launched by `/issue_analyse_supervisor` and `/epic_run`; needs `.claude/skills/issue_analyse/` and the tools it lists allow-listed in `.claude/settings.local.json` |
| `.claude/agents/plan-engineer.md` | G | No | Yes | Launched by `/plan_review_supervisor`; needs `.claude/skills/plan_review/`, `plan_update/` and its tools allow-listed |
| `.claude/agents/code-engineer.md` | G | No | Yes | Launched by `/implementation_review_supervisor`; needs `.claude/skills/implementation_review/`, `check_branch_status/` and its tools allow-listed |
| `.claude/knowledge_base/planning_principles.md` | G | No | Yes | — |
| `.claude/knowledge_base/refactoring_principles.md` | G | No | Yes | — |
| `.claude/knowledge_base/software_engineering_principles.md` | G | No | Yes | — |
| `.claude/knowledge_base/python.md` | P | No | Yes | Deployed only with the `mcp-tools-py` toolkit |
| `.claude/settings.local.json` | G | No | Mostly | Permissions list — tracked in the target repo; the permission entries differ per repo |
| `.mcp.json` (+ `.mcp.macos.json`, `.mcp.linux.json`) | G | Yes | No | Server paths, project name, `--test-folder`, reference projects; one per system you use, commit them |
| `.github/workflows/label-new-issues.yml` | G | Yes | Yes | — |
| `.github/workflows/approve-command.yml` | G | Yes | Yes | — |
| `.github/workflows/analyse-command.yml` | G | No | Yes | Handles `/analyse` and `/analyse_auto`. Generated by `mcp-coder gh-tool define-labels --generate-github-actions` only when `issue_conversation` is on; not committed in this repo |
| `.github/workflows/ci.yml` | P | No | No | Python version, package name, test paths, coverage badge filename (`<repo>-coverage.json`) |
| `.github/dependabot.yml` | G | No | Yes | — |
| `.github/workflows/scorecard.yml` | G | No | Yes | — |
| `SECURITY.md` | G | No | No | Adjust contact and scope |
| `.mcp-file-access` | G | Yes | No | Written by `mcp-coder init` (template rules: [repo.md](repo.md#mcp-file-access-rules-mcp-file-access)); add repo-specific rules by hand |
| `.gitattributes` | G | No | Yes | — |
| `.large-files-allowlist` | G | No | No | Files exempt from size limits |
| `claude_local.bat` / `claude.bat`, `claude_local.sh` / `claude.sh` | G | No | Mostly | Path to Claude if non-standard: `claude.exe` in the `.bat`, `CLAUDE_BIN` in the `.sh` |
| `docs/architecture/architecture.md` | G | Yes | No | Write your own — required by `/implementation_review` |
| `pyproject.toml` | P | No | No | Use as a dependency/config reference, not a copy |
| `mcp-coder.toml` | G | No | No | Not in this repo; any repo may keep `toolkit`, `setup`, `format_code` and `prompts` here (only `install` / `install-from-github` are `pyproject.toml`-only). Templates: [toolkits.md](../configuration/toolkits.md#npm), [setup.md](../configuration/setup.md#examples) |
| `.python-version` | P | No | No | Pin to your Python version |
| `.importlinter` | P | No | No | Package names, contract definitions |
| `tach.toml` | P | No | No | Module boundaries for your package |
| `vulture_whitelist.py` | P | No | No | Project-specific false positives |
| `tools/check_no_url_deps.py` | P | No | Yes | — |
| `tools/read_github_deps.py` | P | No | Yes | — |
| `tools/ci_coverage_summary.py` | P | No | Mostly | `ROOT_PACKAGE`, caveat text |
| `tools/check_forbidden_calls.py` | P | No | No | docstring, `_QUALITY_TOOLS`, `RULES` |
| `tools/forbidden_calls_check.{sh,bat}` | P | No | Yes | — |
| `tools/reinstall_local.{sh,bat}` | P | No | Yes | — |
| `tools/tach_docs.py` | P | No | No | title, module list, output dir |
| `tools/tach_docs.{sh,bat}` | P | No | Mostly | output paths in comments |
| `tools/pydeps_graph.{sh,bat}` | P | No | Mostly | package path, output dir |
| `tools/__init__.py` | P | No | Yes | — |
| `tools/test_profiler*.bat`, `tools/test_profiler.md`, `tools/test_profiler_plugin/` | P | No | Yes | — |
| `tools/get_pytest_performance_stats.bat` | P | No | No | marker list |
| `tools/lychee_check.{sh,bat}` | G | No | Mostly | file list |
| `icoder_local.bat` | I | — | — | mcp-coder repo only |
| `tools/mlflow/*` (start_mlflow, get_*mlflow*, inspect/search, extract/analyze permission events) | I | — | — | mcp-coder repo only |
| `tools/safe_delete_folder.py` | I | — | — | mcp-coder repo only |
| `.run/` | I | — | — | IDE configs, mcp-coder repo only |
| `.github/workflows/publish.yml` | I | — | — | mcp-coder repo only |

**Notes:**

- **Mandatory** = required for MCP Coder workflows to function. **Optional** files enhance the workflow but are not required.
- **Copy as-is = Yes** means the file works in any project without edits. **Mostly** means small path tweaks may be needed. **No** means the file is project-specific and must be authored or adapted.
- Skills, knowledge base, and agents are deployed via `mcp-coder init`. Default `init` keeps existing files; after upgrading mcp-coder, refresh them with `mcp-coder init --just-skills --update`. Other files must be re-pulled manually.

## Target-Repo Contracts

What a repo must declare about itself to be installed into and driven by mcp-coder. `validate_target_repo` checks these rows at VSCodeClaude launch; the Python rows only when the setup steps include the `python` built-in.

| Contract | Declared / enforced by | Fails how |
|---|---|---|
| ships `.mcp.json` (`.mcp.macos.json` on macOS, `.mcp.linux.json` on Linux) | `workspace._MCP_CONFIG_FILES`, `validate_mcp_json` | `FileNotFoundError` at launch — fatal |
| setup steps | [`[tool.mcp-coder.setup]`](../configuration/setup.md), default `python` built-in when `pyproject.toml` exists | invalid table warned at launch; `mcp-coder setup` fails |
| extras to install | `[tool.mcp-coder.install] extras`, default `dev` when the project defines it, else plain `uv sync` ([details](../configuration/setup.md#built-in-python)) | packaged project without `[project]` and no declared extras: `uv sync` error — warn |
| `[tool.mcp-coder.install-from-github]` for sibling pinning | `pyproject_config.get_github_install_config` | silently no overrides — warn |
| venv at `<repo>/.venv` | installer, `uv sync`, `session_setup` | two venvs / empty venv — warn |
| post-install checks | `[tool.mcp-coder.install] post_install_checks`, optional | install exits 1; malformed value warned at launch |

Python repos must **track or ignore `uv.lock`**: `uv sync` creates a missing one and rewrites a stale one, and `mcp-coder setup` fails on files it changed or created ([Changed files](../configuration/setup.md#changed-files)).

## Testing Your Setup

### Verification Steps

**0. Check the whole setup:**
```bash
mcp-coder verify
```
It checks your `config.toml` (including unknown keys), the project config (`[tool.mcp-coder]` keys, toolkit, setup), git, GitHub, Jenkins, the Claude CLI, the LLM provider and the MCP servers. For the Jenkins side, `mcp-coder coordinator --dry-run --repo <name> --branch-name main` triggers a real build but changes no issues or labels.

**1. Test label creation:**
```bash
mcp-coder gh-tool define-labels --dry-run
# Should show configured labels
```

**2. Test issue automation:**
- Create a new issue in GitHub
- Verify it gets `status-01:created` label automatically
- Comment `/approve` on the issue
- Verify it promotes to `status-02:awaiting-planning`

**3. Test MCP integration:**
```bash
mcp-coder prompt "List files in src/" --mcp-config .mcp.json

# Optionally pin the Claude Code settings file too
mcp-coder prompt "List files in src/" --mcp-config .mcp.json --settings .claude/settings.local.json
```

## Related Documentation

- **[Claude Code Configuration](../configuration/claude-code.md)** - Installing Claude Code and the Windows launcher
- **[Copilot CLI Setup](copilot.md)** - GitHub Copilot CLI file compatibility and configuration
- **[CLI Reference](../cli-reference.md)** - Complete mcp-coder command documentation
- **[Configuration Guide](../configuration/config.md)** - User and system configuration
- **[Development Process](../processes-prompts/development-process.md)** - Complete workflow methodology
- **[Claude Code Cheat Sheet](../processes-prompts/claude_cheat_sheet.md)** - Slash command reference
