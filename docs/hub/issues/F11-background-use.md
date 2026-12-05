<!--
title: Hub: tray icon, notifications on red rows, favourites
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement]
step: F11
depends_on: [F3, H1b]
blocks: []
-->

**Blocked by** {{F3}}, {{H1b}} (tray, CLI flag). Part of epic {{EPIC}} (step F11).

## Purpose

The hub should run minimised all day and call me only when something needs me. After this issue it sits in the tray with a count of rows that need me, pops a desktop notification when a row turns red or dark red, and always lists a few favourite issues (never-closed lists such as per-repo structure-update issues).

## Scope

- **Notifications in the core** (N-03): `hub/core/notify.py` compares each new snapshot's attention per issue with the previous one and emits `Notification(issue, level, reason)` for transitions into red or dark red (F3's attention levels). One notification per transition; no burst at start-up (one summary line instead). Delivered through the engine callback next to the snapshot.
- **Tray** in `hub.ui`, registered in H1b's `UI_EXTENSIONS` (one line; no edit to `main_window.py`): `QSystemTrayIcon` with the count of red + dark-red rows (icon badge or tooltip), menu Show / Quit, click restores the window. `showMessage` for notifications; clicking one focuses that row. Closing the window minimises to tray (setting in `hub.json`, F11's own key). If `QSystemTrayIcon.isSystemTrayAvailable()` is false: no tray, close quits, notifications only in the log (N-06).
- **`mcp-coder hub --minimized`** (D-26): start in the tray, window hidden, for this run only (not saved). Adds the flag to H1b's `add_hub_parser` and `minimized: bool` to H1a's `HubOptions`; `execute_hub` only copies it (D-24), `hub.ui.run_hub` honours it. Without a system tray the hub starts normally (window shown) and logs one line.
- **Favourites** (D-11): issues carrying the favourite label are always listed, in every view mode, regardless of status, assignee, Show filters or holds, in a "Favourites" group at the top. Column filters (F8) still hide them; the view mode's highlight may grey them like any context row (D-04). They are never acted on because of the label: no session, no dispatch, unless they are eligible on their own.
  - Row selector `hub/core/rows/favourites.py` (H1a's `ROW_SELECTORS`, one line, every scope): picks open issues with the label from H1a's context facts; context rows unless `active` also picks them. The same module registers a contributor that sets H1a's `PINNED: CellKey[bool]` (declared in `hub/core/model.py`, data-model §3) for rows with the label. H1a already lets `PINNED` rows past the Show filters and lifts them into a top "Favourites" group after whichever grouper runs (F5's included), so F11 touches neither the filter stage nor the grouper.
  - Label source: entry in `labels.json` (recommended: a flagged entry, so `gh-tool define-labels` creates it in every repo, colour and description from data like `ignore_labels`), or a label name in `hub.json`. Settle in analysis; `labels.json` is also touched by G4, S1 and F3.
  - Data from the issue cache (labels are already in `IssueData`); a favourite that is not in the open-issue cache is not fetched separately.
- Log line per notification (issue, level, reason).

## Requirements covered

- R-100 Favourites marked by a label, always listed; kept small.
- R-105 Tray icon and desktop notification when a row turns red or dark red.

## Out of scope

- Attention levels and their rules: F3 (and F2 for mismatch).
- Autostart at login (architecture §7: out of scope for Phase 1).
- Sound, e-mail or chat notifications.

## Acceptance criteria

- [ ] Tray icon shows the number of red + dark-red rows and updates with each snapshot.
- [ ] A row turning red or dark red gives exactly one desktop notification; a row staying red gives none; start-up gives at most one summary.
- [ ] Clicking a notification or the tray icon brings the window to the front (focused on the row for a notification).
- [ ] Close-to-tray works and is remembered; without a system tray the hub behaves as before.
- [ ] `mcp-coder hub --minimized` starts with only the tray icon visible and the engine running; without a system tray it opens the window as usual. `hub.json` is not changed by the flag.
- [ ] Issues with the favourite label are listed in a Favourites group even at status 01, unassigned or held, and get no session or bot run from the label.
- [ ] `notify.py` unit tests: transitions in, out, unchanged, start-up, removed rows.
- [ ] One `hub_ui_integration` test: the tray extension installs (or is skipped without a system tray) and its count follows a scripted snapshot sequence (H1b fixtures).

## Decisions

- D-07 decided: tray icon and desktop notification on red / dark red.
- D-26 decided: `--minimized` is a per-run flag; D-24: `execute_hub` stays one call.
- D-11 decided: favourites by a label, kept small. Open here: label name and where it is defined (see Scope).
- Count includes dark red and red only (recommended), or also "waiting on me" human rows. Settle in analysis.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-100, R-105, R-45..R-47), `docs/hub/architecture.md` (§3 core model, §4 Threads, §5 Persistence), `docs/hub/open-decisions.md` (D-07, D-11).
- Code: `src/mcp_coder/config/labels.json`, `src/mcp_coder/config/label_config.py`.
- Epic {{EPIC}}; depends on {{F3}} (attention colours), {{H1b}} (`UI_EXTENSIONS`, `add_hub_parser`).
