# Summary — #1833 Issue timeline: periods, roles and durations in a table dialog

## Goal

Replace the hub's event-per-line History (`hub/core/history.py`, `hub/ui/history_dialog.py`, R-52)
with an **issue timeline**: one row per *period* (Start | Duration | Phase | Who | Details), builds as
child rows of the `bot_busy` period they ran in, and a **Copy as text** button. The logic moves out
of `hub/` into a Qt-free, hub-free service, `mcp_coder.services.issue_timeline`, so a later CLI
(#1838) and the other epic parts (#1834–#1837) can use it.

## Architectural / design changes

- **New application-layer service package `mcp_coder.services.issue_timeline`** (3 modules, no
  re-exports in `__init__.py`; consumers import from the submodule):
  - `timeline.py`: pure. Model (frozen dataclasses, aware UTC times), event parsing and the
    unlabeled / labeled pairing (moved unchanged from `hub/core/history.py`), and
    `build_timeline`, which holds the period / phase / role / duration / build-attachment rules.
  - `load.py`: fetching. `load_timeline(...)` takes **plain values** (config section name, repo
    URL, `executor_job_path`, issue number, `paused_until`, `now`), not the hub's `RepoRegistry`.
    It fetches the GitHub part and the Jenkins part (moved from `hub/core/history.py`); each part
    fails on its own and keeps its reason.
  - `render.py`: two renderers over one cell formatter, `row_cells`. `table_rows` gives plain-text
    rows for the hub dialog; `timeline_text` gives the full-detail text for LLM use and Copy as text.
    `notes` builds the note lines (part errors, Jenkins note, "no history") for both the text and
    the dialog.
- **One build matcher.** A new `jenkins_operations.executor.parse_build(build)` parses LABEL, else
  the display name. The hub's `build_issue`, its `jenkins_cell` / `jenkins_mismatch` assessors and
  the timeline all use it. The timeline matches by
  config section name plus issue number (accepted: two sections pointing to the same repo don't
  share builds).
- **Model** (kept small, reusing the existing types):
  - `TimelineRow = Period | StateChange | BuildEntry`:
    - `Period` covers status periods, reopen periods, status changes while closed and one-sided
      removals.
    - `StateChange` is only used for the "closed" row.
    - `BuildEntry` is a build outside every `bot_busy` period.
  - `IssueTimeline(rows, now, github_error, jenkins_error, jenkins_note)` replaces `HistoryPayload`
    and keeps `jenkins_note` (#1834).
- **Rules** (in `build_timeline`):
  - **Periods:**
    - A status change while the issue is open ends the running period and starts the next one.
    - A close ends the running period and is a row of its own.
    - A status change while closed is a period without duration.
    - A reopen is a period, with the last known label, that restarts the clock.
    - A one-sided `unlabeled` ends the running period and is a row without duration.
    - The last running period lasts until the injected `now` (`current=True`; shown "as of HH:MM").
    - At equal times, close / reopen sort before status changes.
  - **Phase:** taken from the label's `category` in `labels.json` (`config.label_config`):
    `bot_pickup` → "waiting for coordinator", `bot_busy` → "bot working", `human_action` →
    "waiting for human", anything else → "—".
  - **Role:** taken from the transition, not from the actor:
    - `bot_pickup → bot_busy` gives coordinator.
    - Any transition out of `bot_busy` gives bot, named by the newest build of the busy period it
      ends (`bot · implement #2935`).
    - Everything else, including reopen, gives human, shown with the actor.
  - **Builds:**
    - A build attaches to a `bot_busy` period whose window `[start − BUILD_START_TOLERANCE, end)`
      contains the build's start. When several periods qualify, the one whose label is
      `BUSY_OF_STEP[step]` wins, then the latest-starting one.
    - A build matching no period is a top-level row.
- **Hub becomes a thin caller:**
  - `hub/core/actions/issue_history.py` resolves the `RepoRef` and calls `load_timeline` with
    `now=utc_now()`. An unconfigured repo now gives a failed `ActionResult`, shown in the status
    bar, so no dialog opens.
  - `hub/core/history.py` is deleted.
  - `hub/ui/history_dialog.py` uses a `QTreeWidget` instead of a `QTextBrowser`. Build children
    open their console on double-click (the URL is in the tooltip), as the Jenkins cell does in the
    main window (R-51). Copy as text puts the text renderer's output on the clipboard.
- **Boundaries:**
  - tach: `services` gains `{ path = "mcp_coder.workflow_utils" }` (for `as_rate_limit`).
  - tach: `hub` lists `{ path = "mcp_coder.services" }` (documentation, same as its other entries).
  - import-linter layers already allow `hub → services → workflow_utils → … → jenkins_operations
    → config`.
  - `services` imports neither `hub` nor PySide6.
- **Unchanged:**
  - Request budget: one GitHub events call and one Jenkins overview call per open, and none
    while paused.
  - No storage, no caching (except the in-process cache of the bundled `labels.json`).
  - Non-status labels are ignored.
  - Times are shown in local time.

## Files

Created:

- `src/mcp_coder/services/issue_timeline/__init__.py`
- `src/mcp_coder/services/issue_timeline/timeline.py`
- `src/mcp_coder/services/issue_timeline/load.py`
- `src/mcp_coder/services/issue_timeline/render.py`
- `tests/services/issue_timeline/__init__.py`
- `tests/services/issue_timeline/test_timeline.py`
- `tests/services/issue_timeline/test_load.py`
- `tests/services/issue_timeline/test_render.py`

Modified:

- `src/mcp_coder/jenkins_operations/executor.py` (`parse_build`)
- `src/mcp_coder/hub/core/sources/jenkins.py` (`build_issue` uses `parse_build`)
- `src/mcp_coder/hub/core/assess/jenkins_cell.py`, `src/mcp_coder/hub/core/assess/jenkins_mismatch.py`
  (use `parse_build`)
- `src/mcp_coder/hub/core/actions/issue_history.py`
- `src/mcp_coder/hub/ui/history_dialog.py`
- `tach.toml`
- `tests/jenkins_operations/test_executor.py`
- `tests/hub/core/actions/test_issue_history.py`
- `tests/hub/ui/test_history_dialog.py`
- `docs/hub/requirements.md` (R-52)
- `docs/hub/data-model.md` (§4.13)
- `docs/hub/data-inventory/jenkins.md` (`issue_builds` row)
- `docs/hub/architecture.md` (tach bullets)

Deleted:

- `src/mcp_coder/hub/core/history.py`
- `tests/hub/core/test_history.py`
- `tests/hub/core/test_history_load.py`

## Steps

1. `parse_build` in `jenkins_operations.executor`; the hub's `build_issue`, `jenkins_cell` and
   `jenkins_mismatch` use it.
2. `services/issue_timeline/timeline.py` part 1: model types, event parsing and pairing.
3. `timeline.py` part 2: `build_timeline` (periods, phase category, roles, durations, builds).
4. `services/issue_timeline/load.py`: `load_timeline` with the GitHub and Jenkins parts; tach entry.
5. `services/issue_timeline/render.py`: `row_cells`, `notes`, `table_rows`, `timeline_text`.
6. Hub switch: action, tree dialog with Copy as text, delete `hub/core/history.py` and its tests.
7. Docs: R-52, §4.13, `issue_builds` row, architecture tach bullets.
