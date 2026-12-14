# Step 7 — Docs: R-52, §4.13, `issue_builds` row, architecture tach bullets

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`) only.
> Docs only; one commit.

## WHERE / WHAT

- `docs/hub/requirements.md`, **R-52**: rewrite as the issue timeline.
  - One row per period: Start | Duration | Phase | Who | Details.
  - The current period's duration is "as of HH:MM" at load time and refreshed by rerun; the clock
    stops at close and restarts on reopen; a change while closed has no duration.
  - Phase comes from the label category; Who is coordinator / bot (with build) / human (actor).
  - Builds are child rows of their `bot_busy` period; a double-click opens the console.
  - Copy as text.
  - Fetched only when the view opens.
- `docs/hub/data-model.md`, **§4.13**: rename to "Issue timeline (`IssueTimeline`, F10)".
  - Name `mcp_coder.services.issue_timeline`, `load_timeline(...)`, `build_timeline(changes,
    builds, now)`.
  - Give `TimelineRow = Period | StateChange | BuildEntry`, the `Period` fields, the
    `IssueTimeline` fields, and the period / role / build-attachment rules in 4–6 sentences.
  - Keep "never part of `HubSnapshot` and never cached".
- `docs/hub/data-inventory/jenkins.md`, **`issue_builds` row**:
  - producer `load_timeline` (`services/issue_timeline/load.py`);
  - matching `parse_build` (`jenkins_operations/executor.py`) plus config section name and issue
    number;
  - displayed as child rows of the `bot_busy` period.
- `docs/hub/architecture.md`, the bullets after "Added by G0":
  - add one bullet: "`tach.toml`: `mcp_coder.services` (application) may depend on
    `mcp_coder.workflow_utils` (`as_rate_limit`); `mcp_coder.hub` lists `mcp_coder.services`
    (issue timeline).";
  - add a package-table row for `services/issue_timeline` (application; issue timeline model,
    fetch and renderers, used by the History dialog and the later CLI).

## HOW

Grep `docs/` for `load_history`, `hub/core/history.py`, `HistoryEntry` and `build_history`. Every
hit is updated, except in historical / changelog documents that describe the past.
