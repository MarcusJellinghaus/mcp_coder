# Step 4 — Loading the comments part

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`).
> Steps 1–3 are done. Implement step 4 only, test first: write the tests below, then
> the code, then make all checks pass. One commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/load.py`
- `tests/services/issue_timeline/test_load.py`

## WHAT

```python
def _reason(exc: Exception) -> tuple[str, bool]:
    """Return the reason text of a failed GitHub request and whether it was a rate limit."""

def _github_part(
    repo_url: str, number: int, paused_until: datetime | None
) -> tuple[list[EventData], list[CommentEntry], str | None, str | None]:
    """Return events, comments, the events reason and the comments reason."""
```

`load_timeline` keeps its signature.

## HOW

- Imports: `get_trusted_commenters`, `is_trusted_author` from
  `mcp_coder.mcp_workspace_github` (shim); `CommentEntry`, `comment_entry` from `.timeline`.
- `_reason`: `as_rate_limit(exc)` → `(rate_limit_text(reset_at), True)`, else
  `(str(exc), False)`. The separate `IssueIdentityMismatchError` branch folds into it
  (same text); drop the import if unused.
- `load_timeline`: `events, comments, github_error, comments_error = _github_part(...)`;
  `build_timeline(changes_from_events(events), builds, now, comments=comments)`;
  `IssueTimeline(rows, now, github_error, jenkins_error, note, comments_error)`.
- Docstrings: module ("each part fails on its own": events, comments, builds);
  `load_timeline` — no longer "at most one GitHub and one Jenkins request": the GitHub
  part is an events request plus an issue GET and one comments page per 30 comments;
  comments are skipped while paused or after a rate limit on the events request.
- Each `except Exception` keeps the existing `# pylint: disable=broad-exception-caught`
  with its one-line reason comment.

## ALGORITHM

```
if paused_until: reason = rate_limit_text(paused_until); return [], [], reason, reason
try manager = IssueManager(repo_url=repo_url) except → reason = _reason(exc)[0]; return [], [], reason, reason
try events = manager.get_issue_events(...) except → events_error, limited = _reason(exc)
if limited: return [], [], events_error, events_error             # no comments request
try trusted = get_trusted_commenters(); comments = [comment_entry(c, is_trusted_author(c["user"], c["author_association"], trusted)) for c in manager.get_comments(number)]
except → return events, [], events_error, _reason(exc)[0];  else return events, comments, events_error, None
```

## DATA

`IssueTimeline.comments_error`: `None` when comments loaded (an empty list included —
`get_comments` returns `[]` for swallowed errors; `render.notes()` says so), else the reason.

## Tests (`tests/services/issue_timeline/test_load.py`)

- `FakeIssueManager`: `comments: list[CommentData]`, `comments_error`, records
  `comment_calls`; `get_comments(issue_number)` raises or returns them.
- `Fakes`: monkeypatch `load.get_trusted_commenters` → `frozenset({"trusted-login"})`.
- comments loaded: one construction (`constructed == [URL]`), `comment_calls == [1]`,
  rows contain the comments placed by `build_timeline(..., comments=...)`.
- trust: an `author_association="NONE"` comment by `trusted-login` is trusted, by
  `mallory` untrusted (its look-alike failure body not parsed).
- comments error alone (`RuntimeError("boom")`) → `comments_error == "boom"`,
  `github_error is None`, event rows still there.
- comments rate limit → `comments_error == rate_limit_text(reset)`.
- events rate limit → no `get_comments` call, `comments_error == github_error`.
- events non-rate-limit error → comments still requested.
- pause → no construction, both reasons the pause text.
- constructor error → both reasons the message, no calls.
- existing tests keep passing (default `comments=[]`, `comments_error=None`).
