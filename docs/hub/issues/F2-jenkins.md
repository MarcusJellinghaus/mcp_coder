<!--
title: Hub: Jenkins column, mismatch warning, executor footer
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, Jenkins]
step: F2
depends_on: [H1, G5, G1, MW1]
blocks: [F10]
-->

**Blocked by** {{H1}}, {{G5}}, {{G1}} (for `WORKFLOW_MAPPING` outside `cli`), {{MW1}} (`refresh_issue_in_cache`). Part of epic {{EPIC}} (step F2).

## Purpose

Today the Jenkins UI has to stay open to see which build runs for which issue, whether it got an agent and why nothing starts. After this issue the hub shows, per row, the issue's build (`#412 · 23 min`), warns when label and build disagree, shows executors / queue / CPU in the footer, and refreshes an issue as soon as its build finishes. Jenkins is opened only through the console link.

## Scope

All new code plugs into H1's extension points; one registration line each.

- **Fact source** `hub/core/sources/jenkins.py` (`FactSource`, interval 5–10 s, fixed per D-08):
  - One request per poll for running and recent builds of all jobs: G5's multi-job query (today `JenkinsClient.get_recent_builds(limit≤100)`; never above 100, which switches to the slow `allBuilds`).
  - Builds → issues by the build's `LABEL` parameter `<repo> - #<issue> - <step>` (read by G5's query), falling back to the display name `<repo> - #<issue> - <step> - #<build>` (`GROUP_NAME` / `BUILD_NAME` from their G5 home in `jenkins_operations` — never from `jenkins_tools`, whose watch modules reach `argparse`, {{G0}}'s `argparse_free_logic`). `<repo>` is the `[coordinator.repos.<name>]` section, mapped to the row's `IssueKey` through H1's repo registry.
  - Part `JENKINS: PartKey[JenkinsPart]` (fields: [data-model.md](../data-model.md) §4.7): newest build (number, step, status, start, duration, url) plus the newest *finished* build of the current step. The engine keeps the newest build per issue in `RowMemory.last_build`, so the cell does not blank when the build leaves the recent window.
  - Change detection with `changed_builds` (keyed on job + number; moved to `jenkins_operations` by G5).
  - Unnamed running builds (`jenkins_operations.executor.is_unnamed`) are "waiting for an agent", same signal as `find_waiting_build`; their `LABEL` maps them to their row (`#412 · waiting`), from the same listing, no extra request.
- **Console logs**: on a build's transition to finished, download once through G5's console-log cache (job + build number), parse the label line with G5's label-from-log parser (today `command_section` → `scan_log` → `label_change` → `new_label` in `watch_labels.py`). The parsed label goes into the row facts.
- **Build finished → refresh** (R-71): the parsed log label becomes the issue's `RowMemory.pending_label` (data-model §3), which H1's `status` contributor uses instead of the cached `status-*` labels, so the row shows the new status at once. The overlay is cleared when an issue read newer than it arrives (the quick refresh below, or a poll) or a hub label write lands; no `current_status()` timestamp comparison. Then refresh that issue with MW1's `refresh_issue_in_cache` (one call of a few GETs; whichever of F2 / F7 merges first exports it from the `mcp_workspace_github` shim). Not `get_all_cached_issues(additional_issues=[n])`: it skips a cached issue younger than `cache_refresh_minutes`, and its incremental read is skipped within 60 s of the last check, which the every-minute coordinator keeps renewing.
- **Footer segments** (H1 footer extension): executors busy / total and queue length from G5's executor / queue summary (same poll); local CPU from `psutil.cpu_percent(interval=None)` on its own 2–5 s source (`hub/core/sources/cpu.py`). Tooltip says why bot runs don't start: "executor job busy: build #N waiting for an agent", "queue: N", "CPU 95 %".
- **Rule function** (new, `jenkins_operations/label_mismatch.py`, name to settle): pure, plain inputs (status name and category, the step's busy label, the issue's running / queued / newest finished build, log label, `status_seen_since`, `issue_read_at`, `now`); returns `ok` / `waiting(reason)` (Jenkins-side reasons; the hub contributor adds the Launch bot line) / `mismatch(rule, reason)`. Callers resolve category (`labels.json`) and busy label (`WORKFLOW_MAPPING`), since `jenkins_operations` depends on `utils` only. No `argparse`; shared by the hub and Jenkins watch. One grace constant, `GRACE_MINUTES = 3`.
- **Mismatch contributor** `hub/core/assess/jenkins_mismatch.py`: pure; calls the rule function; emits reason lines (R-15) and attention dark red (R-47), or a wait line for `bot_pickup` rows. Reads the resolved status and `RowMemory` from `AssessContext` (H1).
- **Jenkins watch on the same rules**: `jenkins_tools/watch.py` replaces its stuck check (`COORDINATOR_IDLE_MINUTES`, `timeout_result`, `Entry.last_active` as stuck timer) with the rule function; `Entry.last_active` becomes "label first seen". Queued builds come from G5's queue items. M2 / M3 need the step's busy label from `WORKFLOW_MAPPING` (`workflows/coordinator` after G1), which `jenkins_tools` may not import in `tach.toml` today: settle in analysis (tach edge, or the watch passes no busy label and gets M1 only). `RESULT: stuck <label>` then means: M1–M3 fired (reason appended); a waiting `bot_pickup` label no longer ends the watch as stuck (it prints the wait reason; `--idle` applies). Update that meaning in the `watch.py` docstring, `.claude/skills/jenkins_watch/SKILL.md` (RESULT table), `.claude/skills/epic_run/watch_list_mode.md` and the affected `tests/jenkins_tools/` cases.
- **Column spec** `hub/core/columns/jenkins.py` (pure, H1's `ColumnSpec`): cell `#412 · 23 min` while running, `#412 · waiting` before an agent, `#411 ✗ failure` / `#411 ✓` for the newest finished build; colour from result; tooltip with step, start, duration, result, parsed label; double-click → `open_console`.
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

## Acceptance criteria

- [ ] One Jenkins request per poll, regardless of the number of repos and issues.
- [ ] A running build shows `#N · <min> min`; an unnamed one shows `waiting`; double-click opens its console.
- [ ] A finished build's log is downloaded once; a hub restart reuses the cached file.
- [ ] Within one poll of a build finishing, the row shows the label from its log, and the issue is re-read once through `refresh_issue_in_cache`.
- [ ] M1–M3 each make the contributor emit `Attention.DARK_RED` with a reason line (the row tint comes with F3); a `bot_pickup` row without a build gets a wait line and no attention; table-driven tests of the rule function cover each rule, the 3 min grace, a busy label present at hub start, a queued build, and Jenkins unreachable (nothing fires).
- [ ] Jenkins watch uses the same rule function: no `COORDINATOR_IDLE_MINUTES` left; `RESULT: stuck` documented with the new meaning in `watch.py` and both skills; `tests/jenkins_tools/` updated.
- [ ] Jenkins column text / colour / tooltip / sort key tested as pure functions; one `hub_ui_integration` test: the column and `open_console` in the context menu on a scripted snapshot (H1 fixtures).
- [ ] Footer shows executors busy / total, queue length and CPU; tooltip names a waiting build.
- [ ] Jenkins down: cells grey, footer says since when, UI stays responsive.
- [ ] `hub.core` parts tested without a display; no Qt import outside `hub.ui`.

## Decisions

- D-05 (decided): the rules above; one rule function shared with Jenkins watch.
- D-08: Jenkins interval fixed in code. D-16: polling, no webhooks.

## Dependencies / references

- Read first: docs/hub/requirements.md (Jenkins, Refresh), docs/hub/architecture.md (§3 Extension points, §4 Pollers and refresh).
- Code: `jenkins_operations/{client,builds,executor,models}.py`, `jenkins_tools/watch.py` (`COORDINATOR_IDLE_MINUTES`, stuck check `:485-509`), `jenkins_tools/watch_labels.py` (`current_status`, `decide`, `timeout_result`, log parser), `changed_builds` and `GROUP_NAME` in their G5 home (`jenkins_operations`), `cli/commands/coordinator/workflow_constants.py` (`WORKFLOW_MAPPING`; the hub can't import `cli`, so M1–M3 need it in `workflows/coordinator`, where G1 moves it).
- Epic {{EPIC}}; depends on {{H1}}, {{G5}}, {{G1}}, {{MW1}}; blocks {{F10}}.
