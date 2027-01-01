# Step 5: Require the issue cache for the eligibility check

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`, then implement step 5.
> Write or adapt the tests first, then the source.

## TESTS (first)
- `test_issues_branch_check.py` (and any other caller found by `find_references`): pass a
  cache.
- Add: a configured repo missing from the cache yields no eligible issues and fetches
  nothing.
- Delete the tests of `get_eligible_vscodeclaude_issues` and
  `get_cached_eligible_vscodeclaude_issues`.

Slow / integration: none.

## WHERE / WHAT (`wf/issues.py`)
```python
def build_eligible_issues_with_branch_check(
    repo_names: list[str],
    cached_issues_by_repo: dict[str, dict[int, IssueData]],
) -> tuple[list[tuple[str, IssueData]], set[tuple[str, int]]]
```
- Delete `get_eligible_vscodeclaude_issues`, `get_cached_eligible_vscodeclaude_issues`,
  their exports in `wf/__init__.py`, and imports that become unused.

## ALGORITHM
```
issues = cached_issues_by_repo.get(repo_full_name, {}).values()
eligible = _filter_eligible_vscodeclaude_issues(list(issues), username)
# branch check unchanged
```

## HOW / DATA
The hub caller already passes the cache. Return value unchanged.
