# Hub — open decisions

Status: draft. Each item has a recommendation; once decided, it moves to **Decided** with the reason, and the rejected options stay listed.

## Open

| ID | Question | Options | Recommended |
|---|---|---|---|
| D-01 | Bot work without the hub open | (a) keep `mcp-coder coordinator run` as the headless path; (b) `mcp-coder hub --headless`; (c) bot work only while the hub runs | (a) in Phase 1, maybe (b) in Phase 2. Same engine underneath; a dispatch lock file stops double dispatch. |
| D-02 | Scope of the first usable release | (a) read-only hub; (b) read-only + Launch interactive, so the `.bat` loop can go | (a) first, then (b) as the next step. |
| D-03 | Columns | Issue, Title, Repo, Status, Jenkins, PR, Next Action; Folder / Git / VS Code in tooltip and detail view | As listed. |
| D-04 | Filters vs. work groups: members hidden by a filter | (a) hide them; (b) show greyed | (b): the chain stays readable. |
| D-05 | Which label / Jenkins combinations count as a mismatch | e.g. `bot_busy` label with no running build for > N min; build running but label already moved on; build finished with a label it didn't set | Start with these three; extend from real cases. |
| D-06 | Where to configure IDE and assistant per session | global / per repo / per status | Global now, per repo later. |
| D-07 | Notifications when a row turns red or dark red | none / desktop toast / tray icon | Later; tray icon with a count is the least noisy. |
| D-08 | Refresh intervals | fixed defaults / configurable | Defaults in code; `cache_refresh_minutes` stays configurable; Jenkins interval fixed. |
| D-09 | Pre-discussed status (between 01 and 02): name, number, setter | e.g. `status-01b:pre-discussed`; a sibling of `/issue_approve` | Defer until work groups exist. |
| D-10 | Packaging | `mcp-coder[hub]` extra / always installed | Extra. |
| D-11 | Favourites for never-closed issues | label / config list / none | Defer; only if it stays small. |
| D-12 | Priority levels | global only / per repo / per work group | Global rules (R-23) first. |
| D-13 | Blocking source of truth | native links only / native + `blocked` label | Native links only, one list. The `blocked` label stays an ignore label for non-issue blockers (a secret, a manual step) until Phase 2. **Confirm.** |
| D-14 | Hub settings storage | `QSettings` / `hub.json` in user app data | `hub.json`: the engine reads the toggles too. |
| D-15 | What Phase 2 removes | `coordinator vscodeclaude` (+ `status`), `.bat` loop, scheduled `coordinator run`, `Overview` label | All but `coordinator run`, which depends on D-01. |
| D-16 | Jenkins updates | polling / Notification plugin webhooks | Polling; webhooks need a plugin, per-job config and a listening port. |
| D-17 | Edge data source in mcp-workspace | one GraphQL query per repo / REST per issue | GraphQL, if the dependency fields exist (verify). |
| D-18 | Engine concurrency model | threads + callback / asyncio / Qt threads | Threads + callback: works for Qt and Textual, matches the blocking library calls. |

## Decided

| ID | Topic | Decision | Why |
|---|---|---|---|
| D-90 | UI toolkit | PySide6 now; core stays UI-free so Textual remains possible | LGPL licence; one engine for all front-ends. |
| D-91 | First step | Move the coordinator and vscodeclaude orchestration out of `cli` | The hub can't import `cli`; prerequisite for sharing. |
| D-92 | Epic label | Add `Epic` now, remove `Overview` in Phase 2 | Usual term; matches "Epic Runner". |
| D-93 | Phase 2 | May remove the vscodeclaude and coordinator CLI commands | The hub replaces them. |
| D-94 | Reuse | Existing logic is called, not rewritten | Rules already tested in production. |
| D-95 | Logs | Hub log file plus a simple log view | From #772; needed to trust a background tool. |
