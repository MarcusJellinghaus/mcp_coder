# Step 1: `gh-tool set-status` uses `find_issue`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only, test
> first. Keep the change minimal and leave the project's checks passing.

## WHERE

- `src/mcp_coder/cli/commands/set_status.py`
- `tests/cli/commands/test_set_status_execute.py`, `tests/cli/commands/test_set_status_from_status.py`

## WHAT

`_update_issue_labels(...) -> tuple[bool, str | None, bool]`: signature unchanged.

## HOW

The `try` goes inside `_update_issue_labels`, around the read only. The outer handler in
`execute_set_status` logs a traceback, so a read failure must not reach it. No new imports.
Rate limits are not re-raised here.

## ALGORITHM

```
try: issue_data = manager.find_issue(issue_number)
except Exception as e:  -> (False, f"Failed to read issue #{n} from GitHub: {e}", False)
if issue_data is None:  -> (False, f"Issue #{n} not found.", False)
continue as before (from_status guard, set_labels, number == 0 check)
```

## DATA

The existing `(success, error_message, skipped)` tuple; the caller logs the message and returns 1.

## TESTS

- Switch both files from `get_issue` to `find_issue`.
- Missing issue (`find_issue` returns `None`): exit 1, "not found", `set_labels` not called.
  This replaces the `create_empty_issue_data()` case.
- Read failure, parametrized over a 502 `GithubException`, `requests.exceptions.ConnectionError`,
  `RuntimeError` and a rate-limit `GithubException`: exit 1, exactly one ERROR record with no
  `exc_info`, no "not found" text, `set_labels` not called.
- Slow or integration tests: none.
