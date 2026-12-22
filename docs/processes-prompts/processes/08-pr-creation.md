# PR Creation

The `create-pr` workflow generates a PR summary, cleans up `pr_info/`, pushes the branch and opens the pull request.

## Labels

| Label | Category |
|---|---|
| `status-08:ready-pr` | bot_pickup |
| `status-09:pr-creating` | bot_busy |
| `status-10:pr-created` | human_action |

`status-08:ready-pr` → `status-09:pr-creating` → `status-10:pr-created` (or `status-71` / `status-81`, or `status-74` / `status-99` / `status-99f` with `auto_merge`, see below)

## Actor

Tier: automated. The coordinator dispatches `create-pr` on Jenkins (`WORKFLOW_MAPPING`).

**Output:** Pull request on GitHub with a generated summary.

**Process:**

- Rebases onto the base branch if the branch is behind (a failed rebase is logged, not fatal)
- Generates PR summary using LLM from the compact branch diff: moved-but-unchanged blocks keep a short preview and collapse to a marker line; the diff excludes `pr_info/`. If the compact diff fails, the plain branch diff is used.
- Deletes the `pr_info/` folder
- Commits cleanup changes
- Pushes branch to remote
- Creates pull request on GitHub with generated summary
- Post-creation checks: polls `mergeable_state`; on `dirty`, rebases and pushes once, then polls again
- Waits for the CI run of the pushed HEAD — no fixing
- If the rebase pushed new commits, refreshes the PR title/body from the same compact diff (best-effort, never changes the label); `fix-ci` does the same after pushing fixes
- Sets the final label from the outcome (table below)
- Uses prompts 🔗 [PR Summary Generation](../../../src/mcp_coder/prompts/prompts.md#pr-summary-generation) and 🔗 [PR Description Refresh](../../../src/mcp_coder/prompts/prompts.md#pr-description-refresh)

| Outcome | Final label |
|---|---|
| CI green, CI timeout, no CI, `unknown` mergeability, API error | `status-10:pr-created` |
| Still `dirty` after the rebase (CI wait skipped) | `status-71:merge-conflict` (Jenkins runs `fix-conflict`) |
| CI failed | `status-81:failing-ci` (Jenkins runs `fix-ci`) |
| Crash after the PR exists | `status-10:pr-created` (crash comment posted) |
| [`auto_merge`](../../configuration/config.md#auto-merge) on, CI green on HEAD, merged | `status-99:merged` |
| `auto_merge` on, open code-scanning alert | `status-10:pr-created` (coordinator escalates to `status-91`) |
| `auto_merge` on, unresolved review thread or standing changes-requested review (any author) | `status-10:pr-created`, no comment (PR-health moves trusted feedback to `status-91`) |
| `auto_merge` on, review state could not be read | `status-10:pr-created` (comment posted) |
| `auto_merge` on, merge refused or errored, or alert check failed | `status-99f:merge-failed` (comment posted) |
| `auto_merge` on, rebase conflict at merge time | `status-74:pr-merge-conflict` |

Without `auto_merge`, `/epic_run` can merge the `status-10` PR through [`gh-tool merge-pr`](../../cli-reference.md#gh-tool-merge-pr).

`74` and `99f` exit 1, and so does an unreadable review state although its label is `status-10`; the other outcomes exit 0. A still-`dirty` PR also exits 1 when no label is written (`--no-update-issue-labels` or no linked issue), because nothing hands it to `fix-conflict`.

**Resume.** If the branch already has an open PR, `create-pr` skips straight to the post-creation checks — after cleanup/commit/push if `pr_info/` is still on the branch. Recovering from `09f` with `set-status status-08:ready-pr` is therefore safe even when Jenkins killed the job after the PR was opened. `status-09:pr-creating` goes stale after 30 min, to cover the CI wait.

## Slash commands

None for the bot. The failure labels auto-launch [`/check_branch_status`](../../../.claude/skills/check_branch_status/SKILL.md).

## Failure exits

Recovery for all: fix the cause, then `mcp-coder gh-tool set-status status-08:ready-pr`.

| Label | Cause | Recovery |
|---|---|---|
| `status-09f:pr-creating-failed` | Any other error or crash | `mcp-coder gh-tool set-status status-08:ready-pr` |
| `status-09f-timeout:pr-creating-llm-timeout` | LLM timeout during summary generation | `mcp-coder gh-tool set-status status-08:ready-pr` |
| `status-09f-mcp:pr-creating-mcp-unavailable` | MCP server(s) failed to connect | `mcp-coder gh-tool set-status status-08:ready-pr` |
