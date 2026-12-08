# Step 2 — `IssueRead.read_at` filled from the issue cache's last check

## LLM prompt

Read `pr_info/steps/summary.md` (design change 5) and this file. Implement step 2 only: add the field
`read_at` to `IssueRead`, fill it in `watch_labels.read_issues` from the `checked` value it already
reads, and fix the `current_status` docstring. Tests first. Run format, pylint, mypy, pytest (fast unit
set); commit once.

## WHERE

- `src/mcp_coder/jenkins_operations/console_log.py` — `IssueRead`, `current_status` docstring
- `src/mcp_coder/jenkins_tools/watch_labels.py` — `read_issues`
- `tests/jenkins_tools/test_watch_labels_github.py`

## WHAT

```python
@dataclass(frozen=True)
class IssueRead:
    names: list[str]
    closed: bool
    updated_at: datetime | None
    dependency_blocked: bool = False
    read_at: datetime | None = None  # when the issue cache was last refreshed (timezone-aware)
```

`read_issues(...)`: pass `read_at=checked` when building each `IssueRead` (keyword argument).

`current_status` docstring, `read_at` arg: "When the issue was read, e.g. the issue cache's last
check; None when unknown. Never the issue's `updated_at`."

## HOW

- New field last, with a default: every positional `IssueRead(...)` call (hub, tests) keeps working.
- No caller of `current_status` changes in this step.

## ALGORITHM

```
cached = get_all_cached_issues(...)
checked = get_issue_cache_last_checked(repo_id)     # already there
validate freshness                                   # unchanged
for each number: IssueRead(..., read_at=checked)
```

## Tests (write first)

In `test_watch_labels_github.py` (it already fakes the cache and `get_issue_cache_last_checked`):
- `read_issues` returns reads whose `read_at` equals the faked last-checked time;
- `GitHubCheck.read()` carries the same `read_at`.

## DATA

`IssueRead.read_at: datetime | None`, timezone-aware UTC (the cache value is aware; the freshness
check already subtracts it from `utcnow()`).
