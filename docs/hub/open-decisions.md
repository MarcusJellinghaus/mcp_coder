# Hub — open decisions

Status: draft. Each open item has a recommendation; once decided, it moves to **Decided** with the reason and the rejected options.

## Open

Each is settled during the analysis of the step that needs it.

| ID | Question | Options | Recommended |
|---|---|---|---|
| D-04 | Filters vs. work groups: members hidden by a filter | (a) hide them; (b) show greyed | (b): the chain stays readable. |
| D-05 | Which label / Jenkins combinations count as a mismatch | e.g. `bot_busy` label with no running build for > N min; build running but label already moved on; build finished with a label it didn't set | Start with these three; extend from real cases. |
| D-09 | Pre-discussed status (R-106): name, number, and how `/approve` avoids promoting 01 to it | Promotion goes to the next label in `labels.json` (`build_promotions()`), so a label right after `status-01` breaks `/approve`. (a) non-promotable label placed elsewhere in the list; (b) a `promotes_to` field on label entries | Settled in S1. Name e.g. `status-01b:pre-discussed`; (b) if the list order matters elsewhere, else (a). |
| D-12 | Priority levels | global only / per repo / per work group | Global rules (R-23) first. Settled in F5. |
| D-19 | Local folder per repo for Verify (R-103) and sessions without an issue (R-104) | Config has only `repo_url` per repo; `verify` needs a local folder, and session setup always expects an issue. (a) new per-repo config key for a standard folder; (b) a folder under `workspace_base` cloned on demand; (c) the session folder naming with a no-issue variant | Settled in F12. |

## Decided

| ID | Topic | Decision | Why (incl. rejected options) |
|---|---|---|---|
| D-01 | Bot work | Phase 1 includes the hub's Launch bot with a dispatch lock. Three modes: hub only; scheduled `mcp-coder coordinator --all` only (hub closed or Launch bot off); both. The coordinator CLI may be removed in Phase 2. | Lets the hub replace the scheduled job without forcing it. Rejected: bot work only in the scheduled job (hub can't replace it); only in the hub (no bot work while the hub is closed). |
| D-02 | First release | One release with all of Phase 1; steps land as separate PRs on `main`. | Rejected: a read-only first release used next to the `.bat` loop. |
| D-03 | Columns | Issue, Title, Repo, Status, Jenkins, PR, Next Action; Folder / Git / VS Code in tooltip and detail view. | Folder, Git and VS Code matter only for interactive sessions. |
| D-06 | IDE and assistant per session | Global setting with a per-repo override (R-107). | Rejected: per status (no use case). |
| D-07 | Notifications | Tray icon and desktop notification when a row turns red or dark red (R-105). | Lets the hub run minimised. Rejected: none. |
| D-08 | Refresh intervals | Defaults in code; `cache_refresh_minutes` stays configurable; Jenkins interval fixed. | Rejected: every interval configurable. |
| D-10 | Packaging | PySide6 in the `mcp-coder[hub]` extra. | Keeps the CLI install light. Rejected: always installed. |
| D-11 | Favourites | Never-closed issues marked by a label (R-100); kept small. | Rejected: a config list (config stays hand-edited). |
| D-13 | Held issues | Held = a label from `ignore_labels` in `labels.json` or an open native "blocked by" link. The hub shows each reason from data. New reasons are a `labels.json` edit plus `gh-tool define-labels`. `blocked` and `wait` stay; no migration. | One data-driven list. Rejected: native links only with `blocked` deprecated; a fixed set of reasons in code. |
| D-14 | Hub settings storage | `hub.json` in the user app data folder. | The engine reads the toggles too. Rejected: `QSettings` (Qt-only). |
| D-15 | Phase 2 | Removals only: `mcp-coder vscodeclaude launch` / `status`, the `.bat` loop, the `Overview` label, possibly the scheduled `mcp-coder coordinator --all` job. | Everything new is in Phase 1. |
| D-16 | Jenkins updates | Polling. | Rejected: Notification plugin webhooks (plugin, per-job config, listening port). |
| D-17 | Link data source in mcp-workspace | REST. Blocked-by lists only for issues with non-zero counts, re-checked on each incremental refresh; the blocking side is derived in the hub by inverting blocked-by; sub-issues listed once per parent (`sub_issues_total > 0`). | mcp-workspace chose REST (#294): PyGithub types REST, not GraphQL. Link changes don't move `updated_at` (mcp-workspace #431). Rejected: one GraphQL query per repo. |
| D-18 | Engine concurrency | Worker threads plus a callback. | Works for Qt and Textual; the library calls block. Rejected: asyncio, Qt threads. |
| D-90 | UI toolkit | PySide6 now; core stays UI-free so Textual remains possible. | LGPL licence; one engine for all front-ends. |
| D-91 | First step | Move the coordinator and vscodeclaude orchestration out of `cli`. | The hub can't import `cli`; prerequisite for sharing. |
| D-92 | Epic label | Add `Epic` now, remove `Overview` in Phase 2. Entries in `labels.json` carry `"epic": true`; the hub finds epics by the flag, and treats any issue with sub-issues as a parent too. | Usual term; matches "Epic Runner". The flag keeps the rename a data change. Rejected: hard-coded label names. |
| D-93 | Phase 2 | May remove the vscodeclaude and coordinator CLI commands. | The hub replaces them. |
| D-94 | Reuse | Existing logic is called, not rewritten. | Rules already tested in production. |
| D-95 | Logs | Hub log file plus a simple log view. | From #772; needed to trust a background tool. |
| D-96 | No "later" bucket | Every requirement is a step in the epic. | One plan covers the whole design. |
| D-97 | Extension points | Sources are read-only; timed jobs with side effects are cycles; a grouping hook and settings contributions exist from H1 on. | Keeps the snapshot a pure read and lets F1, F4, F5, F8 run in parallel. Rejected: launch cycles as sources with side effects; F1 owning the settings dialog. |
| D-21 | Which issues show task counts (R-110) | Every issue with at least one checkbox in its body, in a Tasks column hidden by default (header column chooser). | Free from the cached body; hidden by default keeps the screen calm, since most issues carry acceptance-criteria checkboxes. Rejected: a `tasklist` label flag (label upkeep); count only once a box is ticked (hides fresh chore lists). |
| D-20 | `epic` flag on `Overview` | Both `Epic` and `Overview` carry `"epic": true` (G4 as drafted). An epic-flagged issue without sub-issues is an ordinary issue: no group, no progress ("x of y done" only when `sub_issues_total > 0`). No relabelling migration. | `Overview` also carries non-epic tracking issues (#544, #1363); the sub-issue rule keeps them out of the epic display without retagging. Rejected: flag only `Epic` and retag real epics after G4. |
| D-98 | mcp-workspace step names | `MW1`–`MW3` for steps, `W-1`–`W-5` for items. | Step and item numbers differ (MW1 delivers W-1 and W-3). |
