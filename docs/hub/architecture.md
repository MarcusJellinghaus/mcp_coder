# Hub — architecture

Status: draft. Requirements: [requirements.md](requirements.md) (`R-nn`, `N-nn`). Open points: [open-decisions.md](open-decisions.md) (`D-nn`).

## 1. Goals that shape the design

- **One engine, several front-ends.** The CLI commands, the PySide6 window and maybe a later Textual UI or `--headless` mode run the same logic (N-03).
- **Reuse before rewrite.** Coordinator dispatch, vscodeclaude assessment, PR-health, Jenkins watch and auto-merge already encode the rules; the hub calls them.
- **Enforced boundaries.** The layering in [architecture.md](../architecture/architecture.md) and `.importlinter` / `tach.toml` applies; new contracts keep Qt out of the core.

## 2. Where things go

```mermaid
flowchart TD
    subgraph P["Presentation (cli | icoder | hub)"]
        CLI["cli: coordinator run, vscodeclaude, hub (launcher)"]
        UI["hub.ui (PySide6): widgets, models, Qt adapter"]
        CORE["hub.core (no Qt): engine, pollers, snapshot, row assessment, actions"]
        UI --> CORE
        CLI -.lazy import.-> UI
    end
    subgraph A["Orchestration"]
        CO["workflows/coordinator: eligible issues, dispatch, escalations (moved from cli)"]
        VS["workflows/vscodeclaude: detect, assess, decide, launch, cleanup"]
        PH["workflows/pr_health: assess (read-only) + escalate"]
        JT["jenkins_tools: watch logic, label-from-log parsing"]
        MG["workflow_steps/merge: auto-merge"]
    end
    subgraph I["Infrastructure"]
        JO["jenkins_operations: client, builds, executors, queue"]
        GH["mcp_workspace_github shim: issue cache, PR cache, dependencies"]
    end
    CORE --> CO & VS & PH & JT & MG
    CO & VS & PH --> GH
    JT & CO --> JO
```

| Package | Layer | Role |
|---|---|---|
| `mcp_coder.hub.core` | presentation (sibling of `cli`, `icoder`) | Engine: schedules pollers, merges facts into a snapshot, runs actions. No Qt, no Textual. |
| `mcp_coder.hub.ui` | presentation | PySide6 window. Renders snapshots, sends actions. Only package allowed to import `PySide6`. |
| `mcp_coder.cli.commands.hub` | presentation | `mcp-coder hub`: checks the extra, starts the UI. |
| `workflows/coordinator` (new) | orchestration | Today's `cli/commands/coordinator/{core,commands}.py` logic without argparse: eligibility, dispatch order, Jenkins capacity, escalations. |
| `workflows/vscodeclaude` | orchestration | Already holds the detect → assess → decide pipeline; also takes the launch / cache orchestration now in `cli/commands/coordinator/commands_vscodeclaude.py`. |
| `workflows/pr_health` | orchestration | Split: a read-only `assess_pr(...) -> PrHealth` (no label writes) and today's `check_pr_health` built on it. |
| `jenkins_tools` | orchestration (tach `application`) | Watch logic stays; pure parts the hub needs (label-from-log, log cache) move down to `jenkins_operations` if `jenkins_tools` keeps CLI concerns. |
| `jenkins_operations` | infrastructure | Adds an executor/queue summary and a multi-job "running and recent builds" query. |
| mcp-workspace | external, via shim | Issue cache, PR cache, dependency and sub-issue data; gaps in [mcp-workspace-improvements.md](mcp-workspace-improvements.md). |

Contracts to add:

- `.importlinter` layers: `mcp_coder.cli | mcp_coder.icoder | mcp_coder.hub`.
- Forbidden: `mcp_coder.hub.core` → `PySide6`, `mcp_coder.hub.ui`, `textual`.
- Forbidden: everything except `mcp_coder.hub.ui` → `PySide6` (same pattern as the other library-isolation contracts).
- `cli.commands.hub` → `hub.ui` allowed as a lazy import only (like `cli.commands.icoder`).

## 3. Core model

The engine produces an immutable **snapshot**; front-ends render it. Front-ends talk back only through **actions**.

```
Sources (pollers)          Facts per issue                Assessment (pure)            Snapshot
GitHub issue cache  ─┐
Dependency edges    ─┤
Jenkins builds      ─┼──>  RowFacts  ──>  assess_row()  ──>  RowView  ──>  HubSnapshot ──> UI
PR health           ─┤     (issue, session signals,         (status, attention,         (rows, work groups,
Local sessions      ─┘      build, PR, links)                 next action, reasons)       footer, freshness)
```

- **RowFacts** gathers what is known about one issue; each part carries its own timestamp, so the UI can grey stale cells (N-01).
- **assess_row()** is pure, like `vscodeclaude/assessment.py`: attention level (R-45..R-47), next action, the "why" lines (R-15), mismatch warnings (R-31). It reuses the vscodeclaude `IssueFacts` / `decide` rules for session actions and `labels.json` categories for bot/human.
- **Work groups** are built from the dependency and sub-issue edges (connected components across repos), then sorted by the priority rules (R-23).
- **HubSnapshot** also holds the footer (executors, queue, CPU), per-repo last fetch, and the rate-limit budget.

Front-ends never compute decisions. A Textual UI would render the same `HubSnapshot`.

## 4. Runtime

### Threads

- The engine runs pollers and actions on worker threads (a small `ThreadPoolExecutor`), never on the UI thread.
- Each new snapshot is handed to a front-end callback. The Qt adapter forwards it with a queued signal; a Textual adapter would use `call_from_thread`. The core knows only the callback.
- Actions (refresh issue, merge, launch session, dispatch) are submitted to the engine and return a future; their result updates the snapshot.

### Pollers and refresh

| Source | Interval | Cost | Notes |
|---|---|---|---|
| Issue cache per repo | `cache_refresh_minutes` for full, a few minutes incremental (D-08) | GitHub | Reuses `get_all_cached_issues`; incremental fetch already exists. |
| One issue | on demand (R-71) | GitHub, 1 call | Double-click Status, or its build finished. |
| Dependency / sub-issue edges | with the issue poll, only for issues whose counts are non-zero or changed | GitHub | Needs mcp-workspace W-1. |
| Jenkins builds | 5–10 s | local | One tree query for all jobs: running and recent builds, result, duration. |
| Jenkins executors / queue | with the builds poll | local | Footer. |
| Console logs | once per finished build | local | Cached by job + build number; shared with Jenkins watch. Parse the `a → b` label line to learn the new status without GitHub. |
| PR health | status-10 issues, per issue cache slot expiry | GitHub | Reuses `PullRequestCache` / `BranchLookupCache`. |
| Local sessions | 5–10 s | local | vscodeclaude detection signals (window titles, pids, folders). |
| CPU | 2–5 s | local | `psutil`. |

Labels the hub writes itself (dispatch, merge) go straight into the cache with `update_issue_labels_in_cache` (R-72).

### Launch toggles

- **Launch interactive** runs the vscodeclaude `launch` + `cleanup` cycle on a timer, per repo where the toggle is on. Same code as the CLI.
- **Launch bot** runs one coordinator cycle (`workflows/coordinator`) per interval, per repo where the toggle is on: eligible issues → Jenkins capacity → dispatch → PR-health escalations.
- Both write one log line per launch (R-83).

### Concurrency with the CLI

- **Dispatch lock** (D-01): a lock file in the user app data folder, held for the duration of a coordinator cycle by both `mcp-coder coordinator run` and the hub. A cycle that can't get the lock skips and logs it. This prevents double dispatch.
- **Issue cache files** have no cross-process lock today (last writer wins). Hub and CLI writing at the same time can lose a label update; fixed by W-2 in mcp-workspace. Until then the hub tolerates it: the next poll corrects the cache.
- **Single instance** (N-05): a second lock file; a second `mcp-coder hub` brings the first window to the front or exits with a message.

## 5. Persistence

| What | Where | Why |
|---|---|---|
| Repos, Jenkins, `auto_merge`, `workspace_base` | `config.toml` (unchanged, hand-edited) | Source of truth stays as today. |
| Repo toggles, global toggles, filters, sort, column widths, geometry | `hub.json` in the user app data folder | The engine needs the toggles too (not only the UI), so not `QSettings`. |
| Issue cache, PR cache, branch cache | mcp-workspace cache folder (unchanged) | Shared with CLI commands. |
| vscodeclaude sessions | existing sessions file (unchanged) | Shared with CLI commands. |
| Jenkins console logs | log cache folder in the user app data folder | Shared with Jenkins watch. |
| Hub log | `logs/hub.log`, rotating, in the user app data folder | R-80. |

## 6. Logging

- `setup_logging` (mcp-coder-utils shim) with a log file for the hub process.
- A `logging.Handler` in `hub.core` keeps the last N records in a ring buffer; the log view (R-81) renders it, filters by level and copies lines. Front-end agnostic.
- Runtime level change (R-82) sets the root logger level; the file keeps what was written.
- Launch logs of interactive sessions and Jenkins console logs stay where they are; the hub links to them.

## 7. Packaging and start

- Extra `hub = ["PySide6>=6.x"]` (D-10). `mcp-coder hub` without it raises with an install hint, like the LangChain extras.
- `psutil` is already a dependency (vscodeclaude detection).
- Start: `mcp-coder hub`. Autostart at login is out of scope for Phase 1.

## 8. Testing

- `hub.core`: pytest, no display. Pollers take injected source functions, so tests feed facts and check snapshots. `assess_row` and work-group building are table-driven tests.
- `hub.ui`: `pytest-qt`, a few smoke tests (window opens, a snapshot renders, an action is sent). New marker `hub_ui_integration`, excluded from the fast run.
- Moved orchestration code keeps its existing tests; moves are pure refactors (no behaviour change).

## 9. Phase 2

- Remove `coordinator vscodeclaude` / `vscodeclaude status` and the `.bat` loop once the hub covers them.
- Coordinator: keep `mcp-coder coordinator run` as the headless path, or replace it with `mcp-coder hub --headless` running the same engine without a UI (D-01). Either way the logic is in `workflows/coordinator`.
- Remove the `Overview` label once every repo uses `Epic`.

## 10. Risks

| Risk | Mitigation |
|---|---|
| GitHub rate limit with many repos and edge fetches | Edges only for issues with non-zero counts; Jenkins carries the fast polling; show the budget in the footer (W-4). |
| Moving coordinator logic out of `cli` breaks the scheduled job | Step 0 is a pure move with existing tests; the CLI keeps its behaviour. |
| Two writers on the cache files | Dispatch lock now, file lock in mcp-workspace (W-2). |
| PR-health checks write labels as they go | Split read-only assessment from escalation before the PR column (step 0c). |
| Qt event loop vs. blocking library calls | All library calls on worker threads; the core has no Qt dependency to misuse. |
