<!--
title: Epic: one hub window replaces vscodeclaude and the coordinator
repo: MarcusJellinghaus/mcp_coder
labels: [Overview, enhancement, vscodeclaude, Coordinate, Jenkins]
step: Epic
depends_on: []
blocks: []
-->

Status: not started — design docs under review. Label `Overview` until G4 has created `Epic`, then swap.

## Purpose

Today active work is spread over `mcp-coder vscodeclaude status` (a one-shot table in a `.bat` loop around `vscodeclaude launch`), the scheduled `mcp-coder coordinator --all` job and the Jenkins UI. After this epic:

1. One window (`mcp-coder hub`, PySide6) shows every active issue with its status, Jenkins build, PR state and work group, and says what needs me.
2. Interactive sessions and bot runs start from it; the scheduled coordinator job becomes optional.
3. Jenkins and GitHub are opened only to dig into a failure or edit an issue.

Trigger: brainstorm of 2026-12-04; supersedes #772.

Design (read before analysing any sub-issue):
- `docs/hub/requirements.md` — R-nn / N-nn
- `docs/hub/architecture.md` — layers, core model, extension points, runtime
- `docs/hub/mcp-workspace-improvements.md` — W-1..W-6, steps MW1–MW3
- `docs/hub/open-decisions.md` — D-nn

## Built for parallel work

- **Wave 0** has no dependencies except G1 → G0: groundwork in mcp_coder, mcp-workspace changes and the analysed-awaiting-blocker status (S1) run side by side. G0 puts the hub's architecture rules in place before any hub code.
- **H1** (hub skeleton) is the one bottleneck. It defines the extension points: fact sources, row selectors, cycles, row-assessment contributors, column specs, grouping hook, action registry, toolbar / menu / dock registries, settings contributions, footer segments.
- **Wave 2** steps each add their own modules plus one registration line (H1 owns the main window) → up to nine issues in parallel.
- Shared files: `labels.json` (G4, S1, F3), `label_config.py` / `labels_schema.md` (G4, S1, F3), `pyproject.toml` (H1 only), `add_hub_parser` / `HubOptions` (H1; F11 adds `--minimized`), `.importlinter` / `tach.toml` (G0; G5 adds `workflow_utils → jenkins_operations`; H1 adds two `ignore_imports` lines), shims `mcp_workspace.py` (H1: `file_lock`) and `mcp_workspace_github.py` (F2 or F7: `refresh_issue_in_cache`; F14: `get_rate_limit_status`), `cli/commands/coordinator/core.py` (G1 moves it; S1 targets the path on `main`), hub registration lists (one line per feature step), `hub.json` (one top-level key per feature; toggle keys `repos` / `launch` are H1's, D-28), `tests/cli/commands/coordinator/conftest.py` (G1, G2; each owns its fixtures).
- mcp-workspace is installed unpinned from GitHub: no version bump. MW1 bumps the cache schema; the hub machine and the Jenkins agents update mcp-workspace together.

## Implementation order

### Wave 0 — start now, in parallel (G1 merges after G0)

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| G0 | | mcp_coder | — | **Architecture rules from day one**: empty `hub` / `hub.core` / `hub.ui` packages, `cli \| icoder \| hub` layer row, UI-free `hub.core`, `PySide6` isolation, no `argparse` in `workflows` / `hub` (D-25), tach module `mcp_coder.hub`, `workflows → jenkins_operations`, `workflows` / `hub` → `mcp_coder.mcp_workspace` (file lock). |
| G1 | | mcp_coder | G0 | Coordinator logic (`core`, `commands`, `command_templates`, `workflow_constants`, logic of `issue_stats`) moved from `cli/commands/coordinator/` to `workflows/coordinator`; `run_dispatch_cycle` takes a repo list and a stop event, returns one record per dispatch; `execute_*` thin (implement pattern, D-24). No behaviour change. |
| G2 | | mcp_coder | — | vscodeclaude cache building, launch, status and intervention orchestration moved into `workflows/vscodeclaude`; `run_launch_cycle` accepts pre-built cached issues and an enabled-repo set, returns per-issue outcomes; `build_assessments` gets `fetch_missing`; `display_status_table`'s row rules become `status_rows`; `execute_*` thin (D-24). No behaviour change. |
| G3 | | mcp_coder | — | `pr_health`: read-only `assess_pr()` returning `PrHealth` (incl. approved, untrusted feedback); `first_hit_only` for the coordinator; escalation built on it. No behaviour change. |
| G4 | | mcp_coder | — | `Epic` label with `"epic": true`, also on `Overview` (D-20: epic display only with sub-issues); loader exposes ignore-label metadata; `gh-tool define-labels` creates it. |
| G5 | | mcp_coder | — | `jenkins_operations`: executor / queue summary (with each queue item's `LABEL`), multi-job running-and-recent query, new console-log cache, label-from-log parser moved down with `LABEL_CHANGE` relocated, build-name helpers (`GROUP_NAME`, `issue_pattern`, `changed_builds`, `list_line`, one build-name parser) and the pure `current_status` / `build_end` moved down, argparse-free. |
| MW1 | | mcp-workspace | — | W-1 links in the issue cache (blocked-by refs, sub-issues of parents; blocking derived in the hub, D-17) and W-3 refresh one issue. |
| MW2 | | mcp-workspace | — | W-2 lock around reload-merge-save of the cache files; public `file_lock` helper also used for mcp_coder's dispatch and single-instance locks (D-29). |
| MW3 | | mcp-workspace | — | W-4 rate-limit budget, W-5 label timeline (mostly a check), W-6 PR approval state. |
| S1 | | mcp_coder | — | **Analysed, awaiting blocker** (D-23): label `status-01b:analysed-awaiting-blocker`; `promotes_to` / `promotes_to_when_blocked` in `labels.json` replace `promotable` (D-09); `/issue_approve`, `/issue_analyse_supervisor` and the `/approve` Action set it instead of 02 when the issue has an open native blocker (ignore labels keep today's meaning); a re-analysis session opens once the last blocker closes. |

### Wave 1 — the bottleneck

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| H1 | | mcp_coder | G0, G2, MW2 | **Hub skeleton and status board**: `mcp-coder hub` (thin `execute_hub` → `hub.ui.run_hub(HubOptions)`, wiring in `hub.core`, D-24; `--no-launch`, D-26), `hub` extra, engine, snapshot with cached issues as context, all extension points (row selectors, view modes, Qt-free column specs, toolbar / menu / dock registries), view modes Active and All (D-04), core highlight and filter stages (filters hide, highlight greys), incremental tree-model updates (10,000-row scale test), tree model with grouping hook, repo settings dialog shell, context menu and inline button, `hub.json` toggle schema (D-28), table, filters, refresh, Open config / Run verify, rotating log file, single instance (`file_lock`), shared test fixtures. Replaces `vscodeclaude status`. |

### Wave 2 — after H1, all in parallel

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| F1 | | mcp_coder | H1 | **Launch interactive**: cycle, toggles registered in the settings dialog, force-delete folder, open session action, sessions footer; session launch itself unchanged (D-94). The `.bat` loop can go. |
| F2 | | mcp_coder | H1, G1, G5, MW1 | **Jenkins**: column (console on double-click), mismatch warning (D-05: rule function in `jenkins_operations`; Jenkins watch adopts it in F15), footer, refresh on build finish (`refresh_issue_in_cache`). |
| F3 | | mcp_coder | H1, G3 (MW3 soft, for "approved") | **PRs and attention**: PR column (PR on double-click) incl. approved / auto-merge pending / merged / merge failed, attention colours from a `labels.json` `attention` field plus code rules (D-22). |
| F4 | | mcp_coder | H1, G1, MW2, S1 | **Launch bot**: coordinator cycle in the hub, Launch bot registered in the settings dialog, shared dispatch lock, dispatch gate parks a natively blocked `status-02` issue at `status-01b` (D-23). The scheduled job becomes optional. |
| F5 | | mcp_coder | H1, G4, MW1 | **Work groups**: grouper for the epic / blocked-by tree, hold marker with reasons, epic progress, next in epic, priority sort, view modes Active groups and Next tasks in groups (D-04). |
| F6 | | mcp_coder | H1 | **Log view**. |
| F7 | | mcp_coder | H1, MW1 | **Row actions**: Issue and Status cell double-click actions, open issue, quick refresh. |
| F8 | | mcp_coder | H1 | **Column filters**. |
| F14 | | mcp_coder | H1, MW3 | **Rate-limit budget** in the footer; polls stretch when low. |

### Wave 3

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| F9 | | mcp_coder | F3 | **Merge button** on a green, mergeable PR; `merge.py` refactored to run from `repo_url` without a checkout; writes `status-99` to the cache. |
| F10 | | mcp_coder | F2, MW3 | **Issue history view**: status changes and builds. |
| F11 | | mcp_coder | F3 | **Background use**: tray icon, notifications, favourites, `--minimized`. |
| F12 | | mcp_coder | F1 | **Per-repo extras**: GitHub link, chore issues, Verify, session without an issue (D-19). |
| F13 | | mcp_coder | F1, F4, F5, S1 | **Awaiting blocker in the hub**: `status-01b` rows as "waiting on #N" (open native blocker); end-to-end test of park → wait → re-analyse → approve. |
| F15 | | mcp_coder | F2 | **Jenkins watch on the shared stuck rule** (D-05): watch's stuck check uses F2's rule function; `RESULT: stuck` meaning updated in `watch.py` and the `jenkins_watch` / `epic_run` skills. |

### Phase 2 — retire the old paths

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| P1 | | mcp_coder | F1 | Remove `mcp-coder vscodeclaude launch` / `status` and the `.bat` loop. |
| P2 | | mcp_coder | F4 | Remove the scheduled `mcp-coder coordinator --all` job, or keep it as the fallback for when the hub is closed. No headless hub (D-27). |
| P3 | | mcp_coder + all repos | G4 | Remove the `Overview` label once every repo's epics carry `Epic`. |

### Phase 3 — further features

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| T1 | | mcp_coder | H1 | **Task-list progress:** Tasks column (hidden by default) with open / total checkbox tasks for every issue whose body has at least one checkbox. |
| — | | mcp_coder | F1 | **IDE / assistant setting** (R-107): the lookup table in `workflows/vscodeclaude` plus the setting, global with a per-repo override (D-06). Drafted once a second IDE or assistant works. |

## Requirement coverage

| Requirement | Step |
|---|---|
| R-01..R-04, R-10, R-11, R-14..R-16, R-66, R-70, R-73, R-80; R-05 (view modes Active, All); R-50 (context menu; actions come with their steps); R-51 (double-click dispatch) | H1 |
| R-12, R-13, R-20..R-23; R-05 (view modes Active groups, Next tasks in groups) | F5 |
| R-30..R-33, R-74; R-51 (console); R-71 (build finished) | F2 (G5); R-33 also F15 |
| R-40, R-41, R-45..R-47; R-51 (PR) | F3 (G3) |
| R-42 | F9 |
| R-51 (Issue, Status); R-71 (double-click) | F7 (MW1) |
| R-52 | F10 (MW3) |
| R-60, R-61, R-64 (Show, Launch interactive), R-62, R-65; R-50 (open session) | F1 |
| R-107 | Phase 3 (table and setting together, D-06) |
| R-60, R-61 (Launch bot), R-63 | F4 (MW2) |
| R-72 | F4, F9 |
| R-81, R-82 | F6 |
| R-83 | F1, F4 |
| R-90 | G4 |
| R-100, R-105 | F11 |
| R-101..R-104 | F12 |
| R-106 | S1, F4 (gate), F13 |
| R-108 | F8 |
| R-109, N-02 | F14 (MW3) |
| R-110 | T1 |
| N-03 | G0 (contracts), H1, kept by every step |
| N-01, N-04..N-06 | H1, kept by every step |

## Open decisions per step

None: every decision is settled (`docs/hub/open-decisions.md`).

## Branching

No epic branch; every step targets `main` and is safe to merge alone. The hub counts as released when Wave 3 is merged (D-02).

## Done when

- [ ] `vscodeclaude status`, the `.bat` loop and the scheduled coordinator job are no longer needed day to day.
- [ ] Hub and `mcp-coder coordinator` can run alone or together without double dispatch.
- [ ] A failing build, a red PR, a blocked issue and an epic's progress are visible without opening Jenkins or GitHub.
- [ ] Every Phase 1 requirement in `docs/hub/requirements.md` is covered by a merged step.

## Out of scope

Browsing, editing and assigning issues (GitHub); editing `config.toml` (by hand).
