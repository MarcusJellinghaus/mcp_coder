# Step 3 — Load the PR part; docs and dialog docstring

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Steps 1 and 2 are done. Write the tests first, then the code, then the doc edits. Run the
project's checks and make exactly one commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/load.py`
- `tests/services/issue_timeline/test_load.py`
- `src/mcp_coder/hub/ui/history_dialog.py` (module docstring only)
- `docs/hub/requirements.md` (R-52), `docs/hub/data-model.md` (§4.13),
  `docs/hub/data-inventory/pr.md` ("Closed (not needed)" bullet)

## WHAT

Imports from the shim: `IssuePRs`, `RepoIdentifier`, `query_issue_prs`. From `.timeline`:
`PrEvent`, `parse_event_time`.

```python
PR_LOOKUP_FAILED = "PR lookup failed"

def _github_part(repo_url, number, paused_until
                 ) -> tuple[list[EventData], str | None, IssueManager | None]
def pr_events(issue_prs: IssuePRs, repo_url: str) -> list[PrEvent]
def _pr_part(manager: IssueManager | None, skip_reason: str | None,
             repo_url: str, number: int) -> tuple[list[PrEvent], str | None]
```

- `_github_part` returns its manager as the third element. It returns `None` when the PR
  lookup must be skipped:
  - paused;
  - the constructor raised (`manager` is still `None`);
  - `as_rate_limit(exc)` is not `None`.

  On any other error, `IssueIdentityMismatchError` included, it returns the built manager.
- `load_timeline`:

  ```python
  events, github_error, manager = _github_part(...)
  prs, pr_error = _pr_part(manager, github_error, repo_url, number)
  rows = build_timeline(changes_from_events(events), builds, now, prs=prs)
  return IssueTimeline(rows, now, github_error, jenkins_error, note, pr_error)
  ```

- Docstrings:
  - module: "GitHub events, closing PRs and executor-job builds";
  - `load_timeline`: "at most two GitHub requests (events, one GraphQL PR lookup) and one
    Jenkins request".

## ALGORITHM

```
_pr_part: if manager is None: return [], skip_reason
    issue_prs = query_issue_prs(manager, number)
    if issue_prs is None: logger.warning("Timeline: PRs of issue #%s not loaded", number)
                          return [], PR_LOOKUP_FAILED
    return pr_events(issue_prs, repo_url), None
pr_events: repo = RepoIdentifier.from_repo_url(repo_url); for pr in issue_prs.prs:
    full, _, num = pr.ref.rpartition("#"); url = f"https://{repo.hostname}/{full or repo.full_name}/pull/{num}"
    for kind, raw, wanted in (("opened", pr.created_at, True),
            ("merged", pr.merged_at, pr.state == "merged"), ("closed", pr.closed_at, pr.state == "closed")):
        at = parse_event_time(raw) if wanted and raw is not None else None   # None → TypeError otherwise
        if at is not None: append PrEvent(at, kind, pr.ref, pr.author, url)
```

`query_issue_prs` never raises; it logs only at DEBUG, hence the WARNING here.
`RepoIdentifier.from_repo_url` cannot fail in this flow: the PR part runs only with a
manager, and the manager's constructor already parsed the same URL.

## DATA

`IssueTimeline(..., pr_error)`: `None` when the lookup succeeded (including empty results).
Otherwise it is `"PR lookup failed"`, or the GitHub part's reason when the lookup was skipped.

## Tests (`test_load.py`)

- Add a `FakePrLookup` (callable) that records `(manager, number)` calls and returns a
  scripted `IssuePRs | None`, default `IssuePRs()`. Patch it in `Fakes` with
  `monkeypatch.setattr(load, "query_issue_prs", self.prs)`. Existing equality assertions
  keep working through the `pr_error` default.
- `test_load_timeline_both_parts_ok`: also assert
  `fakes.prs.calls == [(fakes.github, 1)]` (the manager is reused) and
  `fakes.github.constructed == [URL]`.
- `pr_events`, parametrized over `IssuePR(...)` values with GraphQL `Z` strings:
  - merged → kinds `["opened", "merged"]`, no closed row although `closed_at` is set;
  - closed → `["opened", "closed"]`;
  - open → `["opened"]`;
  - `created_at=None` → no opened row;
  - unparseable `merged_at` → no merged row;
  - cross-repo `o/other#3` → url `https://github.com/o/other/pull/3`;
  - same repo `#12` → `https://github.com/owner/repo/pull/12`;
  - empty author is kept as `""`.

  Check the times are aware UTC.
- Lookup returns `None` → `pr_error == "PR lookup failed"`, one WARNING from `load.__name__`,
  and the GitHub / Jenkins parts are unaffected.
- Merged PR through `load_timeline` → the rows contain the `PrEvent`s with
  `build_timeline`'s role.
- Skip cases, parametrized; for each, `fakes.prs.calls == []` and `pr_error == github_error`:
  - paused → `rate_limit_text(PAUSED_UNTIL)`;
  - constructor error;
  - `GitHubRateLimitError` from the events call.
- A non-rate-limit events error (`RuntimeError`) still runs the PR lookup.

## Docs

- `history_dialog.py` module docstring: "Double-clicking a build opens its console, a PR
  row its pull request, with the desktop's browser; …".
- R-52 (`docs/hub/requirements.md`): add that the PRs closing the issue (GitHub's closing
  references into the default branch; open, merged, closed) show as rows `PR #N opened` /
  `merged` / `closed` at their times. Who is bot inside a `bot_busy` period, otherwise
  human (author only on `opened`). Double-click opens the PR, and the PR lookup fails on its own.
- data-model §4.13:
  - `load_timeline` fetches the GitHub part, the PR part (`query_issue_prs`, skipped with
    the GitHub reason when paused, rate-limited or without a manager) and the Jenkins part;
  - signature `build_timeline(changes, builds, now, *, prs=())`;
  - `TimelineRow` includes `PrEvent(at, kind, ref, author, url, role)`;
  - `IssueTimeline` lists `pr_error`;
  - rules: the PR role window `start <= at <= end` over `bot_busy` periods; order at equal
    times period/close < PR < build.
- `docs/hub/data-inventory/pr.md` "Closed (not needed)" bullet: drop "the PR's own merged /
  closed state". Instead say the hub table still doesn't read it, while History reads the
  closing PRs' times through `query_issue_prs` (R-52).
