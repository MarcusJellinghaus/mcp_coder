# Step 2 — Timeline model and comment placement

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Step 1 (`parse_failure_comment`) is done. Implement step 2 only, test first: write
> the tests below, then the code, then make all checks pass. One commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/timeline.py`
- `src/mcp_coder/services/issue_timeline/render.py` (type narrowing only, see HOW)
- `tests/services/issue_timeline/test_timeline.py`

## WHAT

```python
@dataclass(frozen=True)
class CommentEntry:
    """An issue comment; ``failure`` is set only for a trusted workflow comment."""

    at: datetime | None          # created_at as aware UTC; None when missing
    author: str | None
    body: str                    # raw body; renderers decide what to show
    url: str                     # the comment on GitHub
    trusted: bool
    failure: FailureComment | None = None


def comment_entry(data: CommentData, trusted: bool) -> CommentEntry: ...
def row_sort_key(row: TimelineRow) -> tuple[bool, datetime, int]: ...
def build_timeline(changes, builds, now, *, comments: Sequence[CommentEntry] = ()) -> tuple[TimelineRow, ...]: ...
```

Changed types:

- `BuildEntry.comments: tuple[CommentEntry, ...] = ()` (define `CommentEntry` above `BuildEntry`).
- `Period.comments: tuple[CommentEntry, ...] = ()` (after `bot_build`).
- `TimelineRow = Period | StateChange | BuildEntry | CommentEntry`.
- `IssueTimeline.comments_error: str | None = None` — last field (positional 5-argument
  construction in existing tests keeps working); docstring: why the comments part
  is missing.
- `_row_time(row) -> datetime | None` (a comment's `at`).

## HOW

- Imports: `CommentData` from `mcp_coder.mcp_workspace_github` (shim, next to
  `EventData`); `FailureComment`, `parse_failure_comment` from
  `mcp_coder.workflow_utils.failure_handling`; `job_path_from_build_url` from
  `mcp_coder.jenkins_operations.diagnostics`; `urlsplit` from `urllib.parse`.
  `services` → `workflow_utils` / `jenkins_operations` is already allowed.
- `comment_entry`: `at = parse_event_time(data["created_at"] or "")`;
  `failure = parse_failure_comment(data["body"]) if trusted else None`.
- Update the module docstring (comments are placed too) and `build_timeline`'s docstring.
- `_build_key` (sort key of builds) keeps its name; the URL helper is `_build_ref`.
- `render.row_cells`: adding `CommentEntry` to `TimelineRow` makes its build
  fallback (`build = row.build`) fail mypy. Add a minimal `CommentEntry` branch
  before it: `(_local(row.at) if row.at else "", "", "", _human_who(row.author), "")`
  (import `CommentEntry` from `.timeline`). Step 3 fills in Who and Details; no
  render tests in this step.

## ALGORITHM

```
_build_ref(url): segments = URL path from the first "/job/", stripped of "/", split on "/"
  odd-length list whose last segment is digits → (job_path_from_build_url(url), int(last)); else None
build_timeline: rows, ended_by = _period_rows(changes, now)
  builds, loose = attach each comment whose failure.build_url ref == (build.job_path, build.number) to that build (replace(entry, comments=...)), rest → loose
  children, top_level = _attach_builds(rows, builds)       # unchanged; builds carry their comments
  for c in loose: first Period with duration and start <= c.at and (current or c.at < start + duration) → its comments; else top-level
  replace periods with builds= (as today) and comments=; bot_build as today
  return tuple(sorted([*rows, *top_level, *top_comments], key=row_sort_key))
```

`row_sort_key(row) = (at is None, at or datetime.min.replace(tzinfo=UTC), rank)`
with rank 0 for `Period` / `StateChange`, 1 for `BuildEntry`, 2 for `CommentEntry`.
The sort is stable, so comments without a time keep input order at the end. Comments
attached to a build or a period keep input order (GitHub returns them chronologically).

## DATA

`build_timeline` returns the same tuple as today plus top-level `CommentEntry` rows;
periods and builds carry their comments in `comments`.

## Tests (`tests/services/issue_timeline/test_timeline.py`)

Helper `_comment(at, body="text", trusted=True, author="alice")` built through
`comment_entry` from a `CommentData` dict; failure bodies via `build_failure_comment`
(`_branch_head` patched, `BUILD_URL` in `patch.dict(os.environ, ...)`) or a literal
body copied from its format.

- `comment_entry`: trusted workflow body → `failure` set; untrusted look-alike → `failure is None`;
  `created_at=None` → `at is None`; `"…Z"` time → aware UTC.
- build match by job path + number with a different host / scheme than `BuildInfo.url`
  (e.g. comment `http://other:8080/job/Windows-Agents/job/Executor/5/`, build
  `job_path="Windows-Agents/Executor"`, `number=5`) → in the build's `comments`, also
  when the build is a period child.
- build match wins over time: comment time in the next (human) period, still under the build.
- untrusted look-alike with the same Build URL → placed by time, not under the build.
- Build URL without a number (`…/job/Executor/lastBuild/`) or of a build not loaded → by time.
- placement by time: inside a finished period; after `now` in the current period;
  top level before the first status change, while closed (after a `closed` row),
  during a one-sided removal (`duration=None`).
- no `created_at` → top level and last in the returned tuple.
- `row_sort_key` at equal times: period, then build, then comment.
- existing positional calls of `build_timeline` still pass unchanged.
