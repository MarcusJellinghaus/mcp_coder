# Step 7 — Docs: processes, cheat sheet, matrix, hub, README

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`) only.
Docs only; no code. Read each file before editing it. One commit.

## Goal

Users learn the `/analyse` GitHub command, the per-repo flag and the difference between a
GitHub command and a slash command. "Slash command" keeps meaning a skill — don't rename it.

## Shared facts (use the same wording everywhere)

- **Trigger:** comment `/analyse` on the issue (owner, member or collaborator; the whole comment,
  nothing else). Accepted from `status-01`, `01b`, `11q` and the `11f*` labels; sets
  `status-11:issue-analysis-bot`; the coordinator then runs `analyse-issue` on Jenkins. Any
  other status gets a short reply. `Epic` is refused; `blocked` / `wait` get the label and wait.
- **Switch:** `issue_conversation = true` in `[coordinator.repos.<name>]`, default off, read where
  the coordinator/hub and `define-labels` run (not on the executor). Link to
  [Configuration Guide](../../configuration/config.md) (adjust the relative path per file).
- **Restart path:** flag on → `/analyse` or `mcp-coder gh-tool set-status status-11:issue-analysis-bot`;
  flag off → `mcp-coder analyse-issue <N>` (nothing picks up `status-11` then).
- **Flag off, issue at `status-11`:** skipped and logged by the coordinator; move it back with
  `mcp-coder gh-tool set-status status-01:created`.
- **`11f` without a comment:** a refused start (missing repo section, `update_issue_labels` or
  `post_issue_comments` off, failed issue read) or a dead job — look in the Jenkins log.
- **Stuck at `11i`:** `/analyse` refuses it (a second run could start next to a live one); use
  `set-status status-11:issue-analysis-bot`.
- **Native blockers:** `status-11` / `11i` issues are analysed despite open blockers; approval
  afterwards still goes to `01b`. Ignore labels still skip.
- **Strangers' issues** stay ignored after `/analyse` until the token user or a login in
  `trusted_commenters` edits the body. Coordinator and executor can use different tokens: list
  the maintainer in `trusted_commenters` on both. Switching between a run by hand and a Jenkins
  run with another token makes the job read earlier comments again (harmless).
- **Checkout:** the job checks out `main`, also for an issue with another base branch.
- **Naming rule:** skill counterparts of GitHub commands start with `/issue_`; GitHub commands don't.

## WHERE / WHAT

| File | Change |
|---|---|
| `docs/processes-prompts/processes/01-issue-discussion.md` | **Home.** New section "GitHub commands" after "Slash commands": what it is, the table below, the naming rule, link to the process 11 page for `/analyse` |
| `docs/processes-prompts/processes/11-automated-issue-analysis.md` | Intro: drop "Until #1934 … runs by hand only"; trigger, flag and command. Diagram: add `/analyse` → `11` → coordinator → `11i`. Tier line: automated, started by `/analyse` (flag on) or by hand. "Answer … run the command again" → restart path. "Connection down" item → restart path. "Label is stuck" item: applies to runs by hand. Recovery column of the failure table → restart path. Replace the warning against `set-status status-11` with the flag-off rule. Add: `11f` without a comment, stuck at `11i`, native blockers, strangers/tokens, checkout `main`, one line on re-reading comments after a token switch. Add `/analyse` to a "GitHub commands" line next to the slash-command table |
| `docs/processes-prompts/processes/failure-handling.md` | Remove the "Exception until #1934" paragraph; if the `11f` retry needs a note, use the restart path |
| `docs/processes-prompts/claude_cheat_sheet.md` | Short "GitHub commands" table (`/approve`, `/analyse`) linking to the home; the restart line in "Automated issue analysis" |
| `docs/processes-prompts/development-process.md` | Dashed optional lane `01 -.->|"/analyse (issue_conversation)"| 11 …` in the mermaid diagram; a row in the process table (`status-11`, automated `analyse-issue`, link to the process 11 page) |
| `docs/processes-prompts/github_Issue_Workflow_Matrix.html` | Lane heading "(optional, run by hand)" → optional, switched on per repo via `issue_conversation`, started by `/analyse`; replace "automatic pickup comes with #1934" with the coordinator pickup; add the "Manual / exit" line to the `11f*` cards, as on the `14f*` cards (restart path) |
| `docs/hub/requirements.md` (R-20) | One clause: issues at `status-11` / `11i` are not held by open native blockers |
| `docs/hub/watch-contract.md` (WX-01) | The same clause |
| `README.md` | One clause in "Work with it" (comment `/analyse` to let the bot analyse an issue, when switched on) |

Comparison table for the home:

| | GitHub command | Slash command (skill) |
|---|---|---|
| Typed in | a comment on the GitHub issue | a Claude Code session |
| Run by | a GitHub Action that changes the status; the coordinator then starts the bot | Claude, in your session |
| Analyse, you decide | `/analyse` | `/issue_analyse` |
| Approve | `/approve` | `/issue_approve` |

## HOW

- `/approve` is missing from `01-issue-discussion.md` and the cheat sheet today; the new tables
  fix that.
- Don't print the generated Action in any doc.
- No file may pass 750 lines; check sizes after editing.
- Keep each change minimal; link instead of repeating.

## Checks

Search the docs for `#1934` afterwards: no "until #1934" / "comes with #1934" text may remain.
