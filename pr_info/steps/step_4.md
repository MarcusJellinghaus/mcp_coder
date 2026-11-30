# Step 4 — GitHub read in the helper

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`). Implement only
> this step in `tools/jenkins_watch_labels.py`: tests first, then the code. The watcher does
> not use it yet. Tests fake every GitHub/config access — no test reads the real user
> config or GitHub. Run pylint, pytest (fast unit tests) and mypy as described in
> `.claude/CLAUDE.md`; all must pass. Format, then make one commit.

## Precondition

If `mcp_coder.mcp_workspace_github` does not export `get_all_cached_issues`,
`get_issue_cache_last_checked`, `get_github_token`, `set_traffic_log_context`,
`IssueManager` and `RepoIdentifier`, or `mcp_coder.cli.commands.coordinator.core` lacks
`find_waiting_build` / `load_repo_config`: write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/jenkins_watch_labels.py`
- `tests/tools/test_jenkins_watch_labels.py`

## WHAT

```python
from mcp_coder.cli.commands.coordinator.core import find_waiting_build, load_repo_config
from mcp_coder.mcp_workspace_github import (
    IssueData, IssueManager, RepoIdentifier, get_all_cached_issues,
    get_github_token, get_issue_cache_last_checked, set_traffic_log_context,
)
from mcp_coder.utils.jenkins_operations import BuildInfo, JenkinsClient
from mcp_coder.utils.user_config import get_cache_refresh_minutes

CACHE_FRESH_MINUTES = 2


class GitHubReadError(Exception):
    """A GitHub read failed: exception, rate limit, stale cache or issue missing."""


@dataclass(frozen=True)
class IssueRead:
    names: list[str]              # all labels on the issue
    closed: bool
    updated_at: datetime | None   # timezone-aware UTC


@dataclass(frozen=True)
class GitHubCheck:
    issue: int
    repo_url: str
    repo_id: RepoIdentifier
    executor_job: str
    utcnow: Callable[[], datetime] = lambda: datetime.now(UTC)

    def read(self) -> IssueRead: ...                       # raises GitHubReadError
    def waiting_build(self, client: JenkinsClient) -> bool: ...


def github_setup(issue: int | None, repo: str | None) -> tuple[GitHubCheck | None, str | None]: ...
def build_end(build: BuildInfo) -> datetime | None: ...
def current_status(log_label: str | None, log_end: datetime | None,
                   read: IssueRead | None) -> list[str] | None: ...
```

## ALGORITHM

`GitHubCheck.read`:

```
try:
    issues = get_all_cached_issues(self.repo_id, IssueManager(repo_url=self.repo_url),
        additional_issues=[self.issue], cache_refresh_minutes=get_cache_refresh_minutes())
    checked = get_issue_cache_last_checked(self.repo_id)
except Exception as e:  # pylint: disable=broad-exception-caught  (rate limits included)
    raise GitHubReadError(str(e) or type(e).__name__) from e
if checked is None or self.utcnow() - checked > timedelta(minutes=CACHE_FRESH_MINUTES):
    raise GitHubReadError("issue cache not refreshed")
issue = next((i for i in issues if i["number"] == self.issue), None) -> else GitHubReadError
try:
    return IssueRead(issue["labels"], issue["state"] == "closed", parse(issue["updated_at"]))
except (KeyError, ValueError) as e:     # malformed timestamp / missing field = failed read
    raise GitHubReadError(f"unexpected issue data: {e}") from e
```

`parse`: None stays None; else `datetime.fromisoformat(...)`, naive → `replace(tzinfo=UTC)`.
A malformed `updated_at` counts as a failed read, never an exception out of `watch()`.
A fresh `last_checked` counts whichever session refreshed the cache.

`github_setup` (returns `(check, None)` or `(None, note)`; `(None, None)` without `--issue`):

```
if issue is None: return None, None
if not repo: return None, "note: --issue without --repo: no GitHub check, watching the logs only"
config = load_repo_config(repo); url, job = config["repo_url"], config["executor_job_path"]
if not url/job are non-empty str: return None, f"note: [coordinator.repos.{repo}] has no repo_url / executor_job_path: ..."
try RepoIdentifier.from_repo_url(url) except ValueError: return None, "note: invalid repo_url ..."
if not get_github_token(): return None, "note: no GitHub token: ..."
set_traffic_log_context("jenkins_watch"); return GitHubCheck(issue, url, repo_id, job), None
```

`waiting_build`: `return find_waiting_build(client, self.executor_job) is not None`
(JenkinsError propagates — the watcher's poll handling deals with it).

`build_end`: `None if build.duration_ms is None else build.timestamp + timedelta(milliseconds=build.duration_ms)`.

`current_status`:

```
if read is None: return [log_label] if log_label else None   # None = no label known
if log_label is None or log_end is None: return status_labels(read.names)
if read.updated_at is not None and read.updated_at > log_end: return status_labels(read.names)
return [log_label]
```

## Tests (monkeypatch the bare-name module object `jenkins_watch_labels`)

Fake `load_repo_config`, `IssueManager`, `get_all_cached_issues`,
`get_issue_cache_last_checked`, `get_cache_refresh_minutes`, `get_github_token`,
`set_traffic_log_context`, `find_waiting_build`; fixed `utcnow`.

- good read: labels, `closed`, tz-aware `updated_at`; `additional_issues=[43]` passed
- closed issue → `closed=True`
- cache `last_checked` 3 min old → `GitHubReadError`; 1 min old (another session) → good
- `get_all_cached_issues` raises a rate-limit-like exception → `GitHubReadError`
- issue missing from the result → `GitHubReadError`
- malformed `updated_at` (e.g. `"not-a-date"`) → `GitHubReadError`
- `github_setup`: issue None → `(None, None)`; repo None → note; config without
  `repo_url` → note; invalid `repo_url` → note; no token → note; all present → check
- `waiting_build` True/False from the faked `find_waiting_build`, called with `executor_job`
- `current_status`: no read → `[log]`; no log label → read; `duration_ms` None → read;
  `updated_at` newer → read; older → `[log]`; `updated_at` None → `[log]`
- `build_end` with and without `duration_ms`

## DATA

`IssueRead(names, closed, updated_at)`; `current_status` → `list[str] | None`.
