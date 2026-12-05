<!--
title: Hub: issue history view (status changes and Jenkins builds)
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, Jenkins]
step: F10
depends_on: [F2, MW3, H1b]
blocks: []
-->

**Blocked by** {{F2}}, {{MW3}}, {{H1b}} (window, context menu, UI fixtures). Part of epic {{EPIC}} (step F10).

## Purpose

"What happened to this issue?" today means reading the GitHub timeline and searching Jenkins for its builds. After this issue the row's **History** action opens one timeline: every status change and every bot build, with a console link per build.

## Scope

- **Action** "History" in H1a's action registry (H1b's context menu); opens a detail view in `hub.ui`. Data is fetched only when the view opens (R-52), on a worker thread; the view shows "loading…" and greys a part whose source failed (N-01).
- **Pure core** `hub/core/history.py`: `build_history(label_events, builds) -> list[HistoryEntry]`, sorted by time; `HistoryEntry` as in [data-model.md](../data-model.md) §4.13. History lives only in the view: never in `HubSnapshot`, `RowMemory` or a cache.
  - Status changes: keep only `status-*` labels; pair the `unlabeled` and `labeled` events of one transition (same time ± a few seconds) into `from → to`, with actor.
  - Builds: step, build number, start, duration, result, console URL.
  - Table-driven tests, no network.
- **GitHub source**: MW3 (W-5). mcp-workspace `IssueManager.get_issue_events(n, event_types=[labeled, unlabeled])` returns `EventData` (`event`, `label`, `created_at`, `actor`); MW3 adds the `event_types` argument and `per_page` 100 (no separate timeline function). One call per view open: the issue GET of the transfer guard plus the event pages, usually two requests.
- **Jenkins source**: the per-issue listing behind `tools/jenkins_watch.sh --list --issue N` (`jenkins_tools/watch_cli.py`): `JenkinsClient.get_recent_builds(limit, path=<executor job>, name_pattern=issue_pattern(issue, repo))`, with `issue_pattern` (moved to `jenkins_operations` by G5; the hub must not import `jenkins_tools.watch_*`, which reach `argparse`) matching display names `<repo> - #<issue> - <step> - #<build>`. Step comes from the display name. Use the G5 / F2 client and job path (`executor_job_path` of the repo's `[coordinator.repos.*]` section).
  - Limit: with a name pattern, `get_recent_builds` scans up to `max(limit, 100)` builds per job; above 100 it switches to `allBuilds` (slow). The view states "builds of the last N" when the window is exhausted.
- Console link opens in the browser; a finished build's cached console log (G5) is reused if present.

## Requirements covered

- R-52 Issue history: timeline of status changes (time, from → to) and Jenkins builds (step, number, start, duration, result, console link); GitHub timeline fetched only when the view opens.

## Out of scope

- Jenkins column and live build polling: F2.
- Comments, PR events, assignment history: GitHub.
- Label timeline API in mcp-workspace: MW3.

## Acceptance criteria

- [ ] History is in every row's context menu and opens a non-blocking detail view.
- [ ] Status changes show time, from → to and actor; non-status labels are left out.
- [ ] Builds show step, number, start, duration, result and a working console link; running builds show "running".
- [ ] One `get_issue_events` call (issue GET plus event pages) and one Jenkins request per open; nothing is fetched while the view is closed.
- [ ] A failing source greys its part with the error; the other part still shows.
- [ ] `build_history` unit tests: pairing, issue with no builds, builds without label events, ordering.
- [ ] One `hub_ui_integration` test: the History action opens the detail view with scripted history data (H1b fixtures).

## Decisions

- Interleave builds and status changes in one list (recommended, one timeline) or two tabs. Settle in analysis.
- Builds of other jobs for the issue (e.g. fix-ci on a different job path): include only the executor job unless analysis finds others in use.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-52), `docs/hub/architecture.md` (§3 Extension points: action registry), `docs/hub/mcp-workspace-improvements.md` (W-5).
- Code: `src/mcp_coder/jenkins_tools/watch_cli.py` (`--list`, reference only), `issue_pattern` and `list_line` in their G5 home (`jenkins_operations`), `jenkins_operations/client.py` (`get_recent_builds`), `jenkins_operations/models.py` (`BuildInfo`); mcp-workspace `github_operations/issues/events_mixin.py`.
- Epic {{EPIC}}; depends on {{F2}} (Jenkins client in the hub), {{MW3}} (label events), {{H1b}} (window, context menu, UI fixtures).
