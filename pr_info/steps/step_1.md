# Step 1 — `read_issues` returns the raw cache; dynamic repo read

## LLM prompt

Read `pr_info/steps/summary.md` (design) and this file. Implement step 1 only: tests first, then the
code. `--issues` (list mode) must behave exactly as before. Run mypy, ruff and pytest
(`extra_args=["-n", "auto"]`), format, and make one commit.

## WHERE

- `src/mcp_coder/jenkins_tools/watch_labels.py`
- `src/mcp_coder/jenkins_tools/watch_issues.py`
- `tests/jenkins_tools/test_watch_labels_github.py`
- `tests/jenkins_tools/test_watch_issues.py`

## WHAT

`watch_labels.py`:

```python
class IssueReads(NamedTuple):
    """One issue-cache read of a repo."""
    reads: dict[int, IssueRead | None]   # requested number -> read; None: not cached
    cached: list[Mapping[str, Any]]      # the raw cached issues (all of the repo)
    read_at: datetime | None             # the cache's last check

def issue_read(raw: Mapping[str, Any], read_at: datetime | None) -> IssueRead:
    """Convert one raw cached issue; raises KeyError / ValueError / TypeError on bad data."""

def read_issues(repo_id, repo_url, issues, utcnow=...) -> IssueReads: ...
```

- `issue_read` is the body of today's comprehension in `read_issues` (labels, closed, updated_at,
  `blocked_by_open`, `read_at`), moved out unchanged.
- `read_issues` keeps its checks and its `GitHubReadError` wrapping; returns
  `IssueReads(result, list(cached), checked)`.
- `GitHubCheck.read`: `read_issues(...).reads[self.issue]`.

`watch_issues.py`, `Repo` gets two fields with defaults (after `prs`):

```python
    # Numbers read on every read besides the entries (epic mode: the epic and the
    # --issues entries of this repo); empty in list mode.
    always: list[int] = field(default_factory=list)
    last: IssueReads | None = None  # the last successful read
```

`_repo` builds the read dynamically:

```python
def _read(repo: Repo, repo_id: RepoIdentifier, url: str) -> dict[int, IssueRead | None]:
    """Read repo.always plus the current entries; keep the whole read in repo.last."""
```

## ALGORITHM

```
_read(repo, repo_id, url):
    numbers = list(dict.fromkeys([*repo.always, *(e.issue for e in repo.entries)]))
    found = read_issues(repo_id, url, numbers)      # raises GitHubReadError
    repo.last = found
    return found.reads
_repo: repo = Repo(name, lambda: {}, waiting, group.entries, prs=...); repo.read = functools.partial(_read, repo, group.repo_id, url)
```

## DATA

- `read_issues` → `IssueReads`; `Repo.read()` still returns `dict[int, IssueRead | None]`.
- In list mode `always` is empty and the entries never change → the same numbers as today.

## Tests (first)

- `test_watch_labels_github.py`: `_read_issues` callers use `.reads`; new test: `cached` holds the raw
  cached dicts and `read_at` equals the cache's last check.
- `test_watch_issues.py`: the fixture's fake `read_issues` returns
  `watch_labels.IssueReads({}, [], None)`; new test: after `repo.always = [7]` the read asks for
  `[7, <entries>]` without duplicates and stores `repo.last`.
- Existing list-mode tests (`test_watch_list.py`) pass unchanged.
