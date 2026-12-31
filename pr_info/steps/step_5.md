# Step 5: vscodeclaude intervention uses `find_issue`; hub docs

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement step 5 only, test
> first. Keep the change minimal and leave the project's checks passing.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/intervention.py` (`_launch_intervention`,
  `run_intervention`)
- `tests/workflows/vscodeclaude/test_intervention.py`
- `tests/cli/commands/coordinator/test_vscodeclaude_trust.py`
- `docs/hub/data-inventory/issue.md`, `docs/hub/mcp-workspace-improvements.md`

## WHAT

`_launch_intervention(...) -> int`: signature unchanged.

## HOW

Import `raise_if_rate_limited` from `...workflow_utils.rate_limit`. The outer handler in
`run_intervention` must re-raise an already converted `GitHubRateLimitError` (the one
`raise_if_rate_limited` raises) with a bare `raise`: `raise exc from exc` would point `__cause__`
at itself and drop the original GitHub exception from the chain.

## ALGORITHM

```
try: issue = issue_manager.find_issue(issue_number)
except Exception as exc:
    raise_if_rate_limited(exc)
    log ERROR "Could not read issue #%s from GitHub: %s"; return 1
if issue is None: log ERROR "Issue #%s not found"; return 1

# run_intervention
except Exception as exc:
    rate_limit = rate_limit_or_raise(exc)
    if rate_limit is exc: raise
    raise rate_limit from exc
```

## DATA

Return 1 for both, with different messages; `GitHubRateLimitError` raised for rate limits.

## Docs

Replace `get_issue` with `find_issue` in both files. In `issue.md`, drop the `:242` line number
that pointed at `get_issue`.

## TESTS

- Switch the `get_issue` mocks in both test files to `find_issue`.
- Missing issue: returns 1, "not found", no session launched.
- Read failure (502, connection error): returns 1, one ERROR record without `exc_info`, no
  "not found", no session launched.
- Rate limit from `find_issue`, called through `run_intervention`: raises `GitHubRateLimitError`
  whose `__cause__` is the original GitHub exception.
- Slow or integration tests: none.
