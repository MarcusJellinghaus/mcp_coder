# Step 9 — Documentation

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md`. Docs only; no code changes. The
existing docs tests must still pass. Finish with one commit.

## Rule

The home of the explanation is `docs/processes-prompts/processes/11-automated-issue-analysis.md`. Every other file
gets a table row, a list entry or one clause with a link there. No file may exceed 750 lines:
`docs/repository-setup/github.md` is at 745, so its net growth must keep it at or below 750. Shorten existing
lines in the same file where needed.

## WHERE / WHAT

| File | Change |
|---|---|
| `processes/11-automated-issue-analysis.md` | New section "`/analyse_auto`": own statuses `11a` / `11ai` (status table rows), same accepted statuses and flag as `/analyse`; approves to `02` or parks at `01b` only when all conditions in `summary.md` hold, else `11q` with the reason in the summary comment; the bot never answers its own questions; the mode does not survive a round with questions (choose `/analyse` or `/analyse_auto` again); an issue parked at `01b` is not picked up again when the blocker closes; an issue with its own base branch is never approved automatically on Jenkins (the job checks out `main`); comments edited between two runs stay unseen; the small race (no atomic check-and-set on GitHub; `apply_final_label` clears status labels without rereading and retries after 30 s, so a status change in that window can be overwritten); `wait` / `blocked` added during the run don't change the target; quality gate: compare the bot's results with your own judgement on real issues first, as for `auto_review_plan` — advice only, since one flag covers both commands; results from `/analyse` count as evidence. Extend the diagram, the **Run again** line, the "Stuck at `status-11i`" item (`11ai`: `set-status status-11a:issue-analysis-auto-bot`) and the GitHub-commands line |
| `processes/01-issue-discussion.md` | GitHub command table: row `/analyse_auto` (counterpart `/issue_analyse_supervisor`) |
| `claude_cheat_sheet.md` | GitHub commands table: `/analyse_auto` row (counterpart `/issue_analyse_supervisor`) |
| `development-process.md` | Process table / lane: mention `/analyse_auto` next to `/analyse` |
| `processes/failure-handling.md` | The `11f` restart sentence: `/analyse` or `/analyse_auto` |
| `github_Issue_Workflow_Matrix.html` | Lane heading: started by `/analyse` or `/analyse_auto`; `11f*` "Manual / exit" lines name `/analyse_auto` too |
| `getting-started/label-setup.md` | The `11` labels table: rows for `11a` and `11ai`; the "Ignore labels" exception names all four statuses; generated file `analyse-command.yml` handles both commands |
| `repository-setup/jenkins.md` | Dispatch order: `status-11a` before `status-11` (last) |
| `repository-setup/github.md` | Timeout table: `status-11ai:issue-analysing-auto` 30 minutes; in-progress labels: `11ai`; the `/analyse` section: one clause for `/analyse_auto`; repositories with the Action must regenerate it (`define-labels --generate-github-actions`) and deploy the new labels |
| `repository-setup/README.md` | The optional `analyse-command.yml` row: handles `/analyse` and `/analyse_auto` |
| `cli-reference.md` | `analyse-issue`: the option `--auto-approve`, the accepted statuses include `11a` / `11ai`, the run sets `11ai` with the option; the dispatched workflows list `analyse-issue-auto`; the `define-labels` generated-files line |
| `configuration/config.md` | `issue_conversation` row: both commands and both pickup labels; the template paragraph: nine Windows workflow templates, list `analyse-issue-auto` |
| `configuration/setup.md` | The list of Linux templates that run setup: add `analyse-issue-auto` |
| `docs/hub/requirements.md` (R-20) | The blocker exemption covers `11`, `11i`, `11a`, `11ai` |
| `docs/hub/watch-contract.md` (WX-01) | Same clause as R-20 |
| `README.md` | "Work with it": `/analyse` or `/analyse_auto` in the existing clause |

## Checks

- `tests/docs/test_cli_reference.py` and `tests/docs/test_workflow_matrix.py` pass.
- No file exceeds 750 lines.
