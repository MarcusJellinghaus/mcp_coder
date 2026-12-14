# Step 4 — `issue_timeline/load.py`: `load_timeline` with the GitHub and Jenkins parts

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
> Write the tests first, then the code. Make one commit with tests + code, all checks passing.
> `src/mcp_coder/hub/core/history.py` stays untouched in this step.

## WHERE

- `src/mcp_coder/services/issue_timeline/timeline.py`: add `IssueTimeline`.
- `src/mcp_coder/services/issue_timeline/load.py`: new.
- `tach.toml`: module `mcp_coder.services` gains `{ path = "mcp_coder.workflow_utils" }`
  (comment: `as_rate_limit`). Also update the module comment: issue timeline, consumers hub and
  the later CLI.
- `tests/services/issue_timeline/test_load.py`: new, ported from
  `tests/hub/core/test_history_load.py`.

## WHAT

In `timeline.py` (the model stays in one place):

```python
@dataclass(frozen=True)
class IssueTimeline:
    """The timeline of one issue at load time, with the reason for each part that failed."""
    rows: tuple[TimelineRow, ...]
    now: datetime                  # load time; current period's duration is "as of" this
    github_error: str | None
    jenkins_error: str | None
    jenkins_note: str | None       # which builds were searched; set when the Jenkins part loaded
```

In `load.py`:

```python
BUILDS_SEARCHED = 100
HISTORY_EVENT_TYPES = (IssueEventType.LABELED, IssueEventType.UNLABELED,
                       IssueEventType.CLOSED, IssueEventType.REOPENED)   # moved unchanged

def rate_limit_text(until: datetime | None) -> str
    # "rate limited (reset time unknown)" | f"rate limited until {until.astimezone():%H:%M}"

def _github_part(repo_url: str, number: int, paused_until: datetime | None
                 ) -> tuple[list[EventData], str | None]          # moved; takes repo_url, not RepoRef

def _jenkins_part(repo_name: str, job: str | None, number: int
                  ) -> tuple[list[BuildEntry], str | None]         # moved; matches via parse_build

def load_timeline(
    repo_name: str, repo_url: str, executor_job_path: str | None,
    number: int, paused_until: datetime | None, now: datetime,
) -> IssueTimeline
```

## ALGORITHM

```
events, github_error = _github_part(repo_url, number, paused_until)    # no call while paused
builds, jenkins_error = _jenkins_part(repo_name, executor_job_path, number)
note = None if jenkins_error else f"searched the newest {BUILDS_SEARCHED} builds of {executor_job_path}"
rows = build_timeline(changes_from_events(events), builds, now)
return IssueTimeline(rows, now, github_error, jenkins_error, note)
```

`_jenkins_part` keeps today's messages and behaviour:

- No job → `"no executor_job_path for {repo_name}"`.
- Any exception from `create_jenkins_client()` / `get_builds_overview([job], BUILDS_SEARCHED)` is
  logged as one warning naming the job, and its text becomes the reason.
- The part keeps the builds whose `parse_build(b)` has `repo == repo_name and issue == number`, as
  `BuildEntry(b, parsed.step)`.

`_github_part` keeps today's handling:

- `IssueManager(repo_url=...)` then `get_issue_events(number, event_types=list(HISTORY_EVENT_TYPES))`.
- `IssueIdentityMismatchError` → its text.
- Other exceptions → `rate_limit_text(reset_at)` when `as_rate_limit(exc)` matches, else the
  exception text. The broad catch keeps its pylint disable and its comment.

## HOW

Imports:

- `mcp_coder.jenkins_operations.client.create_jenkins_client`
- `mcp_coder.jenkins_operations.executor.parse_build`
- `mcp_coder.mcp_workspace_github` (`EventData`, `IssueEventType`, `IssueIdentityMismatchError`,
  `IssueManager`)
- `mcp_coder.workflow_utils.rate_limit.as_rate_limit`
- `.timeline`

Tests patch `mcp_coder.services.issue_timeline.load.IssueManager` and `.create_jenkins_client`.

## DATA

`IssueTimeline`; a failed part leaves `[]` input and its reason, and the other part still shows.

## Tests (write first): `test_load.py`

Port every case of `test_history_load.py` (same fakes, `IssueManager` / `create_jenkins_client`
patched on `load`), adapted:

- Calls use plain values: `load_timeline("repo", "https://github.com/owner/repo", JOB, 1, paused, NOW)`.
- Both parts ok: one `IssueManager` construction with the URL, one events call with
  `HISTORY_EVENT_TYPES`, one overview call `([JOB], 100)`, note text, `timeline.now == NOW`. Only
  builds of section `repo` issue 1 are kept (not `repo2 - #1`, not `repo - #2`, not test builds).
  The unnamed build with LABEL is kept.
- Paused: no GitHub construction; `github_error == rate_limit_text(PAUSED_UNTIL)`; builds still
  loaded.
- GitHub errors: rate limit with / without reset, identity mismatch, other error, constructor
  error.
- No `executor_job_path`: no client created; reason text; GitHub part still shown.
- Jenkins errors (client creation, overview request): reason, one warning naming the job.
- Both parts failing: `rows == ()` and both reasons.

The old "repo not configured" case moves to the hub action in step 6.
