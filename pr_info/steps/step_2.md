# Step 2 — `github_not_found`, `part_errors()` and 404 / 410 detection

## LLM prompt

> Read `pr_info/steps/summary.md` (design changes 2 and 3), then implement
> `pr_info/steps/step_2.md`: add `github_not_found` and `part_errors()` to
> `IssueTimeline`, and set `github_not_found` in `load.py` when the GitHub part
> fails with a `GithubException` of status 404 or 410. Tests first, then code.
> Do not change the text renderer. One commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/timeline.py`
- `src/mcp_coder/services/issue_timeline/load.py`
- `tests/services/issue_timeline/test_timeline.py`
- `tests/services/issue_timeline/test_load.py`

## WHAT

`timeline.py` — `IssueTimeline`:

```python
github_not_found: bool = False   # last field; tests build IssueTimeline positionally

def part_errors(self) -> dict[str, str | None]:
    """Return each part's failure reason; ``None`` for a part that loaded.

    A new timeline part adds its ``*_error`` field here.
    """
    return {"github": self.github_error, "jenkins": self.jenkins_error}
```

**Conditional — siblings landed first:** `part_errors()` returns every
`*_error` field `IssueTimeline` has when this step is implemented, not only
`github` and `jenkins` — e.g. `"comments": self.comments_error` (#1835) and
`"pr": self.pr_error` (#1836) if those fields exist.

Document `github_not_found` in the class docstring: GitHub answered 404 / 410
for the issue.

`load.py`:

```python
NOT_FOUND_STATUSES = (404, 410)

def _github_part(
    repo_url: str, number: int, paused_until: datetime | None
) -> tuple[list[EventData], str | None, bool]:
    """... third value: GitHub reported the issue as missing (404 / 410)."""
```

## HOW

- Import `GithubException` from `mcp_coder.mcp_workspace_github` (already
  exported by the shim).
- `load_timeline` unpacks three values and passes
  `github_not_found=not_found` to `IssueTimeline`.
- Every other return path of `_github_part` returns `False` as third value.

## ALGORITHM (broad `except` in `_github_part`)

```
rate_limit = as_rate_limit(exc)
if rate_limit is not None: return [], rate_limit_text(rate_limit.reset_at), False
not_found = isinstance(exc, GithubException) and exc.status in NOT_FOUND_STATUSES
return [], str(exc), not_found
```

## DATA

- `IssueTimeline(..., github_not_found=True)` only for a 404 / 410 GitHub failure.
- `part_errors()` → e.g. `{"github": "404 ...", "jenkins": None}`.

## Tests (write first)

`test_timeline.py`:
- `github_not_found` defaults to `False` with positional construction.
- `part_errors()` with no part failed, one failed, both failed.
- `part_errors()` has one key per `*_error` field of `IssueTimeline`
  (compare against `dataclasses.fields`), so a sibling's part
  (`comments_error`, `pr_error`) can't be left out. If such a field exists:
  GitHub and Jenkins failed but that part loaded → not every value is set
  (the CLI's "every part failed" exit 1 does not apply); all failed → every
  value set.

`test_load.py` (existing `Fakes`; `fakes.github.error = ...`):
- `GithubException(404, {"message": "Not Found"})` → `github_not_found is True`,
  `github_error` set, Jenkins part still loaded.
- Parametrize the negative cases → `github_not_found is False`:
  `GithubException(500, ...)`, `IssueIdentityMismatchError(...)`,
  `GitHubRateLimitError(...)`, `RuntimeError(...)`.
- Existing equality assertions keep passing (default `False`).
