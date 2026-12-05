<!--
title: Hub: Launch bot — coordinator cycle in the hub
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, Coordinate, Jenkins]
step: F4
depends_on: [H1a, G6]
blocks: [P2]
-->

**Blocked by** {{H1a}}, {{G6}}. Part of epic {{EPIC}} (step F4).

## Purpose

Bot work runs only in the scheduled `mcp-coder coordinator --all` job. After this issue the hub's **Launch bot** toggle runs the same coordinator cycle over the enabled repos. {{G6}}'s dispatch lock keeps the hub and the scheduled job from dispatching an issue twice, and its gate parks natively blocked `status-02` issues for both. The scheduled job becomes optional: hub only, scheduled job only, or both.

## Scope

Reuse G1's `run_dispatch_cycle` (`workflows/coordinator`) with {{G6}}'s lock and gate inside, unchanged: eligibility, capacity gate, PR-health escalations, dispatch order, trust gate, cache label writes (R-72). New in this step: the hub side below.

- `hub/core/cycles/launch_bot.py`: {{H1a}} `Cycle` (`toggle="bot"`, default 1 min — the scheduled job's `cron('* * * * *')` in AutoRunner's `mcpCoderCoordinatorWindows.groovy`; D-08 defaults in code). The engine runs it once per interval with all enabled repos (D-28: global Launch bot on, no `--no-launch`, repo Show and Launch bot on), and never two at once. One call to `run_dispatch_cycle(repo_names=ctx.repos, …, stop=ctx.stop)`, so the global dispatch order and the shared executor capacity hold across repos, as with `coordinator --all`. `--no-launch` (D-26) empties the set for this run, toggle shown off, `hub.json` unchanged.
- Stop: toggle off or hub close sets the stop event; a dispatch in progress (`start_job` → label write) always completes.
- Rate limit: the cycle ends as today; the next cycle waits until `reset_at`.
- After a cycle: the engine re-reads the issue cache files (no GitHub call), so dispatched, parked and escalated labels show at once.
- Log (R-83), logger `mcp_coder.hub.launch`: one line per `DispatchCycleResult` record, e.g. `bot: mcp_coder #518 implement → started` / `→ not started (no linked branch)` / `→ failed: <error>` / `→ parked at status-01b (blocked by #517)`; one line per skipped cycle.
- Footer segment `hub/core/footer/launch_bot.py`: last cycle run (time, result) and, when skipped, the dispatch-lock holder from `DispatchCycleResult` ("lock held by coordinator").
- Toggles in {{H1a}}'s schema (D-28): `launch.bot` (global, in `TOOLBAR_TOGGLES`) and `repos.<name>.bot` (per repo, in `REPO_SETTINGS`); off by default. No key of F4's own; F4 doesn't depend on F1.
- **"Both" mode caveat** (R-63), shown in the Launch bot toggle's tooltip and in the docs: the scheduled `coordinator --all` job dispatches every configured repo; turning a repo's Launch bot off in the hub doesn't stop it.

## Requirements covered

- R-60, R-61 Launch bot: per-repo and global toggle, remembered.
- R-63 Three modes (the lock is {{G6}}'s).
- R-72 Labels written by dispatch / escalation / parking show without a GitHub read.
- R-83 One log line per bot dispatch.

## Out of scope

- Dispatch lock and park-at-01b gate: {{G6}}.
- Launch interactive (F1); the repo settings dialog ({{H1b}}).
- Removing or keeping the scheduled job (P2). No headless hub (D-27).
- Early cycle when a build frees an executor (possible later via F2's build-finished event).

## Acceptance criteria

- [ ] With Launch bot on, the hub dispatches exactly what `mcp-coder coordinator --all` would, for the enabled repos only (same eligibility, order, capacity gate, trust gate, gate and lock).
- [ ] Hub and `mcp-coder coordinator` started together: one dispatches, the other skips; the hub's footer names the holder.
- [ ] With `--no-launch` the hub dispatches nothing and takes no dispatch lock, whatever `hub.json` says; the saved toggles are unchanged after exit.
- [ ] Toggle off or hub close mid-cycle: no new dispatch starts; a started one finishes its label write.
- [ ] Dispatched and parked issues show their new label without a GitHub read.
- [ ] One log line per dispatch, park and skipped cycle.
- [ ] Unit tests: cycle with injected `run_dispatch_cycle` (repo set and stop event passed through; records become log lines and footer state).
- [ ] One `hub_ui_integration` test: the global Launch bot toggle and the repo dialog's Launch bot entry on a scripted snapshot ({{H1b}} fixtures).

## Decisions

- D-01: three modes with a dispatch lock ({{G6}}).
- D-97: the launch cycle is a `Cycle`, not a source; the per-repo toggle is a `REPO_SETTINGS` entry.
- D-26: `--no-launch` turns Launch bot off for the run.
- D-28: one toggle rule and schema; one global cycle per interval over the enabled repos.
- Interval default (1 min, matching the job's cron): confirm in analysis.

## Dependencies / references

- Read first: docs/hub/requirements.md (Repos and toggles, Refresh, Logs), docs/hub/architecture.md (§4 Launch toggles, Concurrency with the CLI).
- Code: `workflows/coordinator` (G1, G6), `workflows/pr_health/checks.py`.
- Epic {{EPIC}}; depends on {{H1a}}, {{G6}} (and G1, MW2, S1 through it); blocks {{P2}}.
