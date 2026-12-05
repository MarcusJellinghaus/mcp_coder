# Step 5 — `build_cached_issues_by_repo(..., force_refresh=False)`

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 5** as described in `pr_info/steps/step_5.md`. Write the test in `tests/workflows/vscodeclaude/test_cycle.py` first, then add the keyword. Run all checks. One commit.

## Goal

The hub's issue poll can force a refresh with the same cache builder the CLI uses.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cycle.py`
- `tests/workflows/vscodeclaude/test_cycle.py`

## WHAT

```python
def build_cached_issues_by_repo(
    repo_names: list[str],
    sessions: list[VSCodeClaudeSession] | None = None,
    force_refresh: bool = False,
) -> tuple[dict[str, dict[int, IssueData]], set[str]]
```

## HOW

Replace the hard-coded `force_refresh=False` in the `get_all_cached_issues(...)` call with `force_refresh=force_refresh`. Document the keyword in the docstring. The callers in `cycle.py` (`run_launch_cycle`, `collect_status`) do **not** pass it. That keeps the existing test mocks shaped `lambda repo_names, sessions=None` valid.

## Tests (write first)

In `test_cycle.py`, using the patching of the moved `TestBuildCachedIssuesRateLimit` (`load_repo_config`, `IssueManager` and `get_all_cached_issues` on `cycle`):

- `build_cached_issues_by_repo(["repo1"], force_refresh=True)` → `get_all_cached_issues` is called with `force_refresh=True`.
- With the default, it is called with `force_refresh=False`.

## DATA

Unchanged: `(cached_issues_by_repo, failed_repos)`.
