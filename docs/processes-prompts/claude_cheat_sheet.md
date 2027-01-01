# Claude Code Cheat Sheet

Quick reference for mcp-coder slash commands and development workflow.

For a complete overview of the process, see [development-process.md](development-process.md).

---

## Overview

| Command | Description |
|---------|-------------|
| **Issue discussion** | |
| `/issue_analyse` | Analyze and discuss a GitHub issue |
| `/issue_analyse_supervisor` | Analyse an issue autonomously; approves it when no questions remain (→ 02, or → 01b with an open native blocker) |
| `/issue_requirements` | Refocus on open requirements questions after `/issue_analyse` |
| `/issue_create` | Create a new GitHub issue from discussion |
| `/issue_update` | Update issue description with discussed details |
| `/issue_approve` | Approve issue to start planning (parks at 01b while natively blocked) |
| **Plan review** | |
| `/plan_review` | Review the implementation plan |
| `/plan_review_supervisor` | Review the plan autonomously; ends at ready for approval |
| `/plan_update` | Update plan files with discussed changes |
| `/plan_approve` | Approve plan to start implementation |
| **Code review / failure handling** | |
| `/implementation_review` | Review implemented code (human-supervised) |
| `/implementation_review_supervisor` | Review implemented code (autonomous agent-driven, uses knowledge base) |
| `/implementation_finalise` | Complete remaining tasks if `mcp-coder implement` failed to complete the plan |
| `/implementation_new_tasks` | Add new implementation steps |
| `/implementation_needs_rework` | Return to implementation for fixes |
| `/implementation_approve` | Approve code to create PR |
| **PR follow-up** | |
| `/pr_comment_triage` | Triage new PR comments, review threads and code-scanning alerts: fix, reply or decline, then resolve |
| `/rebase` | Rebase branch onto base branch |
| **General** | |
| `/discuss` | Step-by-step Q&A on open questions, on any topic |
| `/commit_push` | Format, commit, and push changes |
| `/check_branch_status [issue or PR] [--repo owner/repo]` | Check CI, rebase need, tasks and labels for the current branch, another issue's or pull request's branch, or a reference project's issue or pull request; recommends next steps |
| `/implement_direct <issue>` | Implement a small issue directly; sets `status-07:code-review` |
| `/jenkins_watch [issue] [repo] [--since <minutes\|HH:MM>]` | Follow an issue's (or all) Jenkins builds in the background, or find unresolved failures from a time window; each new build and status change reported in the chat; analyse when one fails, stalls, goes idle, or it's your turn / the issue is done. repo: section name or `owner/repo`; omitted → from the git remote |
| `/epic_run <epic> \| --issues <N,N,...>` | Work through an epic's sub-issues in work order (the sub-issue that unblocks most first), or a list of issues in list order, gated by native blockers: early analysis in [`[epic_run]`](../configuration/config.md#epic_run) `lanes` parallel analysis lanes, human steps, Jenkins watching, follow-up after each merge; merges through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr) when merging is on for the run ([`[epic_run]`](../configuration/config.md#epic_run) `merge`; default: asks at start); stops for reviews, merges, refused merges and failures |

All commands except `/issue_analyse`, `/plan_review`, `/plan_update`, `/implementation_review`, `/check_branch_status` and `/jenkins_watch` are user-only (`disable-model-invocation`), including every command that changes status, commits or edits issues: type them yourself.

### GitHub commands

Comments on the GitHub issue, not skills ([details](processes/01-issue-discussion.md#github-commands)):

| Command | Description |
|---------|-------------|
| `/approve` | Approve the issue (→ 02, or → 01b with an open native blocker); skill counterpart `/issue_approve` |
| `/analyse` | Let the bot analyse the issue (→ 11); only with `issue_conversation = true` for the repository; skill counterpart `/issue_analyse` |
| `/analyse_auto` | Like `/analyse` (→ 11a), but the bot approves the issue itself when no questions remain (→ 02 / 01b, else → 11q); skill counterpart `/issue_analyse_supervisor` |

---

## Happy Path

The [hub](../hub/README.md) opens the interactive sessions (**Launch interactive**), and its **Launch bot** can start the same bot steps as the coordinator. Both are toolbar switches, off by default.

1. **Issue discussion:** refine and approve the issue before planning.

   `/issue_analyse` → `/discuss` → `/issue_update` → `/issue_approve`

   New issue instead: `/issue_create` → `/discuss` → `/issue_update` → `/issue_approve`

   > 🤖 *bot: mcp-coder coordinator → `create-plan`*

2. **Plan review:** review and refine the implementation plan.

   `/plan_review` → `/discuss` → `/plan_update` → `/commit_push` → `/plan_approve`

   Not ready? Repeat the review, starting with a cleared context. Ready when a review brings no new insights, or you are comfortable with the approach.

   > 🤖 *bot: mcp-coder coordinator → `implement`*

3. **Code review:** review the code, then approve or request rework.

   - `/implementation_review`: human-supervised. Claude presents findings; you decide what to act on.
   - `/implementation_review_supervisor`: autonomous. Claude supervises the `code-engineer` agent (review and fixes) and `commit-pusher` (commits), and decides from the knowledge base; it escalates to you only when unsure or when a major refactoring is needed.

   Either one → `/discuss`, then:

   - Approve: `/commit_push` → `/implementation_approve`
   - Rework: `/implementation_new_tasks` → `/commit_push` → `/implementation_needs_rework`

   Smaller changes: ask the LLM to fix it directly, verify, then `/commit_push`.

   > 🤖 *bot: mcp-coder coordinator → `create-pr`*

4. **PR follow-up** (while the PR waits at status-10):

   - merge conflict → bot `fix-conflict`
   - failing CI → bot `fix-ci`
   - code-scanning alerts → `/pr_comment_triage`
   - review comments → `/pr_comment_triage`

   > 🤖 *bot: mcp-coder coordinator → `fix-conflict` / `fix-ci`*

5. **Review and merge:** in GitHub.

---

## Failure labels

A failure label means an automated step stopped and needs you.

1. Run `/check_branch_status` to see what happened. For `status-17f-tasks`, run `/implementation_finalise` instead.
2. Fix the cause and commit and push every fix, then restart the stage with the command shown under its heading: `mcp-coder gh-tool set-status <label>`.

Recovery details per label: [failure-handling.md](processes/failure-handling.md).

### Plan creation

Restart with `mcp-coder gh-tool set-status status-02:awaiting-planning`.

| Failure label | Reason |
|---------------|--------|
| `status-03f:planning-failed` | Any other error or crash |
| `status-03f-timeout:planning-llm-timeout` | LLM timeout |
| `status-03f-mcp:planning-mcp-unavailable` | MCP server(s) failed to connect |
| `status-03f-prereq:planning-prereq-failed` | Dirty working dir, issue not found, GitHub could not be read, base branch missing, branch creation failed, or `pr_info/` already exists or could not be created |

### Automated plan review

Restart with `mcp-coder gh-tool set-status status-14:plan-review-bot`.

| Failure label | Reason |
|---------------|--------|
| `status-14f:plan-review-failed` | Generic error or unparseable verdict |
| `status-14f-timeout:plan-review-llm-timeout` | LLM API timeout |
| `status-14f-mcp:plan-review-mcp-unavailable` | MCP server unavailable |

### Automated issue analysis

Restart with `/analyse` or `/analyse_auto` (comment) or `mcp-coder gh-tool set-status status-11:issue-analysis-bot --issue <N>` when `issue_conversation` is on; otherwise `mcp-coder analyse-issue <N>`.

| Failure label | Reason |
|---------------|--------|
| `status-11f:issue-analysis-failed` | Generic error, untrusted body, layout problem, no valid supervisor verdict or no LLM session to resume |
| `status-11f-timeout:issue-analysis-llm-timeout` | LLM API timeout |
| `status-11f-mcp:issue-analysis-mcp-unavailable` | MCP server unavailable |

### Implementation

Restart with `mcp-coder gh-tool set-status status-05:plan-ready`.

| Failure label | Reason |
|---------------|--------|
| `status-06f:implementing-failed` | General implementation failure |
| `status-06f-ci:ci-fix-needed` | CI exhausted fix attempts, or branch moved during the CI fix (see the comment's Category line; check the new commit on the branch, then set `status-05:plan-ready`) |
| `status-06f-timeout:llm-timeout` | LLM API timeout |
| `status-06f-prep:task-tracker-prep-failed` | Task tracker preparation failed |
| `status-06f-mcp:mcp-unavailable` | MCP server unavailable |
| `status-06f-nochange:no-changes-after-retries` | LLM produced no file changes after 3 retry attempts |
| `status-06f-blocked:implementation-blocked` | Agent could not verify the work and refused to claim it (`pr_info/.blocked.txt`) |

### Automated code review

Restart with `mcp-coder gh-tool set-status status-17:code-review-bot`.

| Failure label | Reason |
|---------------|--------|
| `status-17f:code-review-failed` | Generic error or unparseable verdict |
| `status-17f-ci:code-review-ci-fix-needed` | CI still red at the rounds cap, or branch moved during the CI fix (see the comment's Category line; check the new commit on the branch, then set `status-17:code-review-bot`) |
| `status-17f-timeout:code-review-llm-timeout` | LLM API timeout |
| `status-17f-mcp:code-review-mcp-unavailable` | MCP server unavailable |
| `status-17f-tasks:code-review-open-tasks` | `## Tasks` in `TASK_TRACKER.md` still has unchecked items; run `/implementation_finalise` first |
| `status-17f-ci-unknown:code-review-ci-unknown` | The final gate could not prove CI green (pending, not configured, unknown or unavailable) |

### PR creation

Restart with `mcp-coder gh-tool set-status status-08:ready-pr`.

| Failure label | Reason |
|---------------|--------|
| `status-09f:pr-creating-failed` | Any other error or crash |
| `status-09f-timeout:pr-creating-llm-timeout` | LLM timeout during summary generation |
| `status-09f-mcp:pr-creating-mcp-unavailable` | MCP server(s) failed to connect |

### PR follow-up

Once the conflict or CI problem is fixed by hand, hand the PR back with `mcp-coder gh-tool set-status status-10:pr-created`.

| Failure label | Reason |
|---------------|--------|
| `status-73:merge-conflict-failed` | `fix-conflict` crashed, or the Jenkins job died |
| `status-74:pr-merge-conflict` | LLM rebase failed, checks could not run or still fail, the PR is still conflicting, or no open or merged PR found (see the issue comment) |
| `status-83:ci-fix-failed` | `fix-ci` crashed, or the job died |
| `status-84:pr-ci-failed` | Fix attempts exhausted, LLM timeout, MCP unavailable, formatter-config error, or branch moved (see the comment's Category line; branch moved: check the new commit on the branch, then set `status-10:pr-created`) |
| `status-99f:merge-failed` | `auto_merge` could not merge: refused, error, failed rebase, or failed alert check (see the issue comment) |

`status-99:merged` means `auto_merge` squash-merged the PR, or `/epic_run` set it after [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr) merged it, or `fix-conflict` found the PR already merged — nothing to do.
