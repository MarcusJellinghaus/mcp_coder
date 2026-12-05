# Hub — implementation plan

Status: draft. Written as the body of the future epic issue (skeleton from the Issue Drafting process). Each step becomes one issue: mcp_coder steps as GitHub sub-issues, mcp-workspace steps (`MW*`) in their repo with a first-line link back. Issues are medium-sized; each leaves something usable. Drafts: [issues/](issues/README.md).

---

**Epic: one hub window replaces vscodeclaude and the coordinator**

Status: not started — design docs under review.

## Purpose

Today active work is spread over `mcp-coder vscodeclaude status` (a one-shot table in a `.bat` loop around `vscodeclaude launch`), the scheduled `mcp-coder coordinator --all` job and the Jenkins UI. After this epic:

1. One window shows every active issue with its status, Jenkins build, PR state and work group, and says what needs me.
2. Interactive sessions and bot runs start from it; the scheduled coordinator job becomes optional.
3. Jenkins and GitHub are opened only to dig into a failure or edit an issue.

Trigger: brainstorm of 2026-12-04; supersedes #772. Design: [requirements.md](requirements.md), [architecture.md](architecture.md), [mcp-workspace-improvements.md](mcp-workspace-improvements.md), [open-decisions.md](open-decisions.md).

## Built for parallel work

- **Wave 0** has no dependencies except G1 → G0: groundwork in mcp_coder, mcp-workspace changes and the analysed-awaiting-blocker status (S1) run side by side. G0 puts the hub's architecture rules in place first, so every hub step is checked from its first commit.
- **H1a** (hub core) is the one bottleneck, and it is Qt-free and small enough to land fast. It defines the extension points (architecture §3): fact sources, row selectors, cycles, row-assessment contributors, column specs, grouping hook, action registry, toolbar / menu registries, settings contributions, footer segments, log handlers. Its usable result is the **real-data probe** (an integration test that prints the snapshot built from the user's own issue cache, `labels.json`, config and sessions file), not a window.
- **G6** (dispatch lock and park-at-01b gate) runs next to H1a: it changes `mcp-coder coordinator` itself, so the scheduled job gets both before the hub exists.
- **Wave 2**: H1b (the window) and the feature steps start together once H1a has merged. Feature steps add their own modules plus one registration line against H1a's Qt-free registries (H1b owns the main window and the Qt-side `DOCKS` / `UI_EXTENSIONS`). Steps without Qt code of their own depend on H1a only; their one `hub_ui_integration` test uses H1b's fixtures and is their last plan step (H1b is expected on `main` by then; if not, the test follows in a small PR right after H1b). Steps with Qt code of their own (F6, F8, F10, F11, F12) depend on H1b.
- Shared files and who touches them:
  - `labels.json`: G4, S1, F3 (`attention` field).
  - `config/label_config.py`, `config/labels_schema.md`: G4, S1 (`promotes_to`, D-09), F3.
  - `pyproject.toml`: H1a (marker `hub_probe_integration`), then H1b (`hub` extra, `pytest-qt`, marker `hub_ui_integration`).
  - `cli/interactive_parsers.py` (`add_hub_parser`): H1b; F11 adds `--minimized`. `hub/core/options.py` (`HubOptions`): H1a; F11 adds `minimized`.
  - `.importlinter`, `tach.toml`: G0; G5 adds `workflow_utils → jenkins_operations` to `tach.toml` (separate hunk; second to merge rebases); H1b adds two `ignore_imports` lines.
  - `mcp_coder/mcp_workspace.py` shim: G6 or H1b, whichever merges first, exports MW2's `file_lock`. `mcp_coder/mcp_workspace_github.py` shim: F2 or F7, whichever merges first, exports `refresh_issue_in_cache`; F14 exports `get_rate_limit_status`.
  - `cli/commands/coordinator/core.py`: G1 moves it to `workflows/coordinator/` while S1 only reads it for tests; S1 targets whichever path is on `main`. G6 then edits the moved `core.py` / `cycle.py`.
  - Hub registration lists: one line per feature step.
  - `hub.json`: each feature owns its own top-level key; the toggle keys `repos` and `launch` are H1a's (D-28), F1 / F4 only register entries.
  - `tests/cli/commands/coordinator/conftest.py`: G1 and G2, each owning its own fixtures (listed in both issues).
- mcp-workspace is installed unpinned from GitHub, so a merged `MW*` step is picked up by the next install; no version bump. MW1 bumps the cache schema: the hub machine and the Jenkins agents update mcp-workspace together.

```mermaid
flowchart LR
    subgraph Wave0["Wave 0 — start now"]
        G0 & G1 & G2 & G3 & G4 & G5 & MW1 & MW2 & MW3 & S1
    end
    G0 --> G1
    subgraph Wave1["Wave 1 — the bottleneck"]
        H1a & G6
    end
    G0 & G2 --> H1a
    G1 & MW2 & S1 --> G6
    subgraph Wave2["Wave 2 — after H1a"]
        H1b & F1 & F2 & F3 & F4 & F5 & F7 & F14
    end
    H1a --> H1b & F1 & F2 & F3 & F4 & F5 & F7 & F14
    MW2 --> H1b
    G1 & G5 & MW1 --> F2
    G3 --> F3
    G6 --> F4
    G4 & MW1 --> F5
    MW1 --> F7
    MW3 --> F14
    subgraph Wave3["Wave 3"]
        F6 & F8 & F9 & F10 & F11 & F12 & F13 & F15
    end
    H1b --> F6 & F8 & F10 & F11 & F12
    F3 --> F9 & F11
    F2 --> F15
    F2 & MW3 --> F10
    F1 & F5 & G6 & S1 --> F13
    subgraph Phase2["Phase 2"]
        P1 & P2 & P3
    end
    F1 & H1b --> P1
    F4 --> P2
    G4 --> P3
    subgraph Phase3["Phase 3"]
        T1
    end
    H1a --> T1
```

## Implementation order

### Wave 0 — start now, in parallel (G1 merges after G0)

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| G0 | — | mcp_coder | — | **Architecture rules from day one.** Empty `hub`, `hub.core`, `hub.ui` packages with role docstrings; `.importlinter`: `cli \| icoder \| hub` layer row, `hub.core` UI-free contract, `PySide6` isolation, `workflows` / `hub` must not import `argparse` (D-25); `tach.toml`: `mcp_coder.hub` module, `workflows → jenkins_operations`, `workflows` / `hub` → `mcp_coder.mcp_workspace` (file lock); architecture docs. |
| G1 | — | mcp_coder | G0 | Coordinator logic moved from `cli/commands/coordinator/` (`core.py`, `commands.py`, `command_templates.py`, `workflow_constants.py`, logic of `issue_stats.py`) to `workflows/coordinator`; `run_dispatch_cycle` takes a repo list and a stop event and returns one record per dispatch (what G6 and F4 need); each `execute_*` left in `cli` is thin (implement pattern, D-24). No behaviour change. |
| G2 | — | mcp_coder | — | vscodeclaude cache building, launch, status and intervention orchestration moved from `cli/commands/coordinator/commands_vscodeclaude.py` into `workflows/vscodeclaude`; `run_launch_cycle` accepts pre-built cached issues and an enabled-repo set and returns per-issue outcomes (what F1 needs); `build_assessments` gets `fetch_missing` and `decision_log_level`, and `display_status_table`'s row rules become `status_rows` (what H1a needs); `execute_*` thin (D-24). No behaviour change. |
| G3 | — | mcp_coder | — | `pr_health`: read-only `assess_pr()` returning a `PrHealth` (conflict, CI, alerts, feedback incl. untrusted, approved, mergeable, branch lookup status, lookup errors incl. a failed CI lookup); `first_hit_only` keeps today's call count for the coordinator; escalation built on it. No behaviour change. |
| G4 | — | mcp_coder | — | `Epic` label with `"epic": true`, also on `Overview` (D-20: epic display only with sub-issues); loader exposes ignore-label metadata (name, colour, description, epic); `gh-tool define-labels` creates it. Usable for new epics at once. |
| G5 | — | mcp_coder | — | `jenkins_operations`: executor / queue summary (with each queue item's `LABEL`), one multi-job query for running and recent builds, a new console-log cache (job + build number), label-from-log parser moved down from `jenkins_tools` with the `LABEL_CHANGE` pattern relocated, build-name helpers (`GROUP_NAME`, `issue_pattern`, `changed_builds`, `list_line`, one build-name parser) and the pure `current_status` / `build_end` moved down so the hub never imports an `argparse`-reaching module. Jenkins watch keeps working on top. |
| MW1 | — | mcp-workspace | — | W-1 links in the issue cache (blocked-by refs, sub-issues of parents; blocking derived in the hub, D-17) and W-3 refresh one issue. `issue_view` and `gh-tool issue-stats` can show the refs. |
| MW2 | — | mcp-workspace | — | W-2 file lock around reload-merge-save of the cache files; the public `file_lock` helper mcp_coder also uses for its dispatch and single-instance locks (D-29). Removes "last writer wins" for today's CLI too. |
| MW3 | — | mcp-workspace | — | W-4 rate-limit budget, W-5 label timeline (mostly a check: `get_issue_events` already returns label events), W-6 PR approval state from the review query that already runs. |
| S1 | — | mcp_coder | — | **Analysed, awaiting blocker** (D-23): label `status-01b:analysed-awaiting-blocker` (`human_action`, `commands: ["/issue_analyse_supervisor"]`); `promotes_to` / `promotes_to_when_blocked` in `labels.json` replace `promotable` (D-09); `/issue_approve`, `/issue_analyse_supervisor` and the `/approve` Action set it instead of 02 when the issue has an open native blocker (ignore labels keep today's meaning); once the last blocker closes, vscodeclaude opens a re-analysis session. Usable in epics before the hub exists. |

### Wave 1 — the bottleneck

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| H1a | — | mcp_coder | G0, G2 | **Hub core (Qt-free).** Core model and typed parts (data-model), `HubOptions`, `hub.json` settings store with the toggle schema (D-28) and the Show entry, every Qt-free extension point (sources, row selectors, view modes, cycles, contributors, column specs, actions, toolbar / menu registries, repo settings, footer, log handlers, grouping hook with `FlatGrouper`, interval policy), engine (threads + callback, D-18) and `build_engine` factory (D-24), `issue_cache` and `sessions` sources, `active` / `all_open` selectors, view modes Active and All (D-04), highlight and filter stages, `status` / `next_action` contributors on G2's `status_rows`, column specs, refresh actions, shared core fixtures. **Usable result: the real-data probe** — an integration test (marker `hub_probe_integration`, not in the fast run) that builds one snapshot from the user's issue cache, `labels.json`, config and sessions file and prints its rows, next actions and why-lines. No window yet. |
| G6 | — | mcp_coder | G1, MW2, S1 | **Coordinator: dispatch lock and park-at-01b gate.** Inside `run_dispatch_cycle`: a dispatch lock (MW2's `file_lock`, `~/.mcp_coder/coordinator_dispatch.lock`, skip with the holder when held) and the D-23 gate that moves a natively blocked `status-02` issue to `status-01b` (targets from `promotes_to_when_blocked`, D-09). Two stated behaviour changes for `mcp-coder coordinator`; the scheduled job is protected before the hub runs it. |

### Wave 2 — after H1a, all in parallel

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| H1b | — | mcp_coder | H1a, MW2 | **Hub window.** `mcp-coder hub` (thin `execute_hub` → `hub.ui.run_hub`, D-24; `--no-launch`, D-26), `hub` extra, window over H1a's engine: one-level tree with incremental updates, delegate-painted inline button, column roles, attention tint, view mode list, toolbar, menus, Qt-side `DOCKS` / `UI_EXTENSIONS`, context menu, repo settings dialog, persistence of sort / widths / geometry, rotating log file, single instance (MW2's `file_lock`), Open config / Run verify, UI fixtures, 10,000-row scale test. Replaces `vscodeclaude status`. |
| F1 | — | mcp_coder | H1a | **Launch interactive.** Launch + cleanup cycle, global toggle and per-repo Launch interactive registered in the settings dialog, read-only `auto_merge`, force-delete folder, open session action (an eligible row starts the session Launch interactive would), sessions footer, one log line per launch, honours `--no-launch`; session launch itself unchanged (D-94). The `.bat` loop can go. |
| F2 | — | mcp_coder | H1a, G1, G5, MW1 | **Jenkins.** Jenkins column (`#412 · 23 min`, console on double-click), mismatch warning (D-05: one pure rule function in `jenkins_operations`; needs `WORKFLOW_MAPPING` from G1), footer (executors, queue, CPU), refresh of an issue when its build finishes (MW1's `refresh_issue_in_cache`). Jenkins no longer needs to be open. |
| F3 | — | mcp_coder | H1a, G3 (MW3 soft, for "approved") | **PRs and attention.** PR column (PR on double-click) with flags and states incl. approved, auto-merge pending, merged, merge failed, "no PR: branch ambiguous"; attention levels yellow / red / dark red from a new `attention` field in `labels.json` plus code rules (D-22); H1b renders them as the row tint. |
| F4 | — | mcp_coder | H1a, G6 | **Launch bot.** Coordinator cycle in the hub (G1's `run_dispatch_cycle` with G6's lock and gate inside), global toggle and per-repo Launch bot registered in the settings dialog, one log line per dispatch / park / skipped cycle, footer with the last run and the lock holder, written labels shown without a GitHub read, honours `--no-launch`. The scheduled job becomes optional. |
| F5 | — | mcp_coder | H1a, G4, MW1 | **Work groups.** Grouper for the tree by epic and blocked-by chain across repos, hold marker with reasons from `ignore_labels` and links, blocked-by / blocking tooltip (blocking derived by inverting blocked-by across repos), epic progress, next in epic, priority sort (D-12), view modes Active groups and Next tasks in groups (Groups scope, next-to-pick highlight from the `LinkIndex`, D-04). |
| F7 | — | mcp_coder | H1a, MW1 | **Row actions.** Issue and Status cell double-click actions, open issue, quick refresh of one issue. |
| F14 | — | mcp_coder | H1a, MW3 | **Rate-limit budget.** Footer segment; GitHub polls stretch when the budget runs low. |

### Wave 3

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| F6 | — | mcp_coder | H1b | **Log view.** Recent lines, level filter, copy, open log file, runtime level change. |
| F8 | — | mcp_coder | H1b | **Column filters.** Excel-like filter per column header. |
| F9 | — | mcp_coder | F3 | **Merge button** on a green, mergeable PR through `run_auto_merge` + `finish_auto_merge` (`workflow_steps/merge.py`), which gain a `repo_url` path without a local checkout or rebase; writes `status-99` to the cache. |
| F10 | — | mcp_coder | F2, MW3, H1b | **Issue history view.** Timeline of status changes and builds. |
| F11 | — | mcp_coder | F3, H1b | **Background use.** Tray icon with a count, desktop notification when a row turns red or dark red, favourites via a label, `mcp-coder hub --minimized` (D-26). |
| F12 | — | mcp_coder | H1b | **Per-repo extras** in the settings dialog: GitHub link, chore issues by a configurable label, Verify, open session without an issue (D-19). |
| F13 | — | mcp_coder | F1, F5, G6, S1 | **Awaiting blocker in the hub.** `status-01b` rows shown as "waiting on #N" (open native blocker); end-to-end test of park → wait → re-analyse → approve, with G6's gate. The reopen itself comes from existing vscodeclaude eligibility. |
| F15 | — | mcp_coder | F2 | **Jenkins watch on the shared stuck rule** (D-05): the watch's stuck check for bot labels uses F2's rule function; `bots_follow_up` labels keep today's rule; `RESULT: stuck` meaning updated in `watch.py` and the `jenkins_watch` / `epic_run` skills. Not part of the hub release. |

F6, F8 and F12 can start as soon as H1b has merged, before the rest of Wave 2 is done.

### Phase 2 — retire the old paths

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| P1 | — | mcp_coder | F1, H1b | Remove `mcp-coder vscodeclaude launch` / `status` and the `.bat` loop. |
| P2 | — | mcp_coder | F4 | Remove the scheduled `mcp-coder coordinator --all` job, or keep it as the fallback for when the hub is closed. No new mode, no headless hub (D-27). |
| P3 | — | mcp_coder + all repos | G4 | Remove the `Overview` label once every repo's epics carry `Epic`. |

### Phase 3 — further features

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| T1 | — | mcp_coder | H1a | **Task-list progress:** Tasks column (hidden by default) with open / total checkbox tasks for every issue whose body has at least one checkbox. |
| — | — | mcp_coder | F1 | **IDE / assistant setting** (R-107): the lookup table in `workflows/vscodeclaude` plus the setting, global with a per-repo override (D-06). Drafted once a second IDE or assistant works. |

## Requirement coverage

| Requirement | Step |
|---|---|
| R-01, R-02, R-03, R-04, R-11, R-15, R-70, R-73; R-05 (view modes Active, All); R-16 (data) | H1a (rules, probe), H1b (rendering) |
| R-10, R-14, R-16 (display), R-66, R-80; R-50 (context menu from the action registry; each action comes with its step); R-51 (double-click dispatch) | H1b |
| R-12, R-13, R-20, R-21, R-22, R-23; R-05 (view modes Active groups, Next tasks in groups) | F5 (grouping hook and view-mode mechanism from H1a) |
| R-30, R-31, R-32, R-33, R-74; R-51 (console); R-71 (build finished) | F2 (data layer G5); R-33 also F15 (Jenkins watch on the same rule) |
| R-40, R-41, R-45, R-46, R-47; R-51 (PR) | F3 (data layer G3) |
| R-42 | F9 |
| R-51 (Issue, Status); R-71 (double-click) | F7 (MW1 for one-issue refresh) |
| R-52 | F10 (MW3) |
| R-60: Show | H1a (schema, entry, pause rule; dialog H1b) |
| R-60, R-61, R-64: Launch interactive | F1 (dialog H1b) |
| R-60, R-61: Launch bot | F4 (dialog H1b) |
| R-62, R-65; R-50 (open session) | F1 |
| R-107 | Phase 3 (table and setting together, D-06) |
| R-63 | G6 (dispatch lock, MW2), F4 (hub cycle) |
| R-72 | G6 (parked label), F4, F9 |
| R-81, R-82 | F6 |
| R-83 | F1, F4 |
| R-90 | G4 |
| R-100, R-105 | F11 |
| R-101, R-102, R-103, R-104 | F12 |
| R-106 | S1, G6 (gate), F13 |
| R-108 | F8 |
| R-109, N-02 | F14 (MW3) |
| R-110 | T1 |
| N-03 | G0 (contracts), H1a (engine), kept by every step |
| N-01, N-06 | H1a (engine), H1b (window), kept by every step |
| N-04, N-05 | H1b, kept by every step |

## Open decisions per step

None: every decision is settled ([open-decisions.md](open-decisions.md)).

## Branching

No epic branch; every step targets `main` and is safe to merge alone. The hub counts as released when every Wave 0–3 step except F15 is merged (F15 changes Jenkins watch only).

## Done when

- [ ] `vscodeclaude status`, the `.bat` loop and the scheduled coordinator job are no longer needed day to day.
- [ ] Hub and `mcp-coder coordinator` can run alone or together without double dispatch.
- [ ] A failing build, a red PR, a blocked issue and an epic's progress are visible without opening Jenkins or GitHub.
- [ ] Every Phase 1 requirement in [requirements.md](requirements.md) is covered by a merged step.

## Out of scope

Browsing, editing and assigning issues (GitHub); editing `config.toml` (by hand).
