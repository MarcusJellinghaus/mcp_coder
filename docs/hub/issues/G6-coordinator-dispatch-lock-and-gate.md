<!--
title: Coordinator: dispatch lock and park-at-01b gate
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, Coordinate, Jenkins]
step: G6
depends_on: [G1, MW2, S1]
blocks: [F4, F13]
-->

**Blocked by** {{G1}}, {{MW2}}, {{S1}}. Part of epic {{EPIC}} (step G6).

## Purpose

Two changes to `mcp-coder coordinator` itself, before the hub runs it. First, a dispatch lock: once the hub's Launch bot ({{F4}}) and the scheduled `coordinator --all` job can both run, nothing stops them dispatching the same issue twice. Second, the safety net of D-23: a `status-02` issue with an open native blocker is skipped today and dispatched to planning as soon as the blocker closes, on an analysis made before the blocker's code landed. After this issue every coordinator cycle holds a shared lock and parks such issues at `status-01b:analysed-awaiting-blocker` (S1). Both work for the scheduled job at once, without the hub; {{F4}} gets them by calling the same cycle.

## Scope

Both changes live in `workflows/coordinator` (G1), inside `run_dispatch_cycle`, so the CLI and the hub share them without separate code.

### Dispatch gate: park natively blocked `status-02` issues (D-23)

- **Behaviour change (stated; reason: D-23 safety net)** in `_filter_eligible_issues` / `get_eligible_issues`, which today skip every held issue. Change for an issue at a label's `promotes_to` (today `status-02:awaiting-planning`) with an **open native blocker** (`has_open_blocker`) only: it is moved to that label's `promotes_to_when_blocked` (`status-01b`, S1, D-09) with one INFO log line (`coordinator: mcp_coder #518 blocked by #517 → status-01b`) instead of being skipped. An ignore label (`blocked`, `wait`, `Overview`, `Epic`) keeps today's meaning: skipped, never parked — it says nothing about incoming code changes. Held issues at other `bot_pickup` labels are skipped as today. Both paths apply it: the cached filter and the direct-fetch fallback (`get_eligible_issues`).
- Catches issues blocked after approval, manual label changes, and approvals whose blocker check failed in the `/approve` Action (S1 falls back to 02).
- The filter stays pure: it returns the issues to park, the cycle writes the label the way `dispatch_workflow` writes its labels and patches the cache (`update_issue_labels_in_cache`, R-72), under the dispatch lock. A missing 01b label in a repo (`gh-tool define-labels` not run) → WARNING, issue skipped as today.
- `DispatchCycleResult` gains one record per parked issue, next to the dispatch records, for {{F4}}'s log lines.

### Dispatch lock

- `workflows/coordinator/dispatch_lock.py`: `get_user_app_data_dir("mcp_coder") / "coordinator_dispatch.lock"` (= `~/.mcp_coder/…`), held for one whole cycle through MW2's `file_lock` (non-blocking, via mcp_coder's `mcp_workspace` shim, D-29; the shim export is added by whichever of G6 and {{H1b}} merges first). **Behaviour change for `mcp-coder coordinator` (stated; reason: no double dispatch in "both" mode, R-63).**
- Acquire non-blocking; held → skip the cycle with one INFO line naming the holder (owner `hub` / `coordinator`, pid and start time written into the lock file after acquiring, informational only); exit code 0, as a cycle with nothing to do. `DispatchCycleResult` carries the skip and the holder ({{F4}}'s footer). The OS releases the lock when a process dies: no PID or age-based takeover, so a live slow cycle is never robbed. Release in `finally`.
- **Same Windows user** (architecture §4): the lock is shared only if the hub and the Jenkins agent running `coordinator --all` use the same `~/.mcp_coder`. Every cycle logs the absolute lock path at INFO when it starts or skips. If the hub machine's and the agent's paths differ, "both" mode is unsafe: note it in `docs/repository-setup/jenkins.md` and use one mode only.
- MW2's cache-file lock covers the cache writes of hub, CLI and Jenkins jobs; the dispatch lock only covers "who dispatches".

### Docs

`docs/coordinator-vscodeclaude.md` (gate, lock, skip line), `docs/repository-setup/jenkins.md` (lock path, same Windows user).

## Requirements covered

- R-63 (prerequisite) shared dispatch lock prevents double dispatch.
- R-72 the parked label goes straight into the cache.
- R-106 (gate) a natively blocked `status-02` issue is parked at `status-01b` instead of skipped; ignore labels keep today's skip.

## Out of scope

- The hub's Launch bot cycle, toggles, footer, log lines: {{F4}}.
- Removing or keeping the scheduled job: P2.

## Acceptance criteria

- [ ] A `status-02` issue with an open native blocker is moved to `status-01b` with one log line by `mcp-coder coordinator`; a `status-02` issue with only an ignore label is skipped as today, never parked; held issues at other labels are skipped as today. Targets come from `promotes_to` / `promotes_to_when_blocked`.
- [ ] Two `mcp-coder coordinator` processes started together: one dispatches, the other logs "lock held by …" and skips with exit 0; test with two processes.
- [ ] After a holder process is killed, the next cycle gets the lock (OS release); a live holder's lock is never taken over.
- [ ] The scheduled job's log and a local run show the absolute dispatch-lock path; checked once on the real setup, noted in the PR.
- [ ] `DispatchCycleResult` reports parked issues and a lock skip with its holder.
- [ ] `mcp-coder coordinator` behaviour and tests unchanged apart from the lock and the gate.
- [ ] tach, lint-imports, pylint, mypy, pytest pass.

## Decisions

- D-23 (decided, B for now): S1's approval sets 01b first; this gate is the safety net; only open native blockers park.
- D-09: targets from `labels.json`. D-29: lock through MW2's `file_lock`, same Windows user assumed. D-01: three modes with a dispatch lock.

## Dependencies / references

- Read first: docs/hub/architecture.md (§4 Concurrency with the CLI), docs/hub/open-decisions.md (D-23, D-29), docs/hub/mcp-workspace-improvements.md (W-2).
- Code: `workflows/coordinator/{core,cycle}.py` (G1), `workflow_utils/issue_helpers.py` (`has_open_blocker`, `ignore_reason`), `utils/user_app_data.py`.
- Epic {{EPIC}}; depends on {{G1}}, {{MW2}}, {{S1}} (the 01b label, `promotes_to_when_blocked`); blocks {{F4}}, {{F13}}.
