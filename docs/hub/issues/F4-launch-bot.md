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

Bot work runs only in the scheduled `mcp-coder coordinator --all` job. After this issue the hub's **Launch bot** toggle runs the same coordinator cycle, per repo, and a dispatch lock shared with `mcp-coder coordinator` keeps an issue from being dispatched twice. The scheduled job becomes optional: hub only, scheduled job only, or both.

## Scope

### The cycle (from G1's `workflows/coordinator`)

Today's `execute_coordinator_run` (`cli/commands/coordinator/commands.py`), which G1 moves out of `cli`:

1. Repo list from `[coordinator.repos.*]`; `get_dispatch_delay_seconds()`; one `JenkinsClient`.
2. `_collect_work`: per repo in config order — `load_repo_config` / `validate_repo_config`; capacity gate per executor job URL (`get_job_url`, `find_waiting_build`) before any GitHub call; `get_all_cached_issues(... cache_refresh_minutes)`; `_filter_eligible_issues` (exactly one `bot_pickup` label, no ignore label, no open blocker; held `status-02` → 01b, see the gate below); `_log_multiple_status_labels`; `check_pr_health` escalations re-filtered via `_apply_escalations` so 71 / 81 dispatch the same cycle.
3. Global sort by `_dispatch_sort_key` (`stage_index` over `PRIORITY_ORDER`, then config order).
4. Per item: skip busy jobs; label → `WORKFLOW_MAPPING`; `_recheck_after_delay` (sleeps the dispatch delay before the next attempt); `evaluate_body_trust` gate; `dispatch_workflow`; `update_issue_labels_in_cache(old, next_label)` (R-72); fail-fast on the first dispatch error.
5. `_log_skipped_issues`; rate limit → `log_rate_limit_stop`, cycle ends.

### Hub side

- `hub/core/cycles/launch_bot.py`: H1 `Cycle` (default 10 min, the scheduled job's interval that the Jenkins watch's stuck rule assumes; D-08 defaults in code), runs only with the global toggle on and `CycleContext.options.no_launch` false (`mcp-coder hub --no-launch`, D-26: off for this run, toggle shown off, `hub.json` unchanged); `enabled_for(repo)` = **Show** and **Launch bot** on. The engine never runs two at once.
- Needs from G1's cycle entry (add there if missing, no behaviour change for the CLI): a repo list argument, a stop event checked between dispatches (in place of the bare `sleep`), and a structured result per dispatch (issue, repo, workflow, `DispatchResult`, error) instead of only log lines.
- Stop: toggle off or hub close sets the stop event; a dispatch in progress (`start_job` → label write) always completes.
- Rate limit: the cycle ends as today; the next cycle waits until `reset_at`.
- After a cycle: the engine re-reads the issue cache files (no GitHub call), so dispatched labels and escalations show at once.
- Log: one line per dispatch (R-83), e.g. `bot: mcp_coder #518 implement → started` / `→ not started (no linked branch)` / `→ failed: <error>`; one line per skipped cycle.
- Toggles in `hub.json` under F4's own key: `{"launch_bot": {"enabled": false, "repos": {"<name>": false}}}`; off by default. Global toggle next to the filters (H1 toolbar registration); per-repo Launch bot registered in H1's `REPO_SETTINGS` (H1 builds the dialog shell, so F4 doesn't depend on F1).

### Dispatch gate: park held `status-02` issues (D-23)

- Today `_filter_eligible_issues` / `get_eligible_issues` (`cli/commands/coordinator/core.py`, ~line 139; in `workflows/coordinator` after G1) skips any issue with `ignore_reason(issue, ignore) is not None`. Change for `status-02:awaiting-planning` only: a held issue is moved to `status-01b:analysed-awaiting-blocker` (S1) with one INFO log line (`bot: mcp_coder #518 held by #517 → status-01b`) instead of being skipped. Held issues at other `bot_pickup` labels are skipped as today.
- Lives in the shared filter, so the hub's Launch bot and `mcp-coder coordinator` both apply it. Runs under the dispatch lock; the written label goes straight into the cache (R-72).
- Safety net next to S1's approval rule: catches issues blocked after approval and manual label changes.
- The filter is pure today; the write moves to the cycle (filter returns the issues to park, the cycle writes). A missing 01b label in a repo (`gh-tool define-labels` not run) → WARNING, issue skipped as today.

### Dispatch lock

- `workflows/coordinator/dispatch_lock.py`: lock file `get_user_app_data_dir("mcp_coder") / "coordinator_dispatch.lock"`, held for one whole cycle. Taken inside the cycle entry, so `mcp-coder coordinator` (thin CLI wrapper after G1) and the hub both take it without separate code.
- Acquire: create exclusively (`os.open(O_CREAT | O_EXCL)`), write JSON `{pid, owner: "hub" | "coordinator", started_at}`. Held → skip the cycle with one INFO line naming the holder. Stale (pid not alive per `psutil.pid_exists`, or older than 60 min) → take over with a WARNING. Release in `finally`.
- If MW2's mcp-workspace release exposes its file-lock helper, use that via the `mcp_workspace_github` shim instead of the hand-written lock; never import `mcp_workspace` directly.
- MW2's cache-file lock covers the cache writes of hub, CLI and Jenkins jobs; the dispatch lock only covers "who dispatches".

## Requirements covered

- R-60, R-61 Launch bot: per-repo and global toggle, remembered.
- R-63 Three modes; shared dispatch lock prevents double dispatch.
- R-72 Labels written by dispatch / escalation go straight into the cache.
- R-83 One log line per bot dispatch.
- R-106 (gate) a held `status-02` issue is parked at `status-01b` instead of skipped.

## Out of scope

- Launch interactive (F1); the repo settings dialog shell (H1).
- Removing or keeping the scheduled `mcp-coder coordinator --all` job (P2). No headless hub (D-27).
- Early cycle when a build frees an executor (possible later via F2's build-finished event).

## Acceptance criteria

- [ ] With Launch bot on, the hub dispatches exactly what `mcp-coder coordinator --all` would, for the enabled repos only (same eligibility, order, capacity gate, trust gate).
- [ ] Hub and `mcp-coder coordinator` started together: one dispatches, the other logs "lock held by …" and skips; test with two processes.
- [ ] A lock left by a killed process is taken over with a WARNING.
- [ ] With `--no-launch` the hub dispatches nothing and takes no dispatch lock, whatever `hub.json` says; the saved toggles are unchanged after exit.
- [ ] Toggle off or hub close mid-cycle: no new dispatch starts; a started one finishes its label write.
- [ ] Dispatched issues show their new label without a GitHub read.
- [ ] One log line per dispatch with issue, workflow and outcome.
- [ ] A held `status-02` issue (ignore label or open native blocker) is moved to `status-01b` with one log line, by the hub and by `mcp-coder coordinator`; held issues at other labels are skipped as today.
- [ ] `mcp-coder coordinator` CLI behaviour and tests unchanged apart from the lock and the gate.

## Decisions

- D-01: three modes with a dispatch lock.
- D-97: the launch cycle is an H1 `Cycle`, not a source; the per-repo toggle is an H1 `REPO_SETTINGS` entry.
- D-23 (decided, B for now): the gate is the safety net; S1's approval sets 01b first.
- D-26: `--no-launch` turns Launch bot off for the run.
- Interval default (10 min) and stale-lock age (60 min): confirm in analysis.

## Dependencies / references

- Read first: docs/hub/requirements.md (Repos and toggles, Refresh, Logs), docs/hub/architecture.md (§4 Launch toggles, Concurrency with the CLI), docs/hub/mcp-workspace-improvements.md (W-2), docs/hub/open-decisions.md (D-23).
- Code: `cli/commands/coordinator/{commands,core,workflow_constants}.py` (moved by G1), `workflows/pr_health/checks.py`, `jenkins_operations/executor.py` (`find_waiting_build`), `workflow_utils/issue_trust.py`, `utils/user_app_data.py`.
- Epic {{EPIC}}; depends on {{H1}}, {{G1}}, {{MW2}} (mcp-workspace), {{S1}} (the 01b label); blocks {{F13}}, {{P2}}.
