# Step 3 — Report "Multi-branch" for an ambiguous branch lookup

Implements item 4 / decision 5 of #1996.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Write the tests first, then the code. Keep the change minimal. This step is one commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`
- `tests/workflows/vscodeclaude/test_session_restart_prepare_branch.py`

## WHAT

`_prepare_restart_branch(folder_path, current_status, branch_cache, issue) -> BranchPrepResult`: the signature is unchanged.

## HOW

- Import `lookup_branch_status` instead of `lookup_branch` from `...workflow_utils.issue_helpers`.
- `lookup_branch` stays in `issue_helpers.py`, because the launch code still uses it.
- `lookup_branch_status` returns `BranchLookup(status, branch)`, or `None` on a lookup error, and re-raises a rate limit.
- Docstring Returns: the skip reasons stay "No branch" / "Dirty" / "Git error" / "Multi-branch". "Multi-branch" means an ambiguous lookup: several linked branches, several open PRs, or several branch names matching the issue number.

## ALGORITHM

```
lookup = lookup_branch_status(branch_cache, issue)
if lookup is None or lookup.branch is None:
    reason = "Multi-branch" if lookup is not None and lookup.status == "ambiguous" else "No branch"
    return BranchPrepResult(False, reason, None)
linked_branch = lookup.branch
... (dirty check, checkout, pull unchanged)
```

## DATA

`BranchPrepResult(False, "Multi-branch", None)` is new. Restart reports it as the skip reason `branch check: Multi-branch`.

## TESTS

Write or change first, in `test_session_restart_prepare_branch.py`:
- `test_multi_branch_returns_skip`: `BranchLookup("ambiguous")` → `BranchPrepResult(False, "Multi-branch", None)`; fix its docstring.
- Add or keep: `BranchLookup("not_found")` → `"No branch"`.
- `test_lookup_error_returns_no_branch` stays unchanged.
- A rate limit from `branch_cache.lookup` still propagates; keep or add that test.

Slow or integration tests that exercise this step: none.
