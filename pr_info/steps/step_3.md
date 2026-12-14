# Step 3 — Timeline loads older builds back to the issue's start

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
> Steps 1–2 are done (`JenkinsTimeoutError` in `client_base`, `JenkinsClient.get_job_builds`).
> Write the tests first, then the code. Stay inside the Jenkins part of `load.py` and the
> `jenkins_note` text; do not add fields to `IssueTimeline` (only its `jenkins_note` docstring changes). One commit for this step.

## Precondition

`src/mcp_coder/services/issue_timeline/load.py` still has `_jenkins_part` and `load_timeline`
calling `changes_from_events(events)`. If either is gone, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/services/issue_timeline/load.py`
- `src/mcp_coder/services/issue_timeline/timeline.py` — docstring only: the `jenkins_note`
  attribute of `IssueTimeline` reads "Which builds were searched and which were not loaded; set
  when the Jenkins part loaded." (matches `data-model.md` §4.13); the field itself is unchanged
- `tests/services/issue_timeline/test_load.py`
- `docs/hub/data-inventory/jenkins.md` (`issue_builds` row)
- `docs/hub/data-model.md` (§4.13)
- `docs/hub/requirements.md` (R-52)

## WHAT

```python
BUILDS_SEARCHED = 100        # page 1, unchanged
BUILDS_CAP_HISTORY = 1000    # newest builds searched at most

def _issue_start(changes: Sequence[StatusChange | StateChange]) -> datetime | None: ...
def _cut_off(page: Sequence[BuildInfo], size: int, start: datetime) -> bool: ...
def _older_builds(
    client: JenkinsClient, job: str, page1: Sequence[BuildInfo], start: datetime
) -> tuple[list[BuildInfo], str]: ...           # (new builds, note suffix)
def _jenkins_part(
    repo_name: str, job: str | None, number: int, start: datetime | None
) -> tuple[list[BuildEntry], str | None, str | None]: ...  # (entries, error, note)
```

`load_timeline` keeps its signature; docstring: "at most one GitHub and two Jenkins requests".
Update the module and `_jenkins_part` docstrings to describe the range.

## HOW

- Imports: `JenkinsClient` from `mcp_coder.jenkins_operations.client` (with
  `create_jenkins_client`), `JenkinsTimeoutError` from `mcp_coder.jenkins_operations.client_base`,
  `BuildInfo` from `mcp_coder.jenkins_operations.models`, `StatusChange` / `StateChange` from
  `.timeline`.
- One `create_jenkins_client()` per load, reused for both requests.
- The second request's broad `except` keeps page 1 (`# pylint: disable=broad-exception-caught`
  with a reason comment, as in the existing parts) and logs one `logger.warning`.

## ALGORITHM

```
_issue_start: first c.at for c in changes if isinstance(c, StatusChange), else None
_cut_off:     len(page) == size and min(b.timestamp for b in page) > start
_older_builds:
    try page2 = client.get_job_builds(job, BUILDS_SEARCHED, BUILDS_CAP_HISTORY)
    except Exception as exc: warn; return [], "; older builds not loaded (Jenkins timed out); rerun"
                                              if JenkinsTimeoutError else f"; older builds not loaded: {exc}"
    seen = {(b.job_path, b.number) for b in page1}; older = page2 builds not in seen
    suffix = f"; builds before {min(page2 ts).astimezone():%Y-%m-%d %H:%M} not loaded"
             if _cut_off(page2, BUILDS_CAP_HISTORY - BUILDS_SEARCHED, start) else ""
_jenkins_part: no job → error; client + page 1 (failure → jenkins_error, as today);
    if start and _cut_off(page1, BUILDS_SEARCHED, start): builds += older, suffix from _older_builds
    note = f"searched the newest {len(builds)} builds of {job}{suffix}"; match as today
load_timeline: changes = changes_from_events(events); pass _issue_start(changes);
    build_timeline(changes, entries, now)
```

## DATA

`IssueTimeline` unchanged. `jenkins_note` is `None` when `jenkins_error` is set, else the note
above. Example: `searched the newest 1000 builds of A/Executor; builds before 2026-12-01 09:14
not loaded`.

## Tests (write first) — `tests/services/issue_timeline/test_load.py`

Fakes:
- `FakeClient` gains `older: list[BuildInfo]`, `older_error: Exception | None`,
  `range_calls: list[tuple[str, int, int]]`, and
  `get_job_builds(self, job_path, start, end)` that records the call, then raises `older_error`
  or returns `older`. Tests assert `range_calls` explicitly (the broad `except` would turn a
  missing call into a note).
- Helper `_page(first_number, count, newest)` → `count` builds of another issue
  (`"repo - #2 - implement"`), numbers descending, each 1 s older than the previous.

Update existing: `NOTE = f"searched the newest {len(BUILDS)} builds of {JOB}"`; drop the
`BUILDS_SEARCHED == 100` assertion, add `BUILDS_CAP_HISTORY == 1000`; assert `range_calls == []`
in `test_load_timeline_both_parts_ok`.

New (issue start = `T0`, the first status event in `EVENTS`):
- `test_load_timeline_loads_older_builds`: page 1 = 100 builds after `T0`; `older` = a short page
  holding page 1's last build again plus `OWN_BUILD` → `range_calls == [(JOB, 100, 1000)]`,
  `factory.calls == 1`, `OWN_BUILD` in the rows once, note
  `searched the newest 101 builds of A/Executor` (duplicate counted once), no cap text.
- `test_load_timeline_one_page` (parametrized, page 1 = 100 builds after `T0` unless noted):
  `issue-start-reached` (page 1's oldest build before `T0`), `github-failed`
  (`github.error`), `github-paused` (`paused_until`), `no-status-events` (events = only a
  `closed` event), `short-page` (99 builds) → `range_calls == []`.
- `test_load_timeline_cap` (parametrized): `older` = 900 builds after `T0` → note ends with
  `; builds before {oldest.astimezone():%Y-%m-%d %H:%M} not loaded`; `older` = 900 builds whose
  oldest is before `T0` → no cap text.
- `test_load_timeline_second_request_fails` (parametrized): page 1 = `_page(…, 98)` plus
  `OWN_BUILD` and `UNNAMED_BUILD`, all 100 builds timestamped after `T0` (so the second request
  is sent); `JenkinsTimeoutError("…timed out")` → note ends with
  `; older builds not loaded (Jenkins timed out); rerun`; `JenkinsError("boom")` → note ends with
  `; older builds not loaded: boom`. Both: `range_calls == [(JOB, 100, 1000)]`,
  `jenkins_error is None`, `_builds_only(timeline) == OWN_ENTRIES` (page-1 builds of the issue
  kept), one warning logged.

## Docs

- `data-inventory/jenkins.md`, `issue_builds` row: source adds
  `get_job_builds(job, 100, 1000)` when page 1 is full and newer than the issue's first status
  change; cost "1 request, 2 when the newest 100 builds don't reach the issue's start"; dialog
  text "searched the newest N builds of <job>" plus the cap / not-loaded notes; last column:
  "builds older than the newest 1000 not listed; one page only when the issue start is unknown".
- `data-model.md` §4.13: a "Build range" sentence (rule, cap, de-duplication, the note texts;
  a failing second request goes into `jenkins_note`, not `jenkins_error`); describe
  `jenkins_note` as "which builds were searched and which were not loaded".
- `requirements.md` R-52: "Builds are searched back to the issue's first status change, at most
  the newest 1000; the dialog says when older builds were not loaded."
