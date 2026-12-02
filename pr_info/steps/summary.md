# Summary — #1534 gh-tool merge-pr: guarded squash-merge for /epic_run

## Goal

New command `mcp-coder gh-tool merge-pr <issue>`: a **tool, not a workflow step**. It finds the
issue's open PR, runs the showstopper checks on the PR's head SHA through the GitHub API and
squash-merges with the SHA guard, or refuses. It writes nothing else: no labels, no comments, no
rebase, no push, no local git changes.

- stdout: exactly one result line — `merged PR #<pr> into <base>` or `refused: <token>`.
- stderr: log lines (including the shared code's `Auto-merge: …` lines).
- Exit codes: `0` merged, `1` refused, `2` error.

`/epic_run` then runs it on `status-10` instead of stopping for the user to merge.

## Architectural / design changes

### 1. Neutral helpers in `workflow_steps/merge.py` (shared by both callers)

`run_auto_merge` (bot runs) and `merge-pr` (tool) share the same checks but write different
things and run them in a different order. Extracted helpers return a verdict; **each caller maps
it** and writes its own log lines:

| Helper | Returns | Used by |
|---|---|---|
| `check_ci_on_sha(project_dir, branch, sha)` | `"green" \| "failed" \| "soft"` | both |
| `pr_head_sha(project_dir, branch)` (rename of `_pr_head_sha`) | head SHA of the single open PR, or `None` | both |
| `run_alert_gate(project_dir, pr_number, sha)` | `AlertGateResult(verdict, detail, feedback)` | both |
| `squash_merge(project_dir, pr, sha)` | library `MergeResult` | both |

- `AlertGateResult.verdict`: `clear` / `alerts` / `check_failed` / `rate_limited`. The gate logs
  the rate-limit stop line itself; a raised rate limit or 401/403 still propagates.
  `feedback` is the `get_pr_feedback` result the gate read (used by `merge-pr` for the second
  review-state read).
- `_check_alert_gate` stays, as a thin mapper from `AlertGateResult` to its old
  `MergeOutcome | None` return. `run_auto_merge` keeps calling `_check_alert_gate` by name.
- `run_auto_merge`'s behaviour, labels and log text are unchanged; the existing
  `tests/workflow_steps/test_merge*.py` stay unchanged and green.
- All helpers call collaborators through `merge.py`'s module names (`PullRequestManager`,
  `CIResultsManager`, `_poll_for_ci_completion`, `time.sleep`), so existing patches keep working.
- `PRFeedback` gets re-exported from the `mcp_workspace_github.py` shim.

### 2. New CLI module `cli/commands/merge_pr.py` (orchestration only)

- `_find_pr` — `list_remote_branches` + regex `(^|/)<N>[-_]` → `find_pull_request_by_head` per
  branch; only PRs with a head SHA count.
- `_review_token(feedback)` — one function used for both review reads (early, and from the alert
  gate's feedback just before merging).
- `_decide(project_dir, issue_number) -> str` — runs the checks in the issue's order and returns
  the stdout line.
- `execute_merge_pr(args) -> int` — prints the line; maps it to 0 / 1.
- **Exit 2 has one path:** every exit-2 condition raises (rate limit in a feedback section, 429
  from the merge call, failed branch listing, library 401/403, `ValueError` for bad
  `--project-dir` / no token) and the top-level `except` returns 2.

Check order (from the issue): PR → draft → review state → CI wait → alert gate → mergeable state →
review state again → head re-check → squash-merge.

Refusal tokens: `no-pr`, `several-prs`, `draft`, `threads`, `changes-requested`,
`review-read-failed`, `ci-failed`, `ci-not-green`, `alerts`, `alerts-unavailable`, `dirty`,
`behind`, `not-mergeable:<state>`, `head-moved`, `merge-refused:<status>`.

### 3. CLI wiring

Mirrors the other `gh-tool` subcommands: parser in `cli/gh_parsers.py` (epilog = token contract),
catalog entries in `cli/command_catalog.py`, lazy import in `cli/main.py::_handle_gh_tool_command`.
Layering `cli` → `workflow_steps` / `workflow_utils` is already allowed (`.importlinter`,
`tach.toml`).

### 4. `/epic_run` skill and docs

The skill runs `merge-pr` (granted only through its `allowed-tools`, deliberately **not** in
`.claude/settings.local.json`, which the bots' sessions load) and finds the PR via
`github_search` + `github_pr_view` instead of the linked branch. Docs describe `merge-pr` next to
auto-merge wherever `status-99`, manual merges or token permissions are described.

## Files

### Created
- `src/mcp_coder/cli/commands/merge_pr.py`
- `tests/workflow_steps/test_merge_helpers.py`
- `tests/cli/commands/test_gh_tool_merge_pr.py`

### Modified — code
- `src/mcp_coder/workflow_steps/merge.py`
- `src/mcp_coder/mcp_workspace_github.py`
- `src/mcp_coder/cli/gh_parsers.py`
- `src/mcp_coder/cli/command_catalog.py`
- `src/mcp_coder/cli/main.py`

### Modified — tests
- `tests/cli/commands/test_help.py`

### Modified — skill and docs
- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md` (only the `done … merged` row, see step 3)
- `docs/cli-reference.md`
- `docs/architecture/architecture.md`
- `docs/repository-setup/claude-code.md`
- `docs/repository-setup/github.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`
- `docs/repository-setup/claude-permissions/design-concept.md`
- `docs/processes-prompts/claude_cheat_sheet.md`
- `docs/processes-prompts/development-process.md`
- `docs/processes-prompts/processes/08-pr-creation.md`
- `docs/processes-prompts/processes/10-pr-merge.md`
- `docs/processes-prompts/processes/71-pr-follow-up.md`
- `docs/getting-started/label-setup.md`
- `docs/configuration/config.md`

## Steps

1. `step_1.md` — neutral helpers in `merge.py` (+ `PRFeedback` shim export), `run_auto_merge` uses them.
2. `step_2.md` — `merge_pr.py` command, CLI wiring, `cli-reference.md`, help test.
3. `step_3.md` — `/epic_run` skill uses `merge-pr`.
4. `step_4.md` — docs.

## Checks after every step

```
mcp__mcp-tools-py__run_pylint_check
mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"])
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_format_code
```
Code steps also: `run_lint_imports_check`, `run_tach_check`, `check_file_size`.
