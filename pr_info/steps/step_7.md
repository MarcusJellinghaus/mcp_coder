# Step 7 — Coordinator dispatch, flag gate and blocker exemption for `analyse-issue-auto`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`. Write or update the tests first, then
make them pass. Change nothing outside this step. Finish with one commit.

## WHERE

- `src/mcp_coder/config/workflow_mapping.py`
- `src/mcp_coder/workflows/coordinator/command_templates.py`
- `src/mcp_coder/workflow_utils/issue_helpers.py`
- `src/mcp_coder/workflows/coordinator/cycle.py` (`_drop_issue_conversation`)
- `src/mcp_coder/hub/core/cycles/launch_bot.py` (`_track_pickup`)
- Tests: `tests/config/test_workflow_mapping.py`, `tests/workflows/coordinator/test_command_templates.py`,
  `test_command_templates_setup.py`, `test_command_templates_windows_cmd.py`, `test_core_eligibility.py`,
  `test_cycle_issue_conversation.py`, `test_core_dispatch.py`, `tests/workflow_utils/test_issue_helpers.py`,
  `tests/hub/core/cycles/test_launch_bot_warning.py`

## WHAT

```python
# workflow_mapping.py
WORKFLOW_MAPPING["status-11a:issue-analysis-auto-bot"] = {
    "workflow": "analyse-issue-auto", "branch_strategy": "main",
    "next_label": "status-11ai:issue-analysing-auto"}

ISSUE_ANALYSIS_STEPS: tuple[str, ...] = ("analyse-issue", "analyse-issue-auto")
ISSUE_ANALYSIS_DISPATCH_LABELS: frozenset[str] = frozenset(DISPATCH_OF_STEP[s] for s in ISSUE_ANALYSIS_STEPS)
# add both to __all__; module docstring: list analyse-issue-auto

# command_templates.py
ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE = _linux_setup_template(
    "analyse-issue {issue_number} --auto-approve",
    "status-11f:issue-analysis-failed", "status-11ai:issue-analysing-auto",
    checkout="main", issue_flag=True)
ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS = _windows_template(
    "analyse-issue {issue_number} --auto-approve",
    "status-11f:issue-analysis-failed", "status-11ai:issue-analysing-auto", issue_flag=True)
WORKFLOW_TEMPLATES["analyse-issue-auto"] = (ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE, ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS)
PRIORITY_ORDER: insert "status-11a:issue-analysis-auto-bot" directly before "status-11:issue-analysis-bot"

# issue_helpers.py
_BLOCKER_EXEMPT = frozenset(
    label for step in ISSUE_ANALYSIS_STEPS for label in (DISPATCH_OF_STEP[step], BUSY_OF_STEP[step]))
```

`cycle._drop_issue_conversation`:

- Hold issues that carry any label in `ISSUE_ANALYSIS_DISPATCH_LABELS`.
- The warning names the labels the held issues are at, as `" / ".join(sorted(...))`; the rest of the message
  stays as it is.

`launch_bot._track_pickup`: replace `analyse_label in issue["labels"]` with
`any(label in ISSUE_ANALYSIS_DISPATCH_LABELS for label in issue["labels"])`.

Update the docstrings that say "the analyse-issue label" to "an analyse-issue label (`status-11` / `status-11a`)".
Update the `{issue_number}` docstring line in `command_templates.py`.

## Tests first

- `test_workflow_mapping.py`: the new entry; `DISPATCH_OF_STEP` / `BUSY_OF_STEP` / `STEP_OF_LABEL` for
  `analyse-issue-auto`; `ISSUE_ANALYSIS_DISPATCH_LABELS` equals the two pickup labels.
- Template tests: add the auto templates to every named list that has the analyse-issue ones (Linux setup list,
  Windows cmd list, the `--issue` watchdog list, `WORKFLOW_TEMPLATES` lookups). Assert that `--auto-approve` is in
  the command line and that the watchdog uses `--from-status status-11ai:issue-analysing-auto`.
- `test_core_eligibility.py`: positions — `status-11a` → 7, `status-11` → 8; `status-11` stays last;
  `status-11a` comes directly before it.
- `test_cycle_issue_conversation.py`: flag off drops `status-11a` issues too, and the warning names
  `status-11a:issue-analysis-auto-bot`.
- `test_issue_helpers.py`: extend the exempt-status parametrize with `status-11a` and `status-11ai`.
- `test_launch_bot_warning.py`: a flag-off repo with a `status-11a` issue gives no pickup time.
- `test_core_dispatch.py`: `TestDispatchWorkflowSilentFallthroughGuard::test_each_workflow_dispatches_its_verb`
  assumes the CLI command equals the workflow name. Let it take the expected command per workflow (default: the
  workflow name; `analyse-issue-auto` → `analyse-issue 777 --auto-approve`) and assert that in `COMMAND`. Keep the
  `LABEL` assert, so the build label still ends with `- analyse-issue-auto`.

## DATA

Two new public constants in `workflow_mapping`; one new workflow name, `analyse-issue-auto`.
