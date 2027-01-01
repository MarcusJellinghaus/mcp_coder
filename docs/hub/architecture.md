# Hub — architecture

Status: agreed; work tracked in epic [#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561). Requirements: [requirements.md](requirements.md) (`R-nn`, `N-nn`). Open points: [open-decisions.md](open-decisions.md) (`D-nn`).

## 1. Goals that shape the design

- **One engine, several front-ends.** The CLI commands, the PySide6 window and maybe a later Textual UI run the same logic (N-03). No headless hub: the one-shot bot cycle for Jenkins is `mcp-coder coordinator --all` (D-27); the only headless engine is the read-only one of `mcp-coder watch` (D-31).
- **Thin CLI** (D-24, implement pattern: `execute_implement` → `run_implement_workflow`). Each `execute_*` resolves args to plain values or an options dataclass, makes one call below `cli` and maps the result to an exit code. Wiring and logic live in `workflows` or `hub.core`, never in `cli` (counter-example: `cli/commands/icoder.py`).
- **Reuse before rewrite.** Coordinator dispatch, vscodeclaude assessment, PR-health and auto-merge already encode the rules; the hub calls them.
- **Enforced boundaries.** The layering in [architecture.md](../architecture/architecture.md) and `.importlinter` / `tach.toml` applies; new contracts keep Qt out of the core.

## 2. Where things go

```mermaid
flowchart TD
    subgraph P["Presentation (cli | icoder | hub)"]
        CLI["cli: coordinator, vscodeclaude, hub (launcher)"]
        UI["hub.ui (PySide6): widgets, models, Qt adapter"]
        CORE["hub.core (no Qt): engine, sources, cycles, snapshot, row assessment, actions"]
        UI --> CORE
        CLI -.lazy import.-> UI
    end
    subgraph A["Orchestration"]
        CO["workflows/coordinator: eligible issues, dispatch, escalations (moved from cli)"]
        VS["workflows/vscodeclaude: detect, assess, decide, launch, cleanup"]
        PH["workflows/pr_health: assess (read-only) + escalate"]
        JT["jenkins_tools: Jenkins build list and log tools"]
        MG["workflow_steps/merge: auto-merge"]
    end
    subgraph I["Infrastructure"]
        JO["jenkins_operations: client, builds, executors, queue, console-log cache, label-from-log parser, label / Jenkins rules"]
        GH["mcp_workspace_github shim: issue cache, PR cache, dependencies"]
    end
    CORE --> CO & VS & PH & MG
    CO & VS & PH --> GH
    JT & CO --> JO
    CORE --> JO
```

| Package | Layer | Role |
|---|---|---|
| `mcp_coder.hub.core` | presentation (sibling of `cli`, `icoder`) | Engine: schedules sources and cycles, merges facts into a snapshot, runs actions. No Qt, no Textual. |
| `mcp_coder.hub.ui` | presentation | PySide6 window. Renders snapshots, sends actions. Only package allowed to import `PySide6`. |
| `mcp_coder.cli.commands.hub` | presentation | `mcp-coder hub`: `execute_hub(args)` builds `HubOptions` (`hub.core`) and makes one call, `hub.ui.run_hub(options) -> int` (lazy import; `ImportError` → install hint). No wiring (D-24). |
| `mcp_coder.cli.commands.watch` | presentation | `mcp-coder watch`: argument and start checks (GitHub token, repo sections, Jenkins settings, `--output`), then one call, `hub.core.watch.run_watch(options) -> int` (function-local `hub` imports). No wiring (D-24). |
| `workflows/coordinator` (new) | orchestration | Today's `cli/commands/coordinator/` logic (`core.py`, `commands.py`, `command_templates.py`, the logic half of `issue_stats.py`) without argparse: eligibility, dispatch order, Jenkins capacity, escalations. `WORKFLOW_MAPPING` and its lookups (`STEP_OF_LABEL`, `DISPATCH_OF_STEP`, `BUSY_OF_STEP`) live in `config/workflow_mapping.py` (F15), shared with the hub and Jenkins watch. |
| `workflows/vscodeclaude` | orchestration | Already holds the detect → assess → decide pipeline; also takes the launch / cache orchestration now in `cli/commands/coordinator/commands_vscodeclaude.py`. |
| `workflows/pr_health` | orchestration | Split: a read-only `assess_pr(...) -> PrHealth` (no label writes) and today's `check_pr_health` built on it. `assess_open_pr(pr, ...)` assesses an open PR without an issue (`PrHealth.issue_number` `None`); both share one assessment tail. |
| `jenkins_tools` | orchestration (tach `application`) | Jenkins command lines: build listing, log download, log classifier (`tools/jenkins_*`); uses only `jenkins_operations` and `utils`. |
| `jenkins_operations` | infrastructure | Adds an executor/queue summary, a multi-job "running and recent builds" query, a console-log cache (new; nothing caches logs today), the label-from-log parser with the `LABEL_CHANGE` pattern relocated from `workflow_utils/label_transitions.py`, Jenkins watch's pure `current_status` / `build_end`, and `changed_builds` and one build-name parser (`parse_build_name`), so the hub never imports an `argparse`-reaching `jenkins_tools` module (G5). F2 adds the pure label / Jenkins rule function `check_label_mismatch` (D-05, M1–M3) for the hub's mismatch contributor; Jenkins watch uses it too (F15). |
| `services/issue_timeline` | application | Issue timeline: model and `build_timeline` (`timeline.py`), fetch `load_timeline` (`load.py`), table, text and JSON (`timeline_json`) renderers (`render.py`), one build's phase timeline: model, load `load_build_phases` and renderer (`build_phases.py`), its LLM part (`build_llm.py`, read via `llm/mlflow_reader.py`). Qt-free and hub-free; used by the History and Build timeline dialogs (R-52) and `mcp-coder issue-timeline`. |
| mcp-workspace | external, via shim | Issue cache, PR cache, dependency and sub-issue data; gaps in [mcp-workspace-improvements.md](mcp-workspace-improvements.md). |

Added by G0, before any hub code (with empty `hub`, `hub.core`, `hub.ui` packages, since import-linter rejects contracts on modules that don't exist):

- `.importlinter` layers: `mcp_coder.cli | mcp_coder.icoder | mcp_coder.hub` (independent siblings).
- `tach.toml`: module `mcp_coder.hub` (presentation); `mcp_coder.workflows` may depend on `mcp_coder.jenkins_operations` (coordinator logic after the move) and `mcp_coder.mcp_workspace` (the shared file lock, MW2); `mcp_coder.hub` may depend on `mcp_coder.mcp_workspace` too.
- `tach.toml`: `mcp_coder.hub` may depend on `mcp_coder.mcp_workspace_git` — `hub/core/about.py` reads the checkout HEAD (`get_latest_commit_sha`) for Help → About.
- `tach.toml`: `mcp_coder.services` (application) may depend on `mcp_coder.workflow_utils` (`as_rate_limit`); `mcp_coder.hub` lists `mcp_coder.services` (issue timeline).
- Forbidden: `mcp_coder.hub.core` → `PySide6`, `textual`, `mcp_coder.hub.ui`, `mcp_coder.cli`.
- Forbidden: everything except `mcp_coder.hub.ui` → `PySide6` (same pattern as the other library-isolation contracts).
- Forbidden: `mcp_coder.workflows`, `mcp_coder.hub` → `argparse` (D-25); holds today, keeps moved logic off `argparse.Namespace`. Indirect imports count: the hub must not import `jenkins_tools` (its command lines use `argparse`); G5 moved the helpers the hub needs into `jenkins_operations`.
- `cli.commands.hub` → `hub.ui` as a function-local import, following the `# noqa: PLC0415` startup imports in `cli/main.py`. H1b adds its `ignore_imports` line and `hub.ui.** -> PySide6` together with the imports: an ignore line that matches nothing fails the contract.
- The hub never imports `cli`. Run verify (R-66) starts `python -m mcp_coder verify` as a subprocess.

## 3. Core model

The engine produces an immutable **snapshot**; front-ends render it. Front-ends talk back only through **actions**. Types, fields, keys and rules: [data-model.md](data-model.md) (the reference; this section only summarises).

One deliberate exception: the `PollHistory` inside the published `JenkinsExecutors` fact (`JenkinsExecutors.polls`) is the `jenkins` source's live, mutable history of response times. A failed poll raises and cannot publish a new value, so the footer reads that live history to count the failed polls of an outage. Readers read `polls.values` (an immutable tuple, swapped as a whole) once per render.

```
Sources ──> RowFacts (typed parts) ──> LinkIndex ──> row selectors (scope) ──> assess_row() ──> highlight + render ──> filter stage ──> grouper ──> HubSnapshot ──> UI
                    RowMemory (engine-owned) ──────────────────────────────────────┘                                                           (rows, groups, footer)
```

- **Layers** (data model §3): stores → raw facts per issue (`Fact[T]`, typed parts declared by each feature module as `PartKey[T]`, so no step edits a central type) → reference data (repo registry, label catalogue, `me`) → `RowMemory` (engine-owned memory per issue: first-seen times, the pending-label overlay, last build, the last problem build's log excerpt, busy markers, the seen-active marker, the last PR number) → `LinkIndex` (2a: open-issue graph, inverted blocking, components, next-in-epic, next-to-pick, computed before the row selectors) → per-row contributors (2b) → view (`RowView`, `GroupNode`, cells under `CellKey[T]`).
- **Context and rows.** Every cached issue of the shown repos stays in the snapshot as context facts. Registered **row selectors** pick which become rows and record it in `RowView.selected_by` (R-15): H1a's `active` selects active issues and session issues, H1a's `all_open` every open issue (All scope); F5 adds the members of each active issue's work group (Groups scope), F11 pinned issues by label (`pinned`) and starred ones on this machine (`starred`) (every scope), `extra_labels` open issues carrying a label chosen under View → Label groups… (`hub.json` `view.extra_labels`, every scope, R-111), `kept_merged` closed issues this run saw open and active that were merged and not dismissed (every scope). Rows not picked by `active` are context rows: no next action. Closed cached issues are rows only with a session or through `kept_merged`, and never nodes of the link graph.
- **View modes** (D-04, R-05). One toolbar list (`VIEW_MODES`); a mode = **scope** (which selectors run: Active / Groups / All) + **highlight** (which rows stand out, the rest `dimmed`: Colours = none dimmed / Active = context rows dimmed / Next = rows outside `LinkIndex.next_to_pick` dimmed; kept merged rows are greyed in every mode and ranked last, rank 6). A new mode is one registry entry. H1a: Active, All; F5: Active groups, Next tasks in groups.
- **One status owner.** H1a's `status` contributor resolves the status once: the pending-label overlay (the label a just-finished build's log set, held until the quick refresh lands) else the cached `status-*` labels. Every later contributor reads that resolved status.
- **assess_row()** is pure, like `vscodeclaude/assessment_layers.py`: attention (label `attention` field plus code rules, D-22), next action, "why" lines, mismatch, holds (`ignore_labels` plus open native blockers). It reuses vscodeclaude's `decide` rules for session actions.
- **Filters hide, highlight greys** (D-04). The highlight stage sets `RowView.dimmed`; the filter stage then drops rows failing the Show filters (column filters: F8), so the grouper and the UI never see them (a group with no passing member disappears). `HubSnapshot.scope_rows` keeps the pre-filter rows for F8's column filter values. The UI has no proxy model: the source model sorts (a Python sort per level on the precomputed sort keys; `layoutChanged` only per rule U3), the engine filters.
- **Work groups**: the grouper maps rows onto the `LinkIndex` components; closed rows are placed by `LinkIndex.closed_groups`, built with the registry in `links.py`; group keys are stable across snapshots. Inside a group each member nests under its sub-issue parent to any depth (`nest_group`; blocked-by never nests), and each level is ordered startable first (work-order position, then priority). Epic rules: D-20.
- **PR rows** (R-43): after the highlight stage, `hub/core/pr_rows.py` (`build_pr_rows`) turns the `pr_health` source's `OPEN_PRS` global fact into finished, never-dimmed `RowView`s with `kind == "pr"`. They join `scope_rows` and pass the same filter stage; only issue rows go to the grouper. `groups.append_pr_group` appends the label-only Pull requests without issue group, then the Pinned & starred lift runs (skipped with the group switched off), then the label-group lift (`lift_label_groups`), then the header-attention pass (`groups.with_header_attention`) sets `attention` (worst level of its non-context descendant rows) and `attention_lines` (one line per red / dark-red non-context descendant row) on each node with children, at any depth. The `starred` selector of a PR row is added from the current settings on every publish, so Star / Unstar shows without a `pr_health` poll.
- **HubSnapshot** carries rows, the group tree, footer, per-repo last fetch, source / cycle state and the global facts (incl. `STATUS_ROWS`). Notifications are not a snapshot field: F11's tray extension diffs delivered snapshots with `hub/core/notify.py`. Front-ends never compute decisions; a Textual UI renders the same `HubSnapshot`.

### Extension points (for parallel work)

The hub core step (H1a) defines these extension points (all Qt-free); the hub window step (H1b) renders them and owns the Qt-side docks and UI extensions. Each later feature adds files plus one registration line, so several feature issues can be implemented in parallel without merge conflicts.

| Extension point | Where | A feature adds |
|---|---|---|
| `FactSource` protocol | `hub/core/sources/` | One read-only poller module per source (issue cache, Jenkins, PR health, sessions, CPU): interval, fetch, the facts it fills in. Sources never change GitHub, Jenkins or sessions; the only files they write are the shared caches they refresh. |
| Row selectors | `hub/core/rows/` | Which cached issues become rows, per scope: H1a `active` (every scope) and `all_open` (All); F5 work-group members (Groups); F11 `pinned` (label) and `starred` (`hub.json` `favourites.local`), every scope; `extra_labels` open issues with a label from `hub.json` `view.extra_labels` (every scope, R-111); `kept_merged` closed issues merged during this run (every scope). |
| View modes | `hub/core/view_modes.py` | One `ViewMode(id, label, order, scope, highlight)` entry per toolbar mode: H1a Active, All; F5 Active groups, Next tasks in groups. |
| Cycles | `hub/core/cycles/` | Timed jobs with side effects (Launch interactive, Launch bot): interval, the toggle they follow, run, log line. The engine runs each cycle on a change of its signature and on a fallback timer, with the set of enabled repos (D-28). Separate from sources so the snapshot stays a pure read. |
| LinkIndex builders | `hub/core/links.py` `LINK_INDEX_BUILDERS` | One builder function per cross-row fact set, chained in order (`build_work_groups`, `build_work_order`). |
| Row-assessment contributors | `hub/core/assess/` | One contributor module per feature (attention, mismatch, blocking, next action); `assess_row()` composes them in a fixed order. |
| Grouping hook | `hub/core/groups.py` (default) | A grouper turns rows into a tree of `GroupNode`s. H1a's default puts every row at the top level; F5 registers the work-group grouper, which nests each work group by sub-issue parent to any depth. F11's Pinned & starred lift (`lift_favourites`) runs after the grouper and moves pinned and starred rows into a label-only Pinned & starred group (`FAVOURITES_KEY`), kept first under any sort; it is skipped when View → Pinned & starred group is off, and those rows then stay where the grouper put them. The label-group lift (`lift_label_groups`, R-111) runs after it, also when the Pinned & starred group is off: rows with `selected_by == ("extra_labels",)` (with the group off also rows picked by `extra_labels` plus `pinned` / `starred` only) move into one group per chosen label, key `("label:<casefolded name>", 0)`, label `Label: <name>`, the first chosen label the row carries wins; the groups sit right after Pinned & starred (first without it) and stay there under any sort (`is_pinned_group`). Both lifts keep the subtree: a parent whose row moves out stays as a label-only node with its children. PR rows bypass the grouper: `append_pr_group` adds them as the Pull requests without issue group (`PR_GROUP_KEY`) before the lift, kept last under any sort. H1b's table model is a tree from the start. |
| Column specs | `hub/core/columns/` | One module per column: header, cell text, colour, tooltip, sort key, double-click action, `filter_values` (categorical columns, for the header filter), as Qt-free functions of a `RowView`. The render stage calls them once per snapshot; `hub.ui` looks the values up (tooltips stay lazy). |
| Action registry | `hub/core/actions/` | Context-menu entries, each with an "applies to this row" check. H1b renders the context menu from it. |
| Toolbar toggles, menu entries | `hub/core/ui_registry.py` | Global toggles (F1, F4) and menu entries bound to an action id. Qt-free specs; H1b renders them. `ToolbarToggle.kind` is `filter` (state shown as ✓ / ✗ before the label, `toggle_text`, checked ones in the neutral palette `Mid` fill) or `switch` (state in the text, `toggle_text`, checked ones green); `group` names the labelled toolbar group. Toggles render as checkable push buttons in labelled groups (`Show:`, `Automation:`). Refresh is UI-owned, not a registry action: the window's Refresh (F5) and Full refresh (Shift+F5) `QAction`s, shared by the View menu and the toolbar ⟳ button, call `engine.refresh(None, full)`. |
| Docks, UI extensions | `hub/ui/extensions/` | Qt-side add-ons: docks (F6 log view) and window-level extensions (F8 filter header, F11 tray). H1b installs every registered one. |
| Settings contributions | `hub/core/settings_ui.py` | Per-repo toggles and read-only fields for the repo settings dialog. H1a registers Show; H1b builds the dialog from the registrations; F1 adds Launch interactive, F4 adds Launch bot, F12 adds the per-repo extras. |
| Footer segments | `hub/core/footer/` | One segment per feature (executors, queue, CPU, rate-limit budget). |
| Log handlers | `hub/core/log_handlers.py` | Handlers `build_engine` builds and `HubEngine.start()` attaches to the root logger (`stop()` detaches and closes them): H1b's rotating `hub.log`, F6's ring buffer, the rotating `hub-launch.log`. `build_watch_engine` attaches none (D-31). |

## 4. Runtime

### Threads

- The engine runs sources, cycles and actions on worker threads, never on the UI thread. One `DaemonWorkers` class (queue + daemon threads → `Future`) backs every pool: sources (4 threads), one worker per cycle, actions (2), long-running actions (2, `Action.long_running`, e.g. open / delete session), and the single-thread publish executor (1, FIFO) that runs every merge and publish. Outside `DaemonWorkers`, the `hub-settings` writer thread (one daemon thread inside `SettingsStore`, started by `build_engine`, flushed and ended by `stop()`) writes `hub.json` (U6). A successful `cpu` poll publishes footer-only (U4). Daemon threads mean a hung worker never blocks interpreter exit; `stop()` joins the cycles fully and the other pools (both action pools included) up to the stop timeout.
- A scheduler loop thread calls `HubEngine.tick()` about once a second: the pure `scheduler.due()` decides from the item states, the clock, the policy intervals and the rate-limit pause which sources and cycles run now; the interval policy is re-evaluated on every tick. Tests call `tick()` with a fake clock.
- Each new snapshot is handed to a front-end callback. The Qt adapter forwards it with a queued signal; a Textual adapter would use `call_from_thread`. The core knows only the callback.
- Actions (refresh issue, merge, launch session, dispatch) are submitted to the engine and return a future; their result updates the snapshot.

### Sources and refresh

| Source | Interval | Cost | Notes |
|---|---|---|---|
| Issue cache per repo | `cache_refresh_minutes` for full, a few minutes incremental (D-08) | GitHub | Reuses `get_all_cached_issues`; incremental fetch already exists. |
| One issue | on demand (R-71) | GitHub, a few calls | Double-click Status (F7), or its build finished (F2): MW1's `refresh_issue_in_cache`. Not `get_all_cached_issues(additional_issues=[n])`: it skips a cached issue younger than `cache_refresh_minutes`, and its incremental read is skipped within 60 s of the last check. Refresh issue / double-click Status (F7) also re-checks the issue's PR through the `pr_health` source with cached results bypassed, only when that source assesses the issue; a finished build (F2) re-reads the issue only. PR rows have Refresh PR, which forces a `pr_health` re-check of that PR (cached results bypassed). |
| Dependency / sub-issue edges | with the issue poll | GitHub | mcp-workspace W-1: blocked-by lists only for issues with non-zero counts, re-checked on each incremental refresh (link changes don't move `updated_at`); sub-issues listed once per parent. |
| Jenkins builds | 5–10 s | local | One tree query for all jobs: running and recent builds, result, duration and the `LABEL` parameter (maps a build waiting for an agent to its issue). |
| Jenkins executors / queue | with the builds poll | local | Footer. The executor summary request is timed; the last 30 polls (failed ones too) give the footer's response time. |
| Console logs | once per finished build | local | Cached by job + build number; shared with Jenkins watch. Parse the `a → b` label line to learn the new status without GitHub. |
| PR health | active open issues except parents, and the open PRs of every shown repo (R-43), after each issue poll | GitHub | Reuses `PullRequestCache` / `BranchLookupCache`; one `PullRequestCache` per repo serves both the issues and the PR rows. A repo's open-PR list is read when `prs.unlinked` is not `none` or a starred entry of the repo is no open issue; PRs no selected issue holds become `OPEN_PRS` rows, assessed by `assess_open_pr` with the same throttle (memory `_pr_memory`). A `prs.unlinked` change refreshes the source. Slot fingerprints are the issue's `updated_at` plus head SHA, PR `updated_at` or base tip; final results are kept up to 6 h, non-final ones (CI running, mergeable unknown) are never stored and re-fetched on every call; the open-PR list is re-fetched once older than 60 s; a Refresh issue forces a re-check: `bypass_prs` for the known PR, branch entry invalidated. A complete `PrHealth` per PR costs more calls than the coordinator's first-hit check; the coordinator keeps `first_hit_only`, the hub throttles PRs with non-final results (F3). |
| Local sessions | 5–10 s | local | vscodeclaude detection signals (window titles, pids, folders, setup processes, on macOS VS Code's open files; never `code --status`) and git status, assessed against the issue cache's facts (which include every session issue); no GitHub fetch. Rows and next actions from G2's `status_rows`. |
| CPU | 2–5 s | local | `psutil`. |

Labels the hub writes itself (dispatch, parking at `status-01b`, merge) go straight into the cache with `update_issue_labels_in_cache` (R-72). The Launch bot cycle shows its own label writes as replacement issues built from the dispatch records, without re-reading the cache; PR-health escalations show at the next `issue_cache` poll.

**Cost by scope** (D-04). The view mode never changes what is fetched from GitHub: the issue cache already holds every open issue (full refresh lists `state="open"` without label, assignee or count limits; verified mcp-workspace `cache.py` `_fetch_and_merge_issues`). Rule: cheap contributors (status, holds, links, label attention, priority) run for every row of the scope; expensive sources (PR health, Jenkins builds) cover only rows of the Active scope (`active` selector), whatever the mode. The `sessions` source is not scope-bound: it reads the whole sessions file every 10 s. Sizing case: 10 repos × 1,000 open issues = 10,000 rows in All.

### Cycles: launch toggles

- One toggle rule (D-28): a cycle covers a repo when its global toggle is on, the run has no `--no-launch`, and the repo's Show and its own per-repo toggle are on (per-repo toggles default on). The bot cycle also leaves out a repo without `executor_job_path` unless its `bot` is saved `true` (`cycle_repos`). After each full snapshot publish the engine compares each cycle's signature of that snapshot (over its repo set) with the previous one and requests a run when it changed (debounce 15 s, fixed minimum gap); the cycle's timer stays as a fallback (D-30).
- **Launch interactive**, for the enabled repos: on change, per-issue operations — cleanup, restart or launch — each re-assessed under the sessions lock; on the fallback timer, the full cleanup → restart → launch pass (`run_launch_cycle`). A closed session is acted on only after 5 min inactive, and deleted or restarted only where open windows can be checked (on macOS after asking `code --status` if needed; [details](../coordinator-vscodeclaude.md#detecting-open-windows)); capacity counts sessions still in their launch grace; failed issues back off.
- **Launch bot** runs one coordinator cycle (`workflows/coordinator`) on change and, while bot work is pending, on its timer, over all enabled repos, so the global dispatch order and the shared executor capacity hold, in the coordinator's order: per-repo capacity gate → issue cache / eligible issues → park (a natively blocked `status-02` issue is moved to `status-01b`, D-23, G6) → PR-health escalations → global sort → trust gate → dispatch. The hub runs it as `LaunchBotCycle` (`owner="hub"` on the dispatch lock) and logs on `mcp_coder.hub.bot`; a run skipped on the dispatch lock backs off.
- Both write one log line per launch (R-83).

### Concurrency with the CLI

Bot work runs in one of three modes (R-63): hub only; scheduled `mcp-coder coordinator --all` only (hub closed or Launch bot off); both.

- **One lock helper** (D-29) for all three locks below: MW2's `file_lock` (OS lock on a sidecar file, `msvcrt` / `fcntl`, released when the process dies; no PID or age-based takeover), reached through mcp_coder's `mcp_workspace` shim.
- **Dispatch lock**: `~/.mcp_coder/coordinator_dispatch.lock`, held for the duration of a coordinator cycle by both `mcp-coder coordinator` and the hub (taken inside `run_dispatch_cycle`, G6). A cycle that can't get the lock skips and logs it. This prevents double dispatch when both run. Hub close waits for a running bot cycle (`engine.stop()` joins it), so a started dispatch finishes its label write.
- **Same Windows user assumed**: the locks and caches live under `~/.mcp_coder` (`get_user_app_data_dir`), so they are shared only if the hub and the Jenkins agent running `mcp-coder coordinator --all` run as the same user. Only the coordinator cycle logs the lock path (the hub mutes that line) and no code compares the paths; check by hand.
- **"Both" mode caveat**: the scheduled job dispatches every configured repo; the hub's per-repo Launch bot toggle doesn't stop it.
- **Issue cache files** have no cross-process lock today (last writer wins), and the hub, the CLI and Jenkins jobs all write them. `get_all_cached_issues` loads, fetches over the network, then saves, so a lock alone is not enough: mcp-workspace W-2 reloads and merges under the lock before saving. Part of Phase 1.
- **Single instance** (N-05): `~/.mcp_coder/hub.lock` through the same helper; a second `mcp-coder hub` exits with a message.
- **Sessions file**: the hub serialises its own writers (the `interactive_launch` cycle, Open session, Force-delete session folder) with a process-local lock, taken before `DETECTION_LOCK`. There is no lock across processes; the hub is a single instance (`hub.lock`) and the only writer of the sessions file. The hub shows a duplicate session for one issue as dark red.

### UI thread budget

The UI thread renders; it does not compute row values, wait for workers or write files. Budget: per snapshot, UI work grows with the rows that changed, not with the row count; per paint, cell values are lookups. Target: no UI stall above 200 ms at 10,000 rows (UAT).

| Rule | What | Where |
|---|---|---|
| U1 Render-ready values | Once per snapshot, on the publish worker, right after the highlight stage: per row and column the text, the column's own colour (hex), a grey flag, the sort key, the filter values, the link text and the chip colour (`RowView.render`). `HubTreeModel.data()` and `CellDelegate` only look them up; the UI resolves hex, attention tints, `GREY` and palette colours through a cache. Tooltips and `refusal` stay lazy (read one at a time). | `hub/core/render.py`, `hub/ui/tree_model.py` |
| U2 Object reuse | After a full build, a row equal to the previous published row is the previous object; equal group nodes reuse the previous `groups` tuple. The UI infers "unchanged" only from identity (`is`). | `publish.reuse_previous` |
| U3 Model apply | `snapshot.groups is previous.groups`: no model work. Otherwise `dataChanged` for rows that are new objects; `layoutChanged` only when membership, a header row, the snapshot order or a value of the active sort column changed. | `HubTreeModel.apply_snapshot` |
| U4 Footer-only publishes | A successful `cpu` or `repo_alerts` poll republishes the previous rows and groups with a fresh envelope and footer. A full build runs instead when the global stale set or the pause state changed, a fact the rows read reached its stale deadline, or the last full build is 30 s old (contributors read `now`). `tick()` publishes in full when the registry, the intervals or the pause change. `rate_limit` is not footer-only (it drives the intervals). | `SourceRunner`, `HubEngine._publish`, `publish.footer_snapshot` |
| U5 Extensions | The tray repaints only when (worst level, tooltip) changes and diffs only new `rows`; the filter header repaints only when the filtered columns change. | `hub/ui/tray.py`, `hub/ui/filter_header.py` |
| U6 No file I/O | `SettingsStore.update` changes memory synchronously; the `hub-settings` writer thread writes `hub.json`, coalescing writes; `engine.stop()` flushes it. | `hub/core/settings.py` |
| U7 Verification | The stall logger logs each UI stall above 500 ms (200 ms while the `hub.log` / log-dock level is DEBUG) to `mcp_coder.hub.ui.stall`; gaps above 30 s (sleep / resume) are dropped. The record lists the UI-thread frames inside `app.exec()` (or the one line `UI at app.exec() (Qt/C++ or GIL wait)` when none runs), every non-idle `hub-*` stack in full and each idle `hub-*` thread (waiting in `Condition.wait` or an idle worker loop) as one line; one line per frame, innermost first, the text capped below the diagnostics `MAX_TEXT`, so a cut only drops outer frames. Before the stacks the record carries one `CPU over stall:` line: the CPU seconds of the UI and `hub-*` threads from detection to the end of the stall (psutil), largest first. Installed by `run_hub` only. Not covered: stalls during quit (`engine.stop()` joining the cycle workers), because the event loop has already ended and `engine.stop()` detaches the log handlers. At DEBUG, `HubTreeView` sums the wall and CPU time of the tree repaints and logs one summary per second of repaints (count, wall total and max, CPU total; `hub/ui/tree_view.py`), not one line per repaint. At DEBUG, `EnginePublish._publish` logs wall and CPU time of every `build_snapshot` run with the cached issue count. | `hub/ui/stall.py`, formatter `hub/core/stall_text.py`, `hub/ui/tree_view.py`, `hub/core/engine_publish.py` |
| U8 Python crossings | Every Qt → Python call takes the GIL, so a busy worker multiplies its cost. Per repaint the model answers one `multiData` per cell; `index()` checks bounds itself; `CellDelegate` (one `PAINT_ROLE` lookup) sits only on chip / link / "!" columns, every other cell paints in C++; `RowHeightDelegate` gives the row height tree-wide. `test_repaint_calls.py` bounds the count. `run_hub` lowers the GIL switch interval to 0.5 ms (`GIL_SWITCH_SECONDS`) and restores it on return. | `hub/ui/tree_model.py`, `hub/ui/delegate.py`, `hub/ui/app.py` |

Not done: moving the engine into a separate process. It would remove GIL contention between workers and the UI thread, but it serialises snapshots and actions and revises D-18; revisit only if the stall logger shows GIL contention as the cause.

## 5. Persistence

| What | Where | Why |
|---|---|---|
| Repos, Jenkins, `auto_merge`, `workspace_base` | `config.toml` (unchanged, hand-edited) | Source of truth stays as today. |
| Repo toggles, global toggles, view mode, filters, sort, column widths, geometry | `hub.json` in the user app data folder | The engine needs the toggles too (not only the UI), so not `QSettings`. One toggle schema (D-28): `repos.<name>` = `{show, interactive, bot}`, `launch` = `{interactive, bot}`; owned by H1a, entries registered by F1 / F4. Written by the `hub-settings` thread (U6). |
| Issue cache, PR cache, branch cache | mcp-workspace cache folder (unchanged) | Shared with CLI commands. |
| vscodeclaude sessions | existing sessions file (unchanged) | Shared with CLI commands. |
| Jenkins console logs | new log cache folder in the user app data folder | Shared with Jenkins watch. |
| Hub log | `logs/hub.log`, rotating, in the user app data folder | R-80. |
| Hub launch log | `logs/hub-launch.log`, rotating (1 MB × 3), in the user app data folder | Bot and launch lines only, at INFO. |

## 6. Logging

- `setup_logging` (mcp-coder-utils shim) configures levels and suppression; it only adds a plain `FileHandler`, so the hub adds its own `RotatingFileHandler` for `hub.log`.
- **Ring buffer:** `RingBufferHandler` (`hub/core/log_buffer.py`, Qt-free) keeps the last 2000 lines as sequence-numbered `LogLine`s. F6's log dock pulls newer lines with `snapshot_since` after one bridge `invoke` per burst. It filters by minimum level, text and "launches only" (`LAUNCH_LOGGERS` of `log_handlers.py`: `mcp_coder.hub.launch`, `mcp_coder.hub.bot`), copies lines and opens `hub.log` or its folder. A multi-line record shows its first line plus ` (+N lines)`, so every row stays one line high; its tooltip shows the full text, and copy and filter use the full text.
- **Launch log:** the `launch_file` handler writes `hub-launch.log` (1 MB × 3, `hub.log`'s line format). It is fixed at INFO, whatever `log.level`, and accepts only records of the `LAUNCH_LOGGERS` and their children, so the bot / launch lines survive a DEBUG-level `hub.log` rotation. A failed cycle run is logged on the cycle's own logger (its `log_name`, else the engine's), so a failed bot or launch run lands there too.
- **Runtime level (R-82):** setting the root logger level alone does not set the log level, for two reasons:
  - loggers with an explicit level ignore it;
  - the console handler has its own level.

  The rule (`set_log_level`):
  - only the `hub_file` and `log_buffer` handler levels are set to the chosen level;
  - every other root handler (the console, `launch_file`) keeps its level;
  - the root level is set to the minimum of the chosen level and those other handlers' levels, so `hub-launch.log` still gets INFO while the chosen level is WARNING.

  The file keeps what was already written. Choices: DEBUG / INFO / WARNING / ERROR, set from the log dock's level combo.
- **Start level:** the `hub_file` and `log_buffer` factories set their handler's level from `hub.json` `log.level`; `launch_file` starts at INFO. `run_hub` calls `set_log_level` right after `engine.start()`. An invalid saved value means INFO plus one warning. The saved level always wins for `hub.log` and the buffer; `--log-level` sets the console only.
- **Startup lines:** right after the saved level is applied, `run_hub` logs two INFO lines — mcp-coder version with Python and Qt, then `sys.prefix` and the mcp-coder install (editable with checkout HEAD, git install, or PyPI / wheel). Help → About shows the same data (`hub/core/about.py`).
- **Pinned loggers:** F4's four loggers (`mcp_coder.workflows.coordinator`, `…jenkins_operations.executor`, `…workflows.pr_health.checks`, `…workflow_utils.branch_linkage`) stay at WARNING whatever level is chosen. DEBUG or INFO in the dock does not show their lower records.
- **Buffer size:** a Jenkins outage (F2, one WARNING per 10 s) can push older lines out of the 2000-line buffer within hours. `hub.log` keeps everything.
- Launch logs of interactive sessions and Jenkins console logs stay where they are; the hub links to them.

## 7. Packaging and start

- Extra `hub = ["PySide6>=6.8"]` (D-10; 6.8+ for `QStyleHints.setColorScheme`). `mcp-coder hub` without it raises with an install hint, like the LangChain extras.
- `psutil` is already a dependency (vscodeclaude detection).
- mcp-workspace is installed unpinned from GitHub; changes there need no version bump in `pyproject.toml`.
- Start: `mcp-coder hub`. Autostart at login is out of scope.
- Flags only for "this run differs from saved settings" (D-26); persistent settings live in the dialog / `hub.json`. Global `--log-level` (exists); `--no-launch`: Launch interactive and Launch bot off for this run, not saved (H1b parses it into H1a's `HubOptions`, F1, F4 and F9 honour it); `--minimized`: start in the tray (F11). No `--repo`, `--settings`, `--headless` (D-27, D-31).

## 8. Testing

- `hub.core`: pytest, no display. Sources take injected fetch functions, so tests feed facts and check snapshots. `assess_row`, row selectors, filters, groupers, cycles' decisions and every column's text / colour / tooltip / sort key (pure functions in `hub/core/columns/`; `filter_values`) are table-driven tests.
- Front-end independence: one test drives the core with a minimal fake front end through the snapshot callback and `run_action` only.
- Shared fixtures: `tests/hub/builders.py` holds the snapshot builder, `tests/hub/fakes.py` the fake engine that delivers scripted snapshots and the fake action runner (H1a, Qt-free); the window over the fake engine lives in `tests/hub/ui/conftest.py` (H1b).
- Real-data probe (H1a): marker `hub_probe_integration`, excluded from the fast run and CI; builds one snapshot from the user's own issue cache, `labels.json`, config and sessions file and prints its rows, next actions and why-lines.
- `hub.ui`: `pytest-qt`, marker `hub_ui_integration`, excluded from the fast run. H1b: Qt's `QAbstractItemModelTester` over scripted snapshot sequences (rows added, removed, regrouped, dimmed); a 10,000-row generated snapshot within the time budget; one test that a snapshot emitted on a worker thread arrives on the UI thread (`qtbot.waitSignal`); smoke tests (window opens, a snapshot renders, an action is sent). Each feature step that adds a column, action, dialog or dock adds one `hub_ui_integration` test. No screenshot comparisons.
- Moved orchestration code keeps its existing tests; moves are pure refactors (no behaviour change).

## 9. Phase 2

Removals only:

- `mcp-coder vscodeclaude launch` / `status` and the `.bat` loop.

The scheduled `mcp-coder coordinator --all` job stays (D-32).

## 10. Risks

| Risk | Mitigation |
|---|---|
| GitHub rate limit with many repos, edge fetches and full PR health | Edges only for issues with non-zero counts; PR health served from final cache slots, non-final ones re-polled at a throttled rate (F3); Jenkins carries the fast polling; budget in the footer, polls stretch when low (W-4, R-109). |
| Moving coordinator logic out of `cli` breaks the scheduled job | The move (G1) is a pure refactor with existing tests; the CLI keeps its behaviour. G6's two stated changes (lock, gate) land as their own step. |
| Several writers on the cache files | Dispatch lock for dispatch; locked reload-merge-save in mcp-workspace (W-2). |
| Jenkins agent runs as another Windows user | Locks and caches under `~/.mcp_coder` would not be shared, and "both" mode could double-dispatch. No code compares the lock paths; check by hand before using "both" mode. |
| Cache schema bump (W-1, v2 → v3) | An install still on the old mcp-workspace forces a full refresh on every poll; update the hub machine and the Jenkins agents together. |
| PR-health checks write labels as they go | Read-only assessment split from escalation before the PR column. |
| Parallel feature issues conflict in shared files | Extension points (§3), including toolbar, menu, dock and row-selector registries: features add modules plus one registration line; nobody edits the main window. |
| 10,000 rows in view mode All freeze the UI | Expensive sources only for Active rows (§4); the tree model applies snapshots incrementally (insert / remove / `dataChanged` by key, no reset per snapshot); no widget per row; H1b tests 10,000 generated rows against a time budget. |
| Qt event loop vs. blocking library calls | All library calls on worker threads; the core has no Qt dependency to misuse. |
