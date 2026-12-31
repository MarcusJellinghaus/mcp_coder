# Step 2: `gh-tool checkout-issue-branch` uses `find_issue`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2 only, test
> first. Keep the change minimal and leave the project's checks passing.

## WHERE

- `src/mcp_coder/cli/commands/gh_tool.py` (`execute_checkout_issue_branch`)
- `tests/cli/commands/test_gh_tool_checkout.py`

## WHAT

`execute_checkout_issue_branch(args: argparse.Namespace) -> int`: signature unchanged.

## HOW

Do **not** add a `try`. The function's existing `except ValueError` and `except Exception`
handlers already log one ERROR line and return 2, which is what a read failure needs. The exit
codes in the docstring and help text already match.

## ALGORITHM

```
issue_data = IssueManager(project_dir).find_issue(issue_number)
if issue_data is None:
    log "Could not find issue #%s"; return 1
```

## DATA

Exit code: 1 = issue not found, 2 = read failed.

## TESTS

- Switch the fixture and all `get_issue` mocks to `find_issue`, including the patch of
  `mcp_coder.mcp_workspace_github.IssueManager.get_issue`.
- Missing issue (`None`): exit 1, "Could not find issue".
- Read failure, parametrized over a 502 `GithubException`, `requests.exceptions.ConnectionError`,
  `RuntimeError` and `ValueError`: exit 2, one ERROR record containing the error text and no
  `exc_info`, no "Could not find issue", no branch created.
- Slow or integration tests: none.
