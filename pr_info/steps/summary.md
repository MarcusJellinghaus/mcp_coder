# Summary — #1934: `/analyse` GitHub command, coordinator pickup, per-repo flag, docs

Read first: issue #1934 and epic #1912 (flow, issue layout, security rules). #1933 (the
`analyse-issue` workflow) and #1936 (labels, hub display, matrix cards) are merged.

## Goal

A maintainer comments `/analyse` on an issue. A generated GitHub Action moves the issue to
`status-11:issue-analysis-bot`; the coordinator (CLI or hub) dispatches
`mcp-coder analyse-issue <N>` on the Jenkins executor. The feature is off by default and
switched on per repository with `issue_conversation = true` under `[coordinator.repos.<name>]`.
The docs separate "GitHub command" (a comment on an issue) from "slash command" (a skill).

## Architectural / design changes

| Area | Change | Why |
|---|---|---|
| Dispatch table | `WORKFLOW_MAPPING` gets `status-11:issue-analysis-bot` → workflow `analyse-issue`, branch strategy `main`, next label `status-11i:issue-analysing`. `WORKFLOW_TEMPLATES` gets a Linux and a Windows template (like create-plan: checks out `main`, passes `--issue` to the watchdog). `PRIORITY_ORDER`: last. | The derived lookups (`STEP_OF_LABEL`, `DISPATCH_OF_STEP`, `BUSY_OF_STEP`) then feed the hub, `watch` and the timeline without further code. |
| Repo flag | `issue_conversation: bool` in the config schema, in `load_repo_config` and in the hub's `RepoRef` (default `False`). Read only where the coordinator/hub or `define-labels` runs — never on the executor. | Anyone with triage rights can set `status-11` by hand, so the coordinator checks the flag too. |
| Coordinator gate | `_collect_work` drops `status-11` issues of a repo whose flag is off, once, after all sources of eligible issues, and logs one WARNING per repo with the recovery command. | One place covers cache, PR-health re-filter and direct fetch. |
| Hub | `LaunchBotCycle._track_pickup` leaves flag-off `status-11` issues out of the "waiting" warning (mapping `owner/repo` → section via `registry`). | They are skipped on purpose, not stuck. |
| Native blockers | `ignore_reasons` (shared helper) no longer reports an open native blocker for issues at `status-11` / `status-11i`. Ignore labels still count. Direct users of `has_open_blocker` are unchanged. | Blocked issues must be analysable; coordinator, hub, `watch` and `issue-stats` stay in agreement. |
| Workflow comments | `new_answers` drops comments that are exactly a GitHub command (`/analyse`, `/approve`). `rerun_comment` names both ways to run again. | The command is never an answer; the executor can't read the flag, so the text is fixed. |
| GitHub Action | New generator for `analyse-command.yml`. The YAML header (trigger, permissions, commenter gate, pre-filter) is shared with `/approve` through one helper; `approve-command.yml` stays byte-identical. `write_github_actions(..., issue_conversation=False)` writes the file only with the flag on; with the flag off and the file present it logs one neutral note. `define-labels` reads the flag via `get_repo_flag`. | The Action can't read `config.toml`; the generator decides. The file is not committed in this repo. |

The `analyse-issue` command itself needs no change for a coordinator run.

## Files

### Modified — source
- `src/mcp_coder/config/workflow_mapping.py` — mapping entry
- `src/mcp_coder/workflows/coordinator/command_templates.py` — two templates, table, priority
- `src/mcp_coder/workflows/coordinator/__init__.py` — exports
- `src/mcp_coder/utils/user_config_schema.py` — `issue_conversation` field
- `src/mcp_coder/utils/repo_config.py` — `load_repo_config` returns `issue_conversation`
- `src/mcp_coder/workflows/coordinator/cycle.py` — `_drop_issue_conversation`, call in `_collect_work`
- `src/mcp_coder/hub/core/repos.py` — `RepoRef.issue_conversation`
- `src/mcp_coder/hub/core/cycles/launch_bot.py` — `_track_pickup` filter
- `src/mcp_coder/workflow_utils/issue_helpers.py` — blocker exemption in `ignore_reasons`
- `src/mcp_coder/workflows/analyse_issue/comments.py` — `GITHUB_COMMANDS`, `new_answers`, `rerun_comment`
- `src/mcp_coder/workflows/analyse_issue/definition.py` — `COMMAND_SOURCE_LABEL_IDS`
- `src/mcp_coder/cli/commands/define_labels_actions.py` — shared header, `/analyse` generator, flag parameter, leftover note
- `src/mcp_coder/cli/commands/define_labels.py` — reads the flag, help text

### Modified — tests
- `tests/config/test_workflow_mapping.py`
- `tests/workflows/coordinator/test_command_templates.py`
- `tests/workflows/coordinator/test_command_templates_setup.py`
- `tests/workflows/coordinator/test_command_templates_windows_cmd.py`
- `tests/workflows/coordinator/test_core_eligibility.py`
- `tests/utils/test_user_config_schema.py`, `tests/utils/test_repo_config.py`
- `tests/cli/commands/coordinator/test_commands_dispatch_order.py`
- `tests/hub/core/test_repos.py`, `tests/hub/core/cycles/test_launch_bot_warning.py`
- `tests/workflow_utils/test_issue_helpers.py`
- `tests/workflows/analyse_issue/test_comments.py`, `tests/workflows/analyse_issue/test_definition.py`
- `tests/cli/commands/test_define_labels_actions.py`
- `tests/cli/commands/test_define_labels.py` (only a `get_repo_flag` patch on the `--all` test)

### Created — tests
- `tests/workflows/coordinator/test_cycle_issue_conversation.py`
- `tests/cli/commands/test_define_labels_flag.py`

### Modified — docs
- `docs/processes-prompts/processes/01-issue-discussion.md` (home of the explanation)
- `docs/processes-prompts/processes/11-automated-issue-analysis.md`
- `docs/processes-prompts/processes/failure-handling.md`
- `docs/processes-prompts/claude_cheat_sheet.md`
- `docs/processes-prompts/development-process.md`
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`
- `docs/hub/requirements.md`, `docs/hub/watch-contract.md`
- `README.md`
- `docs/getting-started/label-setup.md`
- `docs/repository-setup/github.md`, `docs/repository-setup/README.md`, `docs/repository-setup/jenkins.md`
- `docs/configuration/config.md`, `docs/configuration/setup.md`
- `docs/cli-reference.md`

No new source modules. `.github/workflows/analyse-command.yml` is **not** created or committed.

## Steps

1. Coordinator dispatch of `status-11` (mapping, templates, priority)
2. Repo flag `issue_conversation` and the coordinator gate
3. Hub: flag on `RepoRef`, pickup warning leaves flag-off issues out
4. Native-blocker exemption for `status-11` / `status-11i` in `ignore_reasons`
5. Workflow comments: GitHub commands are not answers; rerun text
6. `/analyse` GitHub Action generator and `define-labels` flag
7. Docs — processes, cheat sheet, matrix, hub, README
8. Docs — setup, configuration and reference pages

## Constraints to keep in mind (all steps)

- File-size gate 750 lines, Markdown included: `docs/repository-setup/github.md` (739),
  `docs/cli-reference.md` (729), `tests/cli/commands/test_define_labels.py` (710). Add only a few
  lines there; link to the process page or shorten existing text. Don't add tests to
  `test_define_labels.py`.
- Don't print the new Action in full in any doc, and don't add `analyse-command.yml` to
  `_WORKFLOW_NAMES` in `test_define_labels_actions.py`.
- Code comments and docstrings say what the code does and why, not which issue changed it.
