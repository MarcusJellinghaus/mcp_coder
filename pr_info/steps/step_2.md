# Step 2 — `lookup_branch_status()` in `issue_helpers.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **step 2** exactly as described in
> `pr_info/steps/step_2.md`. Write the tests first, then the code. `lookup_branch` must keep
> its behaviour and signature; its vscodeclaude callers must not change. Run all checks listed
> in the summary, then make one commit.

## Precondition

`lookup_branch` in `src/mcp_coder/workflow_utils/issue_helpers.py` still catches
`(BranchLookupError, ValueError, GithubException)` and returns `cache.lookup(issue).branch`.
If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/workflow_utils/issue_helpers.py`
- `tests/workflow_utils/test_issue_helpers.py`

## WHAT

```python
def lookup_branch_status(
    cache: BranchLookupCache, issue: IssueData, *, log_level: int = logging.WARNING
) -> BranchLookup | None:
    """Return the issue's branch lookup, or None on a lookup error (logged at ``log_level``).

    Raises:
        GitHubRateLimitError: On a rate limit (propagates).
    """  # noqa: DOC502  # raised by cache.lookup, not caught here

def lookup_branch(cache: BranchLookupCache, issue: IssueData) -> str | None:  # unchanged signature
```

## HOW

- Import `BranchLookup` from `mcp_coder.mcp_workspace_github` (already exported there).
- Add `"lookup_branch_status"` to `__all__`; mention it in the module docstring topic list if
  needed (no other wording changes).

## ALGORITHM

```
lookup_branch_status:
    try: return cache.lookup(issue)
    except (BranchLookupError, ValueError, GithubException) as exc:
        logger.log(log_level, "Branch lookup failed for issue #%d: %s", issue["number"], exc); return None
lookup_branch:
    result = lookup_branch_status(cache, issue, log_level=logging.WARNING)
    return None if result is None else result.branch
```

`BranchLookup.branch` is set only when `status == "found"`, so `lookup_branch` keeps returning
`None` for `not_found` / `ambiguous`.

## DATA

- `lookup_branch_status` → `BranchLookup(status, branch)` or `None` (lookup error).
- Same except tuple as today; any other exception propagates (no behaviour change).

## Tests (write first) — new `TestLookupBranchStatus` in `test_issue_helpers.py`

- `found` / `not_found` / `ambiguous` results are returned unchanged (parametrised).
- `BranchLookupError`, `ValueError`, `GithubException` → `None` plus one record containing `#12`
  at WARNING by default.
- `log_level=logging.DEBUG` → the record is logged at DEBUG (no WARNING record).
- `GitHubRateLimitError` propagates.
- Another exception (e.g. `ConnectionError`) propagates.

The existing `TestLookupBranch` cases stay unchanged and must still pass.
