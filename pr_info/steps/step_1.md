# Step 1: `read_issues` — one cache read for several issues of a repo

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) only. Write the tests first, then the code. Run
`run_format_code`, pylint, mypy and pytest (`-n auto`, unit markers excluded);
all must pass. One commit.

## WHERE

- `tools/jenkins_watch_labels.py` — new function `read_issues`; `GitHubCheck.read` rewritten on top of it.
- `tests/tools/test_jenkins_watch_issues.py` — new file (tools dir is already on `sys.path` via `tests/tools/conftest.py`; import with `importlib.import_module("jenkins_watch_labels")`).

## WHAT

```python
def read_issues(
    repo_id: RepoIdentifier,
    repo_url: str,
    issues: list[int],
    utcnow: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> dict[int, IssueRead | None]:
    """Refresh the issue cache once and return each listed issue's read.

    Returns: issue number -> IssueRead, or None when the issue is not in the cache.
    Raises: GitHubReadError on an exception (rate limits included), a stale
        cache, or malformed issue data.
    """
```

`GitHubCheck.read()` becomes:

```python
read = read_issues(self.repo_id, self.repo_url, [self.issue], self.utcnow)[self.issue]
if read is None:
    raise GitHubReadError(f"issue #{self.issue} not in the issue cache")
return read
```

## HOW

- Move the body of today's `GitHubCheck.read` into `read_issues` unchanged in
  substance: `get_all_cached_issues(repo_id, IssueManager(repo_url=repo_url),
  additional_issues=issues, cache_refresh_minutes=get_cache_refresh_minutes())`,
  then `get_issue_cache_last_checked`, then the `CACHE_FRESH_MINUTES` check.
- It must use the module-level names (`get_all_cached_issues`, `IssueManager`,
  `get_issue_cache_last_checked`, `get_cache_refresh_minutes`): existing tests
  in `tests/tools/test_jenkins_watch_labels_github.py` monkeypatch them on
  this module and must pass unchanged (including the kwargs assertion
  `{"additional_issues": [43], "cache_refresh_minutes": 5}`).
- Update the module docstring's "GitHub read" paragraph: one read covers
  several issues of a repo.
- `jenkins_watch_labels.py` is 544 lines; stay below 600.

## ALGORITHM

```
try: all = get_all_cached_issues(..., additional_issues=issues, ...); checked = last_checked(repo_id)
except Exception as e: raise GitHubReadError(str(e) or type(e).__name__)
if checked is None or utcnow() - checked > CACHE_FRESH_MINUTES: raise GitHubReadError("issue cache not refreshed")
by_number = {i.get("number"): i for i in all}
for n in issues: raw = by_number.get(n); result[n] = None if raw is None else IssueRead(labels, state=="closed", _parse_time(updated_at))
(KeyError, ValueError, TypeError) while building -> GitHubReadError(f"unexpected issue data: {e}")
```

## DATA

`dict[int, IssueRead | None]` with one key per requested issue, in request order.

## Tests (new file `tests/tools/test_jenkins_watch_issues.py`)

Own small fake (monkeypatch the four names on `jenkins_watch_labels`; don't import fixtures from other test files):

- two issues in one call → one `get_all_cached_issues` call with `additional_issues=[43, 44]`; both reads returned.
- an issue missing from the cache → `None` for it, the other still read.
- stale cache / exception / malformed data → `GitHubReadError`.
- `GitHubCheck.read()` with the issue missing still raises `GitHubReadError` naming "not in the issue cache".

If a fixture is registered via `@pytest.fixture(name=...)`, add its function
name to `vulture_whitelist.py` (see the existing `tests/tools/...` entries).
