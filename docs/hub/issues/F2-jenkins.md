<!--
title: Hub: Jenkins column, mismatch warning, executor footer
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, Jenkins]
step: F2
depends_on: [H1a, G5, G1, MW1]
blocks: [F10, F15]
-->

**Blocked by** {{H1a}}, {{G5}}, {{G1}} (for `WORKFLOW_MAPPING` outside `cli`), {{MW1}} (`refresh_issue_in_cache`). Part of epic {{EPIC}} (step F2).

## Purpose

Today the Jenkins UI has to stay open to see which build runs for which issue, whether it got an agent and why nothing starts. After this issue the hub shows, per row, the issue's build (`#412 · 23 min`), warns when label and build disagree, shows executors / queue / CPU in the footer, and refreshes an issue as soon as its build finishes. Jenkins is opened only through the console link.

## Scope

All new code plugs into H1a's extension points; one registration line each.

- **Fact source** `hub/core/sources/jenkins.py` (`FactSource`, interval 5–10 s, fixed per D-08):
  - One request per poll for running and recent builds of all jobs: G5's multi-job query (today `JenkinsClient.get_recent_builds(limit≤100)`; never above 100, which switches to the slow `allBuilds`).
  - Builds → issues by the build's `LABEL` parameter (read by G5's query), falling back to the display name, both through G5's build-name parser in `jenkins_operations` (never from `jenkins_tools`, whose watch modules reach `argparse`). `<repo>` is the `[coordinator.repos.<name>]` section, mapped to the row's `IssueKey` through H1a's repo registry.
  - Part `JENKINS: PartKey[JenkinsPart]` (fields: [data-model.md](../data-model.md) §4.7): newest build (number, step, status, start, duration, url) plus the newest *finished* build of the current step. The engine keeps the newest build per issue in `RowMemory.last_build`, so the cell does not blank when the build leaves the recent window.
  - Change detection with `changed_builds` (keyed on job + number; moved to `jenkins_operations` by G5).
  - Unnamed running builds (`jenkins_operations.executor.is_unnamed`) are "waiting for an agent", same signal as `find_waiting_build`; their `LABEL` maps them to their row (`#412 · waiting`), from the same listing, no extra request.
- **Console logs**: on a build's transition to finished, download once through G5's console-log cache and read the new label with G5's `log_label`. The parsed label goes into the row facts.
- **Build finished → refresh** (R-71): the parsed log label becomes the issue's `RowMemory.pending_label` (data-model §3), which H1a's `status` contributor uses instead of the cached `status-*` labels, so the row shows the new status at once. Log label vs. cached labels: reuse Jenkins watch's `current_status(log_label, build_end, read)` (moved to `jenkins_operations` by G5): the issue read wins once its `updated_at` is newer than the build end; a hub label write also clears the overlay. Then refresh that issue with MW1's `refresh_issue_in_cache` (whichever of F2 / F7 merges first exports it from the `mcp_workspace_github` shim); not `get_all_cached_issues(additional_issues=[n])`, which skips a cached issue younger than `cache_refresh_minutes`.
- **Footer segments** (H1a footer extension): executors busy / total and queue length from G5's executor / queue summary (same poll); local CPU from `psutil.cpu_percent(interval=None)` on its own 2–5 s source (`hub/core/sources/cpu.py`). Tooltip says why bot runs don't start: "executor job busy: build #N waiting for an agent", "queue: N", "CPU 95 %".
- **Rule function** (new, `jenkins_operations/label_mismatch.py`, name to settle): pure, plain inputs (status name and category, the step's busy label, the issue's running / queued / newest finished build, log label, `status_seen_since`, `issue_read_at`, `now`); returns `ok` / `waiting(reason)` (Jenkins-side reasons; the hub contributor adds the Launch bot line) / `mismatch(rule, reason)`. Callers resolve category (`labels.json`) and busy label (`WORKFLOW_MAPPING`), since `jenkins_operations` depends on `utils` only. No `argparse`; written for the hub, reusable by Jenkins watch ({{F15}} switches the watch to it). One grace constant, `GRACE_MINUTES = 3`.
- **Mismatch contributor** `hub/core/assess/jenkins_mismatch.py`: pure; calls the rule function; emits reason lines (R-15) and attention dark red (R-47), or a wait line for `bot_pickup` rows. Reads the resolved status and `RowMemory` from `AssessContext` (H1a).
- **Column spec** `hub/core/columns/jenkins.py` (pure, H1a's `ColumnSpec`): cell `#412 · 23 min` while running, `#412 · waiting` before an agent, `#411 ✗ failure` / `#411 ✓` for the newest finished build; colour from result; tooltip with step, start, duration, result, parsed label; double-click → `open_console`.
- **Action** `hub/core/actions/open_console.py`: opens `<build url>console` in the browser; applies when the row has a build.
- Source failure: Jenkins cells greyed, footer "Jenkins unreachable since HH:MM" (N-01); no retry storm (next interval).

### Mismatch rules (D-05, decided)

Only what Jenkins shows; no label age, no `stale_timeout_minutes` (that stays `gh-tool define-labels` validation only). Data-driven from `labels.json` categories and `WORKFLOW_MAPPING` (`dispatch label → workflow → next_label`), so a step's busy label is `next_label` of the entry whose `workflow` equals the build's step (`implement` → `status-06:implementing`, `fix-ci` → `status-82:fixing-ci`, …). "Running" includes a build waiting for an agent; "queued" is a queue item whose `LABEL` names the issue (G5).

| # | Condition | Grace | Result |
|---|---|---|---|
| — | Label `bot_busy`, a running or queued build of the issue | — | normal |
| M1 | Label `bot_busy`, no running or queued build of the issue; if a build of the step finished, an issue read newer than its end arrived (quick refresh or poll) | `GRACE_MINUTES` (3) after `RowMemory.status_first_seen_at`, the time the hub first saw the label; hub start for labels present at start, so no false dark red at start-up. Covers queue / quiet period and short Jenkins hiccups | dark red "no build running, label is stuck" (+ "last implement build #411 ended failure 14:02" when known). Crash case: machine restarted, label still `implementing`, no job |
| M2 | Build running, but the resolved status is not the step's busy label (moved on, or a `bot_pickup` label left by a rate-limited dispatch write) | same 3 min after `status_first_seen_at` (the label moves shortly before the build ends) | dark red "build #412 implement still running, label already status-07" |
| M3 | Build of the step finished (any result), an issue read newer than its end arrived, and the label is one the build could not have set: still the step's busy or dispatch label | — | dark red "build #411 ended failure, label still status-06" |
| W | Label `bot_pickup`, nothing running or queued | — | never red; why line names what is knowable: executors busy / queue length (G5 executor summary, same poll); Launch bot off (`hub.json` `launch.bot` / `repos.<name>.bot`, or `--no-launch`). Not knowable: whether the scheduled coordinator job runs (its job path is not in config; with Launch bot off the line says "dispatch only by the scheduled job"), and the dispatcher's skip reasons (`_log_skipped_issues`, log only) |

Jenkins unreachable → no rule fires, cells grey (N-01). M1 is "stuck bot label" in R-47. Extend from real cases (e.g. a per-step list of labels a build may set for M3); every rule is one table-driven test.

## Requirements covered

- R-30 Jenkins column with number and running time; double-click opens the console.
- R-31 Label / Jenkins mismatch warning (rules above).
- R-32 Footer: executors, queue, CPU; explains why bot runs don't start.
- R-33 Jenkins-watch logic and its console-log cache; finished logs downloaded once.
- R-74 One request for all running and recent builds, every few seconds.
- R-71 Quick refresh when the issue's build finishes.

## Out of scope

- Issue history with builds (F10).
- Double-click refresh of the Status cell (F7).
- Attention colours other than the mismatch level (F3).
- Starting builds (F4).
- Switching Jenkins watch's stuck check to the rule function (F15).

## Acceptance criteria

- [ ] Per poll, one Jenkins request for all running and recent builds plus G5's executor / queue requests, regardless of the number of repos and issues.
- [ ] A running build shows `#N · <min> min`; an unnamed one shows `waiting`; double-click opens its console.
- [ ] A finished build's log is downloaded once; a hub restart reuses the cached file.
- [ ] Within one poll of a build finishing, the row shows the label from its log, and the issue is re-read once through `refresh_issue_in_cache`.
- [ ] M1–M3 each make the contributor emit `Attention.DARK_RED` with a reason line (H1b renders it as the row tint); a `bot_pickup` row without a build gets a wait line and no attention; table-driven tests of the rule function cover each rule, the 3 min grace, a busy label present at hub start, a queued build, and Jenkins unreachable (nothing fires).
- [ ] Jenkins watch behaviour unchanged (its switch to the rule function is {{F15}}).
- [ ] Jenkins column text / colour / tooltip / sort key tested as pure functions; one `hub_ui_integration` test: the column and `open_console` in the context menu on a scripted snapshot (H1b fixtures).
- [ ] Footer shows executors busy / total, queue length and CPU; tooltip names a waiting build.
- [ ] Jenkins down: cells grey, footer says since when, UI stays responsive.
- [ ] `hub.core` parts tested without a display; no Qt import outside `hub.ui`.

## Decisions

- D-05 (decided): the rules above; one rule function, which Jenkins watch adopts in {{F15}}.
- D-08: Jenkins interval fixed in code. D-16: polling, no webhooks.

## Dependencies / references

- Read first: docs/hub/requirements.md (Jenkins, Refresh), docs/hub/architecture.md (§3 Extension points, §4 Pollers and refresh).
- Code: `jenkins_operations/{client,builds,executor,models}.py`; in their G5 home (`jenkins_operations`): `log_label`, `current_status`, `build_end`, `changed_builds`, the build-name parser; `WORKFLOW_MAPPING` in `workflows/coordinator` (G1; the hub can't import `cli`).
- Epic {{EPIC}}; depends on {{H1a}}, {{G5}}, {{G1}}, {{MW1}}; its `hub_ui_integration` test uses {{H1b}}'s fixtures; blocks {{F10}}, {{F15}}.
