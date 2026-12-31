# Step 4: vscodeclaude status uses `find_issue`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement step 4 only, test
> first. Keep the change minimal and leave the project's checks passing.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/status.py` (`get_issue_current_status`)
- `tests/workflows/vscodeclaude/`: `test_status_display.py`, `test_status_unknown.py`,
  `test_cache_aware.py`

## WHAT

`get_issue_current_status(...) -> tuple[str | None, bool | None]`: signature unchanged.

## HOW

The existing `try` / `except` with `raise_if_rate_limited(e)` first stays; only the call inside
changes. Replace the `number == 0` branch and its comment.

## ALGORITHM

```
try: issue = issue_manager.find_issue(issue_number)
except Exception as e: raise_if_rate_limited(e); warn "Failed to get issue ..."; return None, None
if issue is None: warn "Issue #%d not found"; return None, None
return status, is_open
```

## DATA

`(None, None)` for both missing and failed, so an unknown issue never looks closed.

## TESTS

- Switch all three files to `find_issue`; "not found" cases return `None` instead of
  `create_empty_issue_data()`.
- `test_status_unknown.py`: missing and failed (502) log different warnings and are neither
  closed nor stale; a rate limit still raises `GitHubRateLimitError`.
- Slow or integration tests: none.
