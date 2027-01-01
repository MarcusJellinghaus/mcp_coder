# Step 4: drop `dispatch_workflow`'s unused `workflow_name`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement step 4
> only, tests first. Run the project's checks until they pass.

## WHERE

- `src/mcp_coder/workflows/coordinator/core.py`, `cycle.py`
- `vulture_whitelist.py`

## WHAT

```python
def dispatch_workflow(
    issue, repo_config, repo_name, jenkins_client, issue_manager,
    branch_manager, log_level,
) -> DispatchResult:
```

## HOW

- Keep the type annotations; `cycle._dispatch_one` drops the argument.
- Remove the `_.workflow_name` entry and its comment from `vulture_whitelist.py`.
- Docstring: a missing linked branch returns `NOT_STARTED`; `ValueError` means
  the issue has no workflow label.
- The "Step 3" comment in `dispatch_workflow` no longer mentions a build command.

## ALGORITHM

Unchanged.

## DATA

Unchanged.

## TESTS

- `tests/workflows/coordinator/test_core_dispatch.py`,
  `tests/cli/commands/coordinator/test_commands_output_lines.py`: drop the argument.
- `test_commands_pr_health.py`: replace the `kwargs["workflow_name"] == "create-pr"`
  assert with one that `status-08:ready-pr` is in `kwargs["issue"]["labels"]`.
- Slow / integration: none.
