# Summary — #1834 feat(hub): issue timeline loads builds back to the issue's start (cap 1000)

## Goal

The History dialog searches only the newest 100 executor-job builds (~1 day). After this change it
loads builds back to the issue's first status change, up to 1000 builds (~2 weeks), in at most two
Jenkins requests, and says in `jenkins_note` what was searched and what was not loaded.

## Behaviour

1. Page 1 is `get_builds_overview([job], BUILDS_SEARCHED)` (`builds{0,100}`), unchanged.
2. Issue start = `at` of the first `StatusChange` in `changes_from_events(events)`; `None` when the
   GitHub part failed, was paused, or has no status changes.
3. A second request `get_job_builds(job, 100, 1000)` (`allBuilds{100,1000}`) is sent only when
   start is known **and** page 1 is full (100 builds) **and** its oldest build started after start.
4. Page-2 builds already on page 1 (same `(job_path, number)`) are dropped; page 1's copy wins.
5. Matching to the issue is unchanged (`parse_build`, section name + issue number), on the merged
   unfiltered list.
6. `jenkins_note` (no new field):
   - always: `searched the newest {n} builds of {job}` — `n` = distinct builds searched;
   - cap cut the range (page 2 full, 900 builds, and its oldest still after start):
     `; builds before {YYYY-MM-DD HH:MM local} not loaded` (time of the oldest loaded build);
   - second request timed out: `; older builds not loaded (Jenkins timed out); rerun`;
   - second request failed otherwise: `; older builds not loaded: {error}`.
   A failing second request never sets `jenkins_error`, so page 1 stays shown.
7. The History action runs on the long-running pool (`long_running=True`).

`_cut_off(page, size, start)` — "page is full and its oldest build is after start" — is the single
rule for both "send the second request" and "the cap cut the range".

## Architectural / design changes

- **`jenkins_operations`** gains `JenkinsTimeoutError(JenkinsError)`. `_wrap_jenkins_error` returns it
  when python-jenkins raised `TimeoutException`, so every client method reports timeouts as this
  subclass; existing `except JenkinsError` callers are unaffected. `services` can now detect a
  timeout without importing `jenkins` / `requests` and without matching message text.
- **`JenkinsClient.get_job_builds(job_path, start, end)`**: one job's builds by index range via
  `allBuilds`, parameters included (so `label` is set and `parse_build` can match unnamed / waiting
  builds). `get_builds_overview` / `get_recent_builds` / `build_tree_query` stay untouched.
- **`services/issue_timeline/load.py`**: `load_timeline` computes the changes once and passes the
  issue start to `_jenkins_part`, which now also returns the note. One client is reused for both
  requests (python-jenkins sends a crumb GET per fresh client).
- **Request budget**: at most one GitHub and two Jenkins API calls per History open (overrides
  #1833's "one Jenkins call").
- **Threading**: History moves from the `hub-action` pool to the long-running pool, so a slow cold
  `allBuilds` request does not block normal row actions.
- No change to `IssueTimeline`'s fields, `render.py`, or the hub UI. Only the `jenkins_note`
  attribute docstring in `timeline.py` changes: "Which builds were searched and which were not
  loaded" (matches `data-model.md` §4.13).

## Files

Modified (no new source modules, no new folders):

| File | Change |
|------|--------|
| `src/mcp_coder/jenkins_operations/client_base.py` | `JenkinsTimeoutError`; `_wrap_jenkins_error` returns it for `TimeoutException` |
| `src/mcp_coder/jenkins_operations/builds.py` | public `PARAMETER_BUILD_FIELDS` constant |
| `src/mcp_coder/jenkins_operations/client.py` | `JenkinsClient.get_job_builds` |
| `src/mcp_coder/services/issue_timeline/load.py` | issue start, second request, de-duplication, cut-off, note |
| `src/mcp_coder/services/issue_timeline/timeline.py` | `IssueTimeline.jenkins_note` docstring only |
| `src/mcp_coder/hub/core/actions/issue_history.py` | `long_running=True` |
| `tests/jenkins_operations/test_client_builds.py` | timeout → `JenkinsTimeoutError` |
| `tests/jenkins_operations/test_client_overview.py` | `TestGetJobBuilds` |
| `tests/services/issue_timeline/test_load.py` | fake `get_job_builds`; new cases; note text |
| `tests/hub/core/actions/test_issue_history.py` | assert `long_running` |
| `docs/hub/data-inventory/jenkins.md` | `issue_builds` row |
| `docs/hub/data-model.md` | §4.13 build range and note |
| `docs/hub/requirements.md` | R-52 build range sentence |

## Steps

1. `JenkinsTimeoutError` — [step_1.md](./step_1.md)
2. `JenkinsClient.get_job_builds` — [step_2.md](./step_2.md)
3. Timeline loads older builds, note, docs — [step_3.md](./step_3.md)
4. History action on the long-running pool — [step_4.md](./step_4.md)
