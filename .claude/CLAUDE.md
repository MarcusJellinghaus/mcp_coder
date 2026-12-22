## About this repo

`mcp-coder` is a CLI and workflow orchestrator for LLM sessions, using Claude Code or langchain as backend.

## MCP Tools — mandatory

**Do NOT use native Claude Code file tools** (`Read`, `Write`, `Edit`, `Glob`, `Grep`, `Bash`) for any operation that has an MCP equivalent. Always use the `mcp__mcp-workspace__*` tools instead. This applies to all file reading, writing, editing, searching, listing, and git operations. If no MCP equivalent exists, use Bash. Check the tool mapping table below first.

**Justify any native tool.** Before Read, Write, Edit, Glob, Grep, or Bash, say in chat, on two lines:

- *What it does* — one sentence.
- *Why MCP doesn't* — which tool you'd have used, and what stops it.

If you can't name the gap, use the MCP tool. Exempt: the approved commands under Git operations.

**Protected files** (`.mcp*.json`, `.claude/settings*.json`, `.mcp-file-access`): MCP refuses writes to them by design. Stop and ask the user to edit the file — a refusal is not a gap, so never fall back to Edit/Write, Bash or PowerShell.

**No session scratchpad.** MCP tools can't write outside the project. Temporary files go in `.scratch/`. Other sessions may share this folder: name your files by issue or topic, and delete only the files you wrote (`delete_this_file`) or a `.scratch/` subfolder you created (`delete_directory(<subfolder>, recursive=True)`) — never `.scratch/` itself. The user deletes `.scratch/` by hand, when no session runs in this folder. Exception to the clean-up: `.scratch/logs/` (analysis logs, `/epic_run` journals) is kept. No session deletes anything there.


### Tool mapping

| Task | MCP tool |
|------|----------|
| Read file | `mcp__mcp-workspace__read_file` |
| Edit file | `mcp__mcp-workspace__edit_file` |
| Write file | `mcp__mcp-workspace__save_file` |
| Append to file | `mcp__mcp-workspace__append_file` |
| Delete file | `mcp__mcp-workspace__delete_this_file` |
| Delete directory (`rmdir`; `rm -r` with `recursive=True`) | `mcp__mcp-workspace__delete_directory` |
| Move file | `mcp__mcp-workspace__move_file` |
| List directory | `mcp__mcp-workspace__list_directory` |
| Search files | `mcp__mcp-workspace__search_files` |
| Read reference project | `mcp__mcp-workspace__read_reference_file` |
| List reference dir | `mcp__mcp-workspace__list_reference_directory` |
| Get reference projects | `mcp__mcp-workspace__get_reference_projects` |
| Search reference files | `mcp__mcp-workspace__search_reference_files` |
| Copy files from a reference project | `mcp__mcp-workspace__copy_reference_files` |
| Get base branch | `mcp__mcp-workspace__get_base_branch` |
| Check file size | `mcp__mcp-workspace__check_file_size` |
| Check branch status | `mcp__mcp-workspace__check_branch_status` |
| Run pytest | `mcp__mcp-tools-py__run_pytest_check` |
| Run pylint | `mcp__mcp-tools-py__run_pylint_check` |
| Run mypy | `mcp__mcp-tools-py__run_mypy_check` |
| Run vulture | `mcp__mcp-tools-py__run_vulture_check` |
| Run lint-imports | `mcp__mcp-tools-py__run_lint_imports_check` |
| Run ruff check | `mcp__mcp-tools-py__run_ruff_check` |
| Run ruff fix | `mcp__mcp-tools-py__run_ruff_fix` |
| Run bandit | `mcp__mcp-tools-py__run_bandit_check` |
| Run tach | `mcp__mcp-tools-py__run_tach_check` |
| Format code (project's configured formatter) | `mcp__mcp-tools-py__run_format_code` |
| Check a Python semantic before claiming it | scratch probe — see [Scratch probes](#scratch-probes) |
| Get library source of installed deps (never `python -c "__file__"` + cat site-packages) | `mcp__mcp-tools-py__get_library_source` |
| Search installed deps / stdlib source | `mcp__mcp-tools-py__search_library_files` |
| Run deptry | `mcp__mcp-tools-py__run_deptry_check` |
| Refactoring | `mcp__mcp-tools-py__move_symbol`, `move_module`, `rename_symbol`, `list_symbols`, `find_references` |
| Git read-only (status, diff, log, show, fetch, ls_tree, ls_files, ls_remote, rev_parse, branch list) | `mcp__mcp-workspace__git` |
| Git write (switch/create branch, delete branch, commit, push, force-push after rebase) | `mcp__mcp-workspace__git_branch`, `git_branch_delete`, `git_commit`, `git_push`, `git_push_force` |
| View GitHub issue | `mcp__mcp-workspace__github_issue_view` |
| List GitHub issues | `mcp__mcp-workspace__github_issue_list` |
| View GitHub PR | `mcp__mcp-workspace__github_pr_view` |
| Search GitHub issues/PRs | `mcp__mcp-workspace__github_search` |
| Create GitHub issue | `mcp__mcp-workspace__github_issue_create` |
| Edit GitHub issue | `mcp__mcp-workspace__github_issue_edit` |
| Comment on GitHub issue | `mcp__mcp-workspace__github_issue_comment` |
| Set issue workflow status | `mcp__mcp-workspace__github_issue_set_status` |
| Sub-issues (list, link, unlink) | `mcp__mcp-workspace__github_subissue_list`, `github_subissue_add`, `github_subissue_remove` |
| Issue blocked-by links (add, remove) | `mcp__mcp-workspace__github_issue_blocked_by_add`, `github_issue_blocked_by_remove` |
| Create GitHub PR | `mcp__mcp-workspace__github_pr_create` |
| Reply to / resolve PR review comment | `mcp__mcp-workspace__github_review_comment_reply`, `github_review_thread_resolve` |
| List GitHub labels | `mcp__mcp-workspace__github_label_list` |

**`git_commit`:** always pass `paths`, never `all=True` — `all` is `git add -A`, which commits every untracked file that isn't gitignored (stray downloads, notes, files other sessions left behind).

Sibling repos are readable in full via the reference tools and `git` with `reference_name` (`get_reference_projects` lists them). Check there before asking about another repo. The GitHub issue/PR read tools and the issue write tools also take `reference_name` for reference projects. That is the only cross-repo route; for repos that aren't reference projects, stop and report.

## Code quality checks

After making code changes, run:

```
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
mcp__mcp-tools-py__run_pytest_check
```

All checks must pass before proceeding.

**Pylint:** runs in CI only, on every push — not per change, and not in the local check gates (`implement_final`, `mcp-coder rebase`). Run `mcp__mcp-tools-py__run_pylint_check` only when CI reports a pylint finding, or when the issue or the user asks for it. A check list in a plan step or tracker sub-task does not count as asking.

**Ruff:** use `mcp__mcp-tools-py__run_ruff_check`. Do not call `ruff` directly.

**Pytest:** while working, run only the tests of the modules you changed: relative test-file paths in `extra_args`, plus the unit filter (an absolute path is ignored and the whole suite runs; a path without the filter also runs that file's integration tests). Run the full unit suite once, before you finish. If that run fails, fix and re-run only the failed tests and the changed modules' tests, not the full suite again.

If a changed module's tests carry an integration marker, run them with that marker only when they need nothing but local tools (e.g. `git_integration`). Run integration groups that call external services (Claude CLI, Copilot, Jenkins, LLM providers, GitHub) only when the change is about them or the issue asks.

The unit filter excludes every marker ending in `integration`, as the `implement_final` gate's `test@quick` does. Pass it via `markers=`; don't also pass `-m` in `extra_args` (it is dropped). `-n auto` and `--tb=short` are already in `addopts`.

```python
# Targeted: tests of the changed modules (relative paths)
mcp__mcp-tools-py__run_pytest_check(markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not toolkit_integration and not crash_logging_integration"], extra_args=["tests/utils/test_toolkit_runner.py"])

# Full unit suite (once, before you finish)
mcp__mcp-tools-py__run_pytest_check(markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not toolkit_integration and not crash_logging_integration"])

# Specific integration tests
mcp__mcp-tools-py__run_pytest_check(markers=["git_integration"])
```

Markers: `git_integration`, `claude_cli_integration`, `copilot_cli_integration`, `install_integration`, `jenkins_integration`, `langchain_integration`, `llm_integration`, `mlflow_integration`, `setup_integration`, `textual_integration`, `hub_probe_integration`, `hub_ui_integration`, `toolkit_integration`, `crash_logging_integration`.

When debugging test failures, add `"-v", "-s"` to extra_args.

## Scratch probes

Don't assert Python behaviour you haven't run. Probe it:

```python
mcp__mcp-workspace__save_file(".scratch/test_probe_<issue or topic>.py", ...)
mcp__mcp-tools-py__run_pytest_check(extra_args=["-p", "no:cacheprovider", ".scratch/test_probe_<issue or topic>.py"])
```

A path argument scopes the run, so a probe costs seconds. Delete your probe file when done (`delete_this_file`); CI still blocks any PR carrying one. `.scratch/` is gitignored; the `read-write /.scratch/` rule in `.mcp-file-access` keeps it writable for the MCP file tools.

Never use `python -c` via Bash. If you reason instead of running, label the conclusion analytical.

## Git operations

**Allowed commands via Bash tool.** These have no MCP equivalent — use Bash directly. Skills that instruct bash commands (e.g. `git rebase`) must also use Bash.

```
git add / rebase / push --force-with-lease
```

**Status labels:** `github_issue_create` and `github_issue_edit` reject `status-*` labels; use `mcp__mcp-workspace__github_issue_set_status` to change issue workflow status (`from_status` guards the current status; `reference_name` for reference projects).

**Privileged agents:** `commit-pusher`, `issue-updater`, `issue-approver` and `epic-run-operator` each carry a frontmatter `PreToolUse` hook that allows their extra tools without a prompt — `git_commit` and `git_push` for `commit-pusher`, `github_issue_edit` for `issue-updater`, `github_issue_set_status` for `issue-approver`, `Bash` (only `mcp-coder gh-tool merge-pr <N>`, optionally with `--repo`, redirected to its log file), `git_branch`, `git_branch_delete` and `github_issue_set_status` for `epic-run-operator` (the `mcp-coder gh-tool epic-run-hook` command). No `bypassPermissions`. Frontmatter hooks are skipped in untrusted folders and under `-p` → there the tools prompt (interactive) or are denied (`-p`). That is an ergonomics device, not access control — any session can launch them. Only `epic-run-operator` has `Bash`, limited by its hook command to one command. Rationale and limits: `docs/repository-setup/agent-permissions.md` in the mcp-coder repository.

**Calling mcp-coder:** bare `mcp-coder` uses the tool env (stable install). To test local source changes, use `.venv\Scripts\python -m mcp_coder <args>`. See [`docs/environments/environments.md`](../docs/environments/environments.md#calling-mcp-coder-explicitly).

**Compact diff:** use `mcp__mcp-workspace__git` for code review. Has compact diff built-in with exclude pattern support.

**Before every commit:** run `mcp__mcp-tools-py__run_format_code`, then `mcp__mcp-workspace__git_commit`.

**Bash discipline:** no `cd` prefix, no `git -C` — commands already run in the project directory. Don't chain approved with unapproved commands. Run them separately.

**Commit messages:** standard format. See Writing style for length. No attribution footers.

## Jenkins

- Connection or `401`/`403` errors: `mcp-coder verify` (JENKINS sections).
- Status check of recent runs: follow `tools/jenkins_status_check.md`.
- Follow one issue's builds live until something needs a look: `/jenkins_watch <issue>` (runs `mcp-coder watch --output …` in the background; a Monitor on `mcp-coder watch --follow` reports each new build and status change in the chat; logs go to `.scratch/jenkins_watch_<issue or all>_<date>/`, deleted when the watch ends).
- Recent builds: `tools/jenkins_builds.sh [--limit N] [--job PATH | --all-jobs] [--status failure,...] [--name-pattern REGEX]`
- Download console logs: `tools/jenkins_download_logs.sh [--status ...] [--name-pattern REGEX] --outdir .scratch/jenkins_logs_<issue or topic>_<date>` — writes an `index.csv` alongside; read them with `read_file`, delete that run folder when done.
- Download one build's console log: `tools/jenkins_download_log.sh <job_path> <number> <output_file>`, e.g. `tools/jenkins_download_log.sh Windows-Agents/Executor 2935 .scratch/jenkins_logs_<issue or topic>_<date>/Executor_2935.txt` (the tool creates parent folders). No default job. The output path must be readable for MCP (e.g. not under `logs/`) — `read_file` refuses gitignored paths unless `.mcp-file-access` exposes them; `.scratch/` works (its `read-write` rule), delete the run folder afterwards.
- Without `--job`, `jenkins_builds` and `jenkins_download_logs` default to the `executor_job_path` shared by `[coordinator.repos.*]` in the user config. `--limit` above 100 switches to an `allBuilds` query. On a cold Jenkins that can exceed the 30 s client timeout even for the executor job alone; a rerun soon after is fast. Avoid `--all-jobs` with `--limit` above 100: it also loads the Coordinator's history and times out.
- `--name-pattern` matches the build display name before `--limit` applies; workflow builds are labelled like `mcp_coder - #1346 - implement - #2559` (`" - #\d+$"`).
- Analyse failures: `tools/jenkins_classify_logs.sh --logdir .scratch/jenkins_logs_<issue or topic>_<date>` (the download's `--outdir`) tags the logs with issue ids from `tools/jenkins_issue_patterns.toml`. Follow `tools/jenkins_issue_analysis.md`.
- LLM side of a run (prompt, tool calls, errors): `tools/mlflow/`, read its README first. API errors such as 529 appear only in the Claude Code transcript (`~/.claude/projects/<sanitised cwd>/*.jsonl` on the machine that ran the session).
- Where a run's time goes (per workflow, per build) and which logs cover it: `tools/workflow_timing/`, read its README first.

## Shared Libraries

This repo uses `mcp-coder-utils` for subprocess execution, logging, redaction, the toolkit contract, the user app data directory, status-check rendering, and line endings / path containment. Shim modules in `src/mcp_coder/utils/` re-export the upstream API:

| Shim module | Upstream module | Key imports |
|-------------|-----------------|-------------|
| `mcp_coder.utils.subprocess_runner` | `mcp_coder_utils.subprocess_runner` | `execute_command`, `execute_subprocess`, `CommandResult`, `CommandOptions`, `launch_process`, `prepare_env` |
| `mcp_coder.utils.subprocess_streaming` | `mcp_coder_utils.subprocess_streaming` | `stream_subprocess`, `StreamResult` |
| `mcp_coder.utils.log_utils` | `mcp_coder_utils.log_utils` + `redaction` | `setup_logging`, `log_function_call`, `OUTPUT`, `REDACTED_VALUE`, `RedactableDict` |
| `mcp_coder.utils.toolkit` | `mcp_coder_utils.toolkit` | `Toolkit`, `ToolkitInfo`, `ActionRequest`, `ActionResult`, `Finding`, `VerifyItem`, `validate_params` |
| `mcp_coder.utils.toolkit_contract` | `mcp_coder_utils.toolkit_contract` | `check_toolkit` |
| `mcp_coder.utils.user_app_data` | `mcp_coder_utils.user_app_data` | `get_user_app_data_dir` |
| `mcp_coder.utils.verify_render` | `mcp_coder_utils.verify_render` | `STATUS_SYMBOLS`, `Row`, `Line`, `SectionBuilder`, `hint_row`, `render_rows` |
| `mcp_coder.utils.fs` | `mcp_coder_utils.fs` | `write_text`, `dominant_newline`, `normalize_line_endings`, `check_path_within` |

**Rules:**
- Always import through the local shims (`from mcp_coder.utils.<module> import ...`), never from `mcp_coder_utils` directly. Enforced by import-linter (`mcp_coder_utils_isolation` contract).
- Do not reimplement utilities that exist in mcp-coder-utils. When in doubt, check the source first.
- Full source: reference project `mcp-coder-utils` — use `mcp__mcp-workspace__read_reference_file`.

## Writing style

Before sending, cut any sentence that doesn't tell the reader something new or change what they do next — chat, commits, PRs, docs, comments, skill output alike. No pleasantries, no hedging, no filler opens or closes; hedge only when the uncertainty changes the action. Stay readable: short clauses or arrow chains over dense paragraphs; lead with the outcome.

Don't restate investigation the tool calls already show (file reads, searches, test runs). In chat, give the conclusion and the decision points only — not a narrated walkthrough of how you got there.

**Chat answers: short and plain.** Aim for one screen.
- First line answers the question asked, in plain words.
- Explain *what it does* and *why it matters*, not where it lives. File paths, line numbers, function names and contract IDs only when I need them to act.
- One recommendation, not a menu. Options only when the choice is really mine — at most three, one line each.
- A three-line example beats a table or a paragraph.
- Detail goes into the issue, plan or file, not the chat.
- Before sending: would someone who hasn't seen the code follow it? If not, cut and simplify.

Code comments and docstrings, tests included, say what the code does and why it must stay that way — not what changed or which issue changed it; that belongs in the commit message.

## Progress during loops

Repeating the same action across 3+ items (e.g. files, issues, repos) → one short line per item as it completes, not just a final summary.

## Asking questions

Never use the AskUserQuestion tool. Ask questions as plain text in the chat.

## Obsidian knowledge base

Shared knowledge base across my repos (`obsidian-dev-wiki`), via the `obsidian-wiki` MCP server.

Automated runs (headless `mcp-coder` steps, bots) have no wiki: skip it there. Its absence is not an MCP outage.

**Read at the start of non-trivial work:** `Home.md` (index), the `Repos/<current repo>.md` note, and any `Processes/` or `Technologies/` note matching the task. If a process note covers the task, follow it rather than improvising.

**Write only what passes all three tests:**

- *durable* — still true in 6 months (not status, versions, or task state)
- *general* — applies beyond the one issue that produced it
- *homeless* — no better place already exists

Existing homes, check before writing: code and docstrings; the repo's `docs/`; CLAUDE.md for how-I-work rules; the GitHub issue for a single defect's root cause; git history for what changed when.

**Always write to `Field Notes/`**, for Marcus to promote. Only edit `Repos/`, `Processes/`, `Plans/` or `Technologies/` when Marcus explicitly asks for it. If an existing note already covers the topic, name it in the Field Note (`Promote into [[Note Name]]`) instead of editing that note. Follow `Conventions.md` for frontmatter and naming.

## MCP server issues

Alert immediately if MCP tools are not accessible — this blocks all work.
