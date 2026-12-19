# Step 1 — Coordinator dispatch of `status-11`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the tests first, then the code. Run the project's checks for the changed modules. One commit.

## Goal

The coordinator dispatches `mcp-coder analyse-issue <N>` for an issue at
`status-11:issue-analysis-bot` and moves it to `status-11i:issue-analysing`. No flag gate yet
(step 2).

## WHERE

- `src/mcp_coder/config/workflow_mapping.py`
- `src/mcp_coder/workflows/coordinator/command_templates.py`
- `src/mcp_coder/workflows/coordinator/__init__.py`
- Tests: `tests/config/test_workflow_mapping.py`,
  `tests/workflows/coordinator/test_command_templates.py`,
  `tests/workflows/coordinator/test_command_templates_setup.py`,
  `tests/workflows/coordinator/test_command_templates_windows_cmd.py`,
  `tests/workflows/coordinator/test_core_eligibility.py`

## WHAT

```python
# workflow_mapping.py — new WORKFLOW_MAPPING entry
"status-11:issue-analysis-bot": {
    "workflow": "analyse-issue",
    "branch_strategy": "main",
    "next_label": "status-11i:issue-analysing",
},

# command_templates.py
ANALYSE_ISSUE_COMMAND_TEMPLATE: str = _linux_setup_template(
    "analyse-issue {issue_number}",
    "status-11f:issue-analysis-failed",
    "status-11i:issue-analysing",
    checkout="main",
    issue_flag=True,
)
ANALYSE_ISSUE_COMMAND_WINDOWS: str = _windows_template(
    "analyse-issue {issue_number}",
    "status-11f:issue-analysis-failed",
    "status-11i:issue-analysing",
    issue_flag=True,
)
WORKFLOW_TEMPLATES["analyse-issue"] = (ANALYSE_ISSUE_COMMAND_TEMPLATE, ANALYSE_ISSUE_COMMAND_WINDOWS)
PRIORITY_ORDER: append "status-11:issue-analysis-bot"  # analyse-issue, after status-02
```

Write the table entry and the priority entry inline in the existing literals (not as
assignments after them). Export both template constants from `coordinator/__init__.py`
(import list and `__all__`).

## HOW

- Pure data; `dispatch_workflow` and `_run_cycle` pick the entry up through `WORKFLOW_MAPPING` /
  `WORKFLOW_TEMPLATES`. Branch strategy `main` means no branch lookup, like create-plan.
- The `analyse-issue` command already accepts `11` and `11i`; setting `11i` twice is harmless.
- Update the module docstring of `workflow_mapping.py` if it lists the workflows.

## Tests (write first)

- `test_workflow_mapping.py`: the new entry; `DISPATCH_OF_STEP["analyse-issue"]` and
  `BUSY_OF_STEP["analyse-issue"]` give the two labels.
- `test_command_templates.py`: add the two new constants to every hard-coded template list and
  case table (RC capture, echo RC, watchdog line with
  `set-status status-11f:issue-analysis-failed --from-status status-11i:issue-analysing`,
  exit with RC, project dir in watchdog, placeholder resolution with `issue_number`), to the
  "`--issue {issue_number}`" test next to create-plan, and a `WORKFLOW_TEMPLATES["analyse-issue"]`
  pair assertion. No test fails if a list is forgotten — go through every list in the file.
- `test_command_templates_setup.py`: add an `analyse-issue` case to every named list
  (Linux: command `"analyse-issue {issue_number}"`, checkout `"main"`, watchdog with
  `issue=True`; the Windows list likewise).
- `test_command_templates_windows_cmd.py`: add
  `pytest.param(ANALYSE_ISSUE_COMMAND_WINDOWS, "analyse-issue 42", id="analyse-issue")` to `WORKFLOWS`.
- `test_core_eligibility.py`: `PRIORITY_ORDER[-1] == "status-11:issue-analysis-bot"` and it comes
  after `status-02:awaiting-planning`.
- `tests/workflows/coordinator/test_core_dispatch.py` is parametrised over `WORKFLOW_MAPPING` and
  covers the new verb without edits; confirm it passes.

The new step name also reaches hub and `watch` code through `STEP_OF_LABEL` / `DISPATCH_OF_STEP` /
`BUSY_OF_STEP`. If hub or `watch` tests pinned `status-11` as "no step", update those
expectations to `analyse-issue`.

## DATA

No new return types. `WORKFLOW_MAPPING` grows to 8 entries; `PRIORITY_ORDER` to 8.
