# Step 8 — Kept rows survive a full cache refresh

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md` only (steps 1–7 are done).
> Follow TDD: write the tests first, then the code. Run the code quality checks from `.claude/CLAUDE.md` (mypy, ruff, the targeted pytest run with the unit marker filter), format, and make exactly one commit.

## Why

A full refresh lists open issues only (`state="open"`), and the engine replaces a repo's issue set with each result. Two cases would lose a kept row:

- a closed issue that is already kept;
- an active issue that closed just before a full refresh, before the next incremental poll saw it closed.

Passing both as `additional_issues` puts them back.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cycle.py` (`build_cached_issues_by_repo`)
- `src/mcp_coder/hub/core/sources/issue_cache.py` (`IssueCacheSource.poll`)
- `tests/workflows/vscodeclaude/test_cycle.py`
- `tests/hub/core/sources/test_issue_cache.py` (the `G2.build_cached` fake gains the parameter; update any `cache_calls` assertions)

## WHAT

```python
def build_cached_issues_by_repo(
    repo_names: list[str],
    sessions: list[VSCodeClaudeSession] | None = None,
    force_refresh: bool = False,
    extra_issues: Mapping[str, Collection[int]] | None = None,
) -> tuple[dict[str, dict[int, IssueData]], set[str]]:
    """...
    extra_issues: More issue numbers per repo full name to pass as
        ``additional_issues`` (e.g. closed issues a caller still shows).
    """
```

## HOW

- `cycle.py`:
  - Fold `extra_issues` into the existing `sessions_by_repo` defaultdict.
  - Change the guard `if sessions and repo_full_name in sessions_by_repo` to `if repo_full_name in sessions_by_repo`.
  - De-duplicate while keeping order (`list(dict.fromkeys(...))`).
  - Import `Mapping` from `collections.abc`; `Collection` is already imported.
  - `cycle.py` stays under 750 lines.
- `issue_cache.py`: per shown repo, take the numbers of `ctx.snapshot.scope_rows` keys in that repo (matched casefolded on `key[0]` against `ref.full_name`). Pass `extra_issues={ref.full_name: numbers}` when there are any.
  - This covers kept rows and every active row of the last snapshot.
  - Open issues cost no extra request. `get_all_cached_issues` does not fetch cached `additional_issues` up front on a full refresh, and on incremental runs it fetches only uncached entries or those older than `cache_refresh_minutes`.
  - `ref.full_name` and `cycle.py`'s `repo_full_name_from_url` both derive from the same `repo_url`.

## ALGORITHM

```
# cycle.py
for repo, numbers in (extra_issues or {}).items(): sessions_by_repo[repo].extend(numbers)
...
if repo_full_name in sessions_by_repo: additional_issues = list(dict.fromkeys(sessions_by_repo[repo_full_name]))

# issue_cache.py, inside the per-repo loop
numbers = [n for (repo, n) in (row.key for row in ctx.snapshot.scope_rows) if repo.casefold() == wanted]
build_cached_issues_by_repo([ref.name], sessions_or_none, force_refresh=ctx.full,
                            extra_issues={ref.full_name: numbers} if numbers else None)
```

## DATA

There is no new return value. The closed kept issue comes back in the cached dict, so the engine keeps it in `issues`.

## Tests (write first)

- `test_cycle.py` (reuse the `TestBuildCachedIssuesForceRefresh` fixture style with `get_all` mocked):
  - `extra_issues={"owner/repo1": [5, 6]}` → `additional_issues == [5, 6]`, with no sessions given;
  - sessions plus extras → session numbers first, then extras, without duplicates;
  - an extra for another repo is not passed;
  - with no extras and no sessions, `additional_issues is None` (unchanged).
- `test_issue_cache.py`:
  - a snapshot whose `scope_rows` hold `(owner/a, 7)` (kept, closed) and `(owner/a, 9)` (active) → the call for repo `a` gets `extra_issues={"owner/a": [7, 9]}`, for incremental and full polls alike;
  - an empty snapshot → `extra_issues` is `None`.
  - Update the `G2.build_cached` fake signature and its recorded call tuple.
- Other tests that mock `build_cached_issues_by_repo` with `MagicMock` need no change. Run `tests/workflows/vscodeclaude/test_cycle.py` and `tests/hub/core/sources/test_issue_cache.py`.
