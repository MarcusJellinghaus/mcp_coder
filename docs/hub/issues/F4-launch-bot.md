<!--
title: Hub: Launch bot — coordinator cycle with a shared dispatch lock
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, Coordinate, Jenkins]
step: F4
depends_on: [H1, G1, MW2, S1]
blocks: [F13, P2]
-->

**Blocked by** {{H1}}, {{G1}}, {{MW2}}, {{S1}}. Part of epic {{EPIC}} (step F4).

## Purpose

Bot work runs only in the scheduled `mcp-coder coordinator --all` job. After this issue the hub's **Launch bot** toggle runs the same coordinator cycle over the enabled repos, and a dispatch lock shared with `mcp-coder coordinator` keeps an issue from being dispatched twice. The scheduled job becomes optional: hub only, scheduled job only, or both.

## Scope

### The cycle (from G1's `workflows/coordinator`)

Today's `execute_coordinator_run` (`cli/commands/coordinator/commands.py`), which G1 moves out of `cli`:

1. Repo list from `[coordinator.repos.*]`; `get_dispatch_delay_seconds()`; one `JenkinsClient`.
2. `_collect_work`: per repo in config order — `load_repo_config` / `validate_repo_config`; capacity gate per executor job URL (`get_job_url`, `find_waiting_build`) before any GitHub call; `get_all_cached_issues(... cache_refresh_minutes)`; `_filter_eligible_issues` (exactly one `bot_pickup` label, no ignore label, no open blocker; natively blocked `status-02` → 01b, see the gate below); `_log_multiple_status_labels`; `check_pr_health` escalations re-filtered via `_apply_escalations` so 71 / 81 dispatch the same cycle.
3. Global sort by `_dispatch_sort_key` (`stage_index` over `PRIORITY_ORDER`, then config order).
4. Per item: skip busy jobs; label → `WORKFLOW_MAPPING`; `_recheck_after_delay` (sleeps the dispatch delay before the next attempt); `evaluate_body_trust` gate; `dispatch_workflow`; `update_issue_labels_in_cache(old, next_label)` (R-72); fail-fast on the first dispatch error.
5. `_log_skipped_issues`; rate limit → `log_rate_limit_stop`, cycle ends.

### Hub side

- `hub/core/cycles/launch_bot.py`: H1 `Cycle` (`toggle="bot"`, default 1 min — the scheduled job's `cron('* * * * *')` in AutoRunner's `mcpCoderCoordinatorWindows.groovy`; D-08 defaults in code). The engine runs it once per interval with all enabled repos (D-28: global Launch bot on, no `--no-launch`, repo Show and Launch bot on), and never two at once. One call to G1's `run_dispatch_cycle(repo_names=ctx.repos, …, stop=ctx.stop)`, so the global dispatch order and the shared executor capacity hold across repos, as with `coordinator --all`. `--no-launch` (D-26) empties the set for this run, toggle shown off, `hub.json` unchanged.
- Uses G1's `stop` event and `DispatchCycleResult.dispatches` (one record per dispatch) for the log lines.
- Stop: toggle off or hub close sets the stop event; a dispatch in progress (`start_job` → label write) always completes.
- Rate limit: the cycle ends as today; the next cycle waits until `reset_at`.
- After a cycle: the engine re-reads the issue cache files (no GitHub call), so dispatched labels and escalations show at once.
- Log: one line per dispatch (R-83), e.g. `bot: mcp_coder #518 implement → started` / `→ not started (no linked branch)` / `→ failed: <error>`; one line per skipped cycle.
- Toggles in H1's schema (D-28): `launch.bot` (global, in H1's `TOOLBAR_TOGGLES`) and `repos.<name>.bot` (per repo, in H1's `REPO_SETTINGS`); off by default. No key of F4's own; F4 doesn't depend on F1.
- **"Both" mode caveat** (R-63), shown in the Launch bot toggle's tooltip and in the docs: the scheduled `coordinator --all` job dispatches every configured repo; turning a repo's Launch bot off in the hub doesn't stop it.

### Dispatch gate: park natively blocked `status-02` issues (D-23)

- Today `_filter_eligible_issues` / `get_eligible_issues` (`cli/commands/coordinator/core.py`, ~line 139; in `workflows/coordinator` after G1) skips any issue with `ignore_reason(issue, ignore) is not None`. Change for `status-02:awaiting-planning` with an **open native blocker** (`has_open_blocker`) only: it is moved to `status-01b:analysed-awaiting-blocker` (S1) with one INFO log line (`bot: mcp_coder #518 blocked by #517 → status-01b`) instead of being skipped. An ignore label (`blocked`, `wait`, `Overview`, `Epic`) keeps today's meaning: skipped, never parked — it says nothing about incoming code changes. Held issues at other `bot_pickup` labels are skipped as today. Both paths apply it: the cached filter and the direct-fetch fallback (`get_eligible_issues`).
- Lives in the shared filter, so the hub's Launch bot and `mcp-coder coordinator` both apply it. Runs under the dispatch lock; the written label goes straight into the cache (R-72).
- Safety net next to S1's approval rule: catches issues blocked after approval and manual label changes, and approvals whose blocker check failed in the `/approve` Action.
- Targets from `labels.json` (D-09), not hard-coded: an issue at some label's `promotes_to` with an open native blocker moves to that label's `promotes_to_when_blocked` (today 02 → 01b).
- The filter is pure today; the write moves to the cycle (filter returns the issues to park, the cycle writes). A missing 01b label in a repo (`gh-tool define-labels` not run) → WARNING, issue skipped as today.

### Dispatch lock

- `workflows/coordinator/dispatch_lock.py`: `get_user_app_data_dir("mcp_coder") / "coordinator_dispatch.lock"` (= `~/.mcp_coder/…`), held for one whole cycle through MW2's `file_lock` (non-blocking, via mcp_coder's `mcp_workspace` shim, D-29). Taken inside the cycle entry, so `mcp-coder coordinator` (thin CLI wrapper after G1) and the hub both take it without separate code.
- Acquire non-blocking; held → skip the cycle with one INFO line naming the holder (owner `hub` / `coordinator`, pid and start time written into the lock file after acquiring, informational only). The OS releases the lock when a process dies: no PID or age-based takeover, so a live slow cycle is never robbed. Release in `finally`.
- **Same Windows user** (architecture §4): the lock is shared only if the hub and the Jenkins agent running `coordinator --all` use the same `~/.mcp_coder`. Both log the absolute lock path at INFO when a cycle starts or skips; F4's acceptance checks they match. If they don't, "both" mode is unsafe: note it in `docs/repository-setup/jenkins.md` and use one mode only.
- MW2's cache-file lock covers the cache writes of hub, CLI and Jenkins jobs; the dispatch lock only covers "who dispatches".

## Requirements covered

- R-60, R-61 Launch bot: per-repo and global toggle, remembered.
- R-63 Three modes; shared dispatch lock prevents double dispatch.
- R-72 Labels written by dispatch / escalation go straight into the cache.
- R-83 One log line per bot dispatch.
- R-106 (gate) a natively blocked `status-02` issue is parked at `status-01b` instead of skipped; ignore labels keep today's skip.

## Out of scope

- Launch interactive (F1); the repo settings dialog shell (H1).
- Removing or keeping the scheduled `mcp-coder coordinator --all` job (P2). No headless hub (D-27).
- Early cycle when a build frees an executor (possible later via F2's build-finished event).

## Acceptance criteria

- [ ] With Launch bot on, the hub dispatches exactly what `mcp-coder coordinator --all` would, for the enabled repos only (same eligibility, order, capacity gate, trust gate).
- [ ] Hub and `mcp-coder coordinator` started together: one dispatches, the other logs "lock held by …" and skips; test with two processes.
- [ ] After a holder process is killed, the next cycle gets the lock (OS release); a live holder's lock is never taken over.
- [ ] Hub and the Jenkins coordinator job log the same absolute dispatch-lock path (checked once on the real setup, noted in the PR); otherwise "both" mode is documented as unsafe.
- [ ] With `--no-launch` the hub dispatches nothing and takes no dispatch lock, whatever `hub.json` says; the saved toggles are unchanged after exit.
- [ ] Toggle off or hub close mid-cycle: no new dispatch starts; a started one finishes its label write.
- [ ] Dispatched issues show their new label without a GitHub read.
- [ ] One log line per dispatch with issue, workflow and outcome.
- [ ] A `status-02` issue with an open native blocker is moved to `status-01b` with one log line, by the hub and by `mcp-coder coordinator`; a `status-02` issue with only an ignore label (`blocked`, `wait`, …) is skipped as today, never parked; held issues at other labels are skipped as today.
- [ ] `mcp-coder coordinator` CLI behaviour and tests unchanged apart from the lock and the gate.
- [ ] One `hub_ui_integration` test: the global Launch bot toggle and the repo dialog's Launch bot entry on a scripted snapshot (H1 fixtures).

## Decisions

- D-01: three modes with a dispatch lock.
- D-97: the launch cycle is an H1 `Cycle`, not a source; the per-repo toggle is an H1 `REPO_SETTINGS` entry.
- D-23 (decided, B for now): the gate is the safety net; S1's approval sets 01b first; only open native blockers park.
- D-26: `--no-launch` turns Launch bot off for the run.
- D-28: one toggle rule and schema; one global cycle per interval over the enabled repos.
- D-29: dispatch lock through MW2's `file_lock`; same Windows user assumed.
- Interval default (1 min, matching the job's cron): confirm in analysis.

## Dependencies / references

- Read first: docs/hub/requirements.md (Repos and toggles, Refresh, Logs), docs/hub/architecture.md (§4 Launch toggles, Concurrency with the CLI), docs/hub/mcp-workspace-improvements.md (W-2), docs/hub/open-decisions.md (D-23).
- Code: `cli/commands/coordinator/{commands,core,workflow_constants}.py` (moved by G1), `workflows/pr_health/checks.py`, `jenkins_operations/executor.py` (`find_waiting_build`), `workflow_utils/issue_trust.py`, `utils/user_app_data.py`.
- Epic {{EPIC}}; depends on {{H1}}, {{G1}}, {{MW2}} (mcp-workspace), {{S1}} (the 01b label); blocks {{F13}}, {{P2}}.
