# Summary — #1935 `/analyse_auto`: approve automatically when no questions remain

Epic: #1912. Builds on #1934 (`/analyse`, coordinator pickup, `issue_conversation` flag) and #1933 (the `analyse-issue` workflow).

## Goal

`/analyse_auto` runs the same analysis as `/analyse`. When the run ends with no open questions and every
approval condition holds, the bot moves the issue to `status-02:awaiting-planning`, or parks it at
`status-01b:analysed-awaiting-blocker` when it has an open native blocker. Otherwise the issue ends at
`status-11q:issue-your-turn` and the summary comment says why it was not approved.

## Architectural / design changes

1. **Second workflow lane with its own labels.** Two new labels:
   - `status-11a:issue-analysis-auto-bot` (`bot_pickup`, flow 22)
   - `status-11ai:issue-analysing-auto` (`bot_busy`, flow 24, stale timeout 30 min)

   A new `WORKFLOW_MAPPING` entry maps them to the workflow name `analyse-issue-auto`. Because each workflow keeps
   one pickup and one busy label, `STEP_OF_LABEL` / `DISPATCH_OF_STEP` / `BUSY_OF_STEP`, the hub's mismatch and
   stuck checks, `watch` and the timeline need no change. Both modes share `11q` and the `11f` family.
2. **One workflow, two definitions.** `ANALYSE_ISSUE_AUTO = dataclasses.replace(ANALYSE_ISSUE, busy_label_id=...)`.
   The busy label is no longer hard-wired: `claim_issue` receives it, and `still_busy`, `write_body` and `finish`
   read `run.definition.busy_label_id`. The CLI option `analyse-issue --auto-approve` selects the definition; the
   coordinator template for `analyse-issue-auto` passes it.
3. **One pure decision function** (`workflows/analyse_issue/approval.py`): `decide_approval(facts, to_id, blocked_id)`
   takes a frozen `ApprovalFacts` and returns an `ApprovalDecision` (final label ID or None, approved flag, fixed
   reason text). One unit test per condition. A thin I/O step `check_approval(...)` gathers the facts.
4. **No extra issue read.** `write_body` already reads the issue back to verify the write; it now returns that
   issue together with the outcome. Title, labels, state, author and `blocked_by_open` come from it. The only new
   reads are a second comment read, and `list_dependencies` for the summary when the issue is parked.
5. **No new final-label mechanism.** The status check ("open, and the run's busy label is the only status label")
   uses the post-write read. The final label is set with the existing `apply_final_label`. `finish(run, label_id)`
   gains the target parameter, and the remaining race (including the 30 s retry) is documented, as the issue
   allows.
6. **Shared label set for the flag gate and the blocker exemption.** `config/workflow_mapping.py` gets
   `ISSUE_ANALYSIS_STEPS` and `ISSUE_ANALYSIS_DISPATCH_LABELS`. `_BLOCKER_EXEMPT` (`issue_helpers`),
   `_drop_issue_conversation` (coordinator) and `LaunchBotCycle._track_pickup` (hub) derive from them.
7. **Command → label table, defined once.** `definition.COMMAND_TARGET_LABEL_IDS = {"/analyse": QUEUED, "/analyse_auto": QUEUED_AUTO}`.
   It feeds the generated `analyse-command.yml` (an exact key lookup in the script) and `GITHUB_COMMANDS` in
   `comments.py`, so neither command is ever passed to the LLM as an answer.
8. **Summary comment** gets one optional line (`RunSummary.approval_line`, default None): approved and the new
   status, plus open blockers if parked; or not approved and the reason. The line is built only from fixed text,
   label names and issue numbers.

## Approval conditions (auto mode only, after a successful write)

Status changed after the write (closed, other status, or a second status label) → summary without the approval
line, no label. Otherwise `11q` with the first failing reason, else `02` / `01b`:

1. the review verdict was `dismiss` (`AnalysisResult.dismissed`)
2. `## Open questions` is exactly `None.` (`open_questions_none`)
3. the second comment read gives the same `new_answers` (ID and text); a failed read → `11q`
4. the title is unchanged since the start
5. no Epic label (ignoring case, `get_epic_label_names`)
6. `blocked_by_open` known: None → `11q`; >0 → `01b`; 0 → `02`
7. the author is trusted (`is_trusted_author`)
8. the checkout didn't change and could be checked; the issue sets no other base branch

Unchanged outcomes from the merged workflow: an untrusted body, a failed write or a differing read-back → `11f`;
issue closed or moved before the write → nothing; body changed → rerun notice and `11q`.

## Files

### Created
- `src/mcp_coder/workflows/analyse_issue/approval.py`
- `tests/workflows/analyse_issue/test_approval.py`
- `tests/workflows/analyse_issue/test_approval_check.py`
- `tests/cli/commands/test_define_labels_analyse_auto.py`

### Modified — source
- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/config/workflow_mapping.py`
- `src/mcp_coder/workflows/analyse_issue/definition.py`
- `src/mcp_coder/workflows/analyse_issue/steps.py`
- `src/mcp_coder/workflows/analyse_issue/finish.py`
- `src/mcp_coder/workflows/analyse_issue/comments.py`
- `src/mcp_coder/workflows/analyse_issue/body.py`
- `src/mcp_coder/workflows/analyse_issue/llm.py`
- `src/mcp_coder/workflows/analyse_issue/core.py`
- `src/mcp_coder/cli/commands/analyse_issue.py`
- `src/mcp_coder/cli/commands/define_labels_actions.py`
- `src/mcp_coder/cli/commands/define_labels.py` (help text)
- `src/mcp_coder/workflows/coordinator/command_templates.py`
- `src/mcp_coder/workflows/coordinator/cycle.py`
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/workflow_utils/issue_helpers.py`

### Modified — tests
- `tests/cli/commands/test_define_labels.py`
- `tests/cli/commands/test_define_labels_actions.py`
- `tests/cli/commands/test_analyse_issue.py`
- `tests/config/test_label_config_bundled.py`
- `tests/config/test_workflow_mapping.py`
- `tests/workflows/analyse_issue/test_definition.py`, `test_steps.py` (call signature only), `test_finish.py`, `test_comments.py`, `test_body.py`, `test_llm.py`, `test_core.py`
- `tests/workflows/coordinator/test_core_eligibility.py`, `test_cycle_issue_conversation.py`, `test_command_templates.py`, `test_command_templates_setup.py`, `test_command_templates_windows_cmd.py`
- `tests/workflow_utils/test_issue_helpers.py`
- `tests/hub/core/cycles/test_launch_bot_warning.py`

### Modified — docs
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`
- `docs/processes-prompts/processes/11-automated-issue-analysis.md` (home of the auto-mode explanation)
- `docs/processes-prompts/processes/01-issue-discussion.md`
- `docs/processes-prompts/claude_cheat_sheet.md`
- `docs/processes-prompts/development-process.md`
- `docs/processes-prompts/processes/failure-handling.md`
- `docs/getting-started/label-setup.md`
- `docs/repository-setup/jenkins.md`, `github.md`, `README.md`
- `docs/cli-reference.md`
- `docs/configuration/config.md`, `setup.md`
- `docs/hub/requirements.md` (R-20), `docs/hub/watch-contract.md` (WX-01)
- `README.md`

## Constraints

- File-size gate of 750 lines (Markdown included): `docs/repository-setup/github.md` is at 745, so shorten
  existing text there. Put new tests for `test_steps.py` (747) and `test_define_labels_actions.py` (698) in new files.
- The exact match in the Action script must stay, so `/analyse_auto` never also triggers `/analyse`.
- Prompts don't mention the mode; `prompts.md` is not changed.
