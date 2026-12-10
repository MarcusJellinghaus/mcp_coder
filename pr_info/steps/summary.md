# Summary — #1664 Hub: reconcile on change, replace the timed launch cycles

## Goal

The hub's launch work (Launch interactive, Launch bot) runs as timed batch cycles. Replace that with
**reconcile on change**: after every full snapshot publish the engine compares a small per-cycle
*signature* of the observed state with the previous one and, when it changed, requests a run.
Runs act only on the difference, guarded by **time-based safety rules** and a small per-issue
**queue with back-off**. Timers stay as a fallback.

Phase 1 changes vscodeclaude itself (CLI and hub): a closed session is restarted/deleted only after
it has been inactive for at least `INACTIVE_CONFIRM_SECONDS` (5 min), measured from an
`inactive_since` timestamp, no longer "seen inactive on two runs".

## Architectural / design changes

### 1. vscodeclaude time rule (phase 1, CLI and hub)
- New session-record field `inactive_since: NotRequired[str]` (ISO 8601 UTC). Written/cleared only by
  `apply_assessments` (via `stamp_inactive_since`); cleared by `update_session_pid(restarted_at=...)`
  (restart and both reopen branches). A new launch writes a fresh record without it.
  `run_launch_cycle` leaves the folders it restarted out of the stamping (their assessment predates
  the restart), so a restart is not re-stamped at once.
  `_store_with_defaults` does **not** fill it (read-only loaders must not stamp).
- `gather_signals` computes `DetectionSignals.inactive_seconds` =
  `min(age(inactive_since), age_seconds)` (`None` without a usable stamp) — the same "minimum of ages"
  rule as `_session_age_seconds`, so naive/aware timestamps are tolerated.
- `assess_transition` copies it into `Transition.inactive_seconds`; `guard_reason` holds back
  DELETE/RESTART while it is `None` or `< INACTIVE_CONFIRM_SECONDS`. The `.to_be_deleted` retry uses
  `guard_reason`, so it follows automatically. `last_active` / `prior_last_active` stay (flip log,
  audit, `--explain`) but no longer gate anything.
- `user_requested` (on `build_assessments` → `assess_session` → `decide` → `guard_reason`) skips only
  the time guard; the hub's reopen passes it. `reopen_copy` drops its `last_active=False` line;
  `clear_session_last_active` is removed.
- Audit: `apply_assessments` is split into `stamp_inactive_since` and `append_assessment_audit`; a run
  block is appended only when the run changed state (acted or stamped/cleared a stamp).

### 2. Engine run requests (phase 2)
- `ItemState.requested_at` (coalesced: the earliest pending request is kept).
- `scheduler.due()` also starts a cycle with a pending request once
  `now >= max(requested_at + DEBOUNCE, last_started + min_gap)`; a `None` interval or a rate-limit
  pause holds it. `DEBOUNCE` = 15 s; `min_gap` is an optional cycle attribute (default `DEBOUNCE`),
  fixed, never stretched by the budget policy. `tick()` stays the only start path.
- `ItemState.last_timer_run`: the fallback timer counts from the last timer run, not from
  `last_started`, so requested runs never postpone the full fallback pass.
- A run that starts clears the request; a request while running stays and yields one follow-up run;
  a request without a context (`--no-launch`, toggles off, no repos) stays pending.
- `CycleContext.requested: bool` tells a requested run from a timer (fallback) run.
- New optional protocol `TriggeredCycle` (`signature(snapshot, repos, registry) -> object`; `repos` is
  the cycle's `cycle_repos(...)`, so a signature covers only the repos the cycle acts on). In the
  **full-build branch** of `HubEngine._publish` the engine computes
  `(repos, cycle.signature(snapshot, repos, registry))`
  per triggered cycle and calls `CycleRunner.request` when it differs from the previous one.
  `cycle_repos` in the signature makes settings/toggle changes trigger at the same single point;
  footer-only publishes never trigger. The first publish only records the signature.
- Signatures are built from the **published snapshot**: the interactive cycle projects the
  engine-derived `STATUS_ROWS` global fact (`repo, number, folder, kind` per row — `kind` is the
  decided `SessionAction` or the launch-preview kind), so its own facts (`LAUNCH_OUTCOMES`,
  `LAUNCH_CAPACITY`) and bookkeeping fields never enter it. The bot projects the status labels and
  open-blocker flag of the `snapshot.issues` of its repos.

### 3. Interactive reconciler (phase 3)
- Timer run = fallback = today's full `run_launch_cycle` (housekeeping: `.to_be_deleted` retry, orphan
  warnings), unchanged except for the audit rule and its capacity: `current_count` uses the shared
  grace-aware `occupied_count` (`workflows/vscodeclaude/assessment.py`) + `len(restarted)`, so a
  timer run right after a requested launch does not over-launch.
- Requested run = per-issue operations planned by the pure `plan_ops` (new
  `hub/core/cycles/interactive_plan.py`) from `STATUS_ROWS`: `cleanup` (DELETE / REMOVE_MISSING),
  `restart` (RESTART), `launch` (`create` / `create_untrusted` without any session row for the key).
  Each operation takes `SESSIONS_LOCK`, re-assesses its one session with `DETECTION_LOCK` held only
  around `build_assessments`, and acts through the existing vscodeclaude functions:
  `cleanup_session` (extracted from `cleanup_stale_sessions`), `restart_closed_sessions({folder: a})`,
  `process_eligible_issues(all_cached_issues=[issue])`.
- Safety: per-issue gap = the re-assessment's `signals.within_grace` (age since
  `max(started_at, restarted_at)` < `LAUNCH_GRACE_SECONDS`, so user launches/reopens are covered);
  capacity = the shared `occupied_count` over a fresh assessment of **all** sessions (active or
  within grace count as occupied); restarts stay capacity-ungated; failures get exponential back-off
  per issue (dict on the cycle instance) and a `skipped` outcome (step 8, requested path). Step 9:
  the timer path honours the back-off too (`run_launch_cycle(skip_issues=...)`: no restart/launch
  for those issues) and updates it from
  its own outcomes for the expired keys it retried (failure renews, success clears, capacity keeps);
  an expired back-off makes the cycle due (`due(wakes=...)` from the cycle's `wake_at()`), as a
  requested run.
- Outcomes accumulate per issue on the cycle instance and expire after 2 × the cycle interval (below
  the 3 × `STALE_FACTOR` staleness); `LAUNCH_CAPACITY` is emitted with `now` on every run.
- Interactive `min_gap` = `LAUNCH_GRACE_SECONDS` (phase 2 over-launch guard).

### 4. Bot trigger (phase 4)
- `LaunchBotCycle` becomes a `TriggeredCycle`. Its signature and pending check cover only the issues
  of the bot-enabled repos (`ctx.repos` / the engine's `cycle_repos`), so a shown repo with `bot` off
  neither triggers nor keeps the timer dispatching. Requested runs always dispatch. Timer runs (1 min,
  as today) dispatch only while bot work is pending (an open issue of a bot repo carrying a
  `WORKFLOW_MAPPING` label or `status-10:pr-created`) and no lock-skip back-off is running; otherwise
  they return the previous `BOT_SUMMARY`. A lock-skipped run sets an exponential back-off (1 → 8 min).
- `run_dispatch_cycle`, its own `get_all_cached_issues` read and the dispatch lock are unchanged (D-01).

### 5. Docs (phase 5)
D-28, `docs/hub/architecture.md` (§3 Cycles row, §4 "Cycles: launch toggles"), a new decision entry
in `docs/hub/open-decisions.md`, interval-free texts (`LAUNCHES_NEXT_CYCLE`, `attention.py`,
`hub-memory-and-settings.md`, `coordinator-vscodeclaude.md`).

## Defaults in code (D-08)
| Constant | Value | Where |
|---|---|---|
| `INACTIVE_CONFIRM_SECONDS` | 300 s (> `LAUNCH_GRACE_SECONDS` = 60 s) | `workflows/vscodeclaude/assessment_layers.py` |
| `DEBOUNCE` | 15 s | `hub/core/scheduler.py` |
| interactive `min_gap` | `LAUNCH_GRACE_SECONDS` | `hub/core/cycles/interactive_launch.py` |
| per-issue back-off | 1 min × 2^(failures−1), max 30 min | `hub/core/cycles/interactive_plan.py` |
| bot lock-skip back-off | 1 min × 2^(skips−1), max 8 min | `hub/core/cycles/launch_bot.py` |
| fallback intervals | unchanged: interactive 3 min, bot 1 min | cycles |

## Files

### Created
- `src/mcp_coder/hub/core/cycles/interactive_plan.py` — pure `plan_ops`, back-off.
- `tests/hub/core/cycles/test_interactive_plan.py`
- `tests/hub/core/cycles/test_interactive_reconcile.py`

### Modified (source)
- `src/mcp_coder/workflows/vscodeclaude/types.py` — `inactive_since`, `DetectionSignals.inactive_seconds`, `Transition.inactive_seconds`, `_flatten`.
- `src/mcp_coder/workflows/vscodeclaude/detection.py` — `gather_signals`.
- `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py` — time guard, `user_requested`, `CONFIRMING_REASON` text.
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` — `user_requested`, stamping, audit split, `occupied_count`.
- `src/mcp_coder/workflows/vscodeclaude/sessions.py` — `update_session_pid` clears the stamp; `clear_session_last_active` removed.
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py` — `reopen_copy`, no more clear call.
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py` — `cleanup_session` extracted.
- `src/mcp_coder/workflows/vscodeclaude/cycle.py` — audit only on change; restarted folders not stamped; grace-aware `current_count`; `skip_issues`.
- `src/mcp_coder/workflows/vscodeclaude/__init__.py` — docstring.
- `src/mcp_coder/hub/core/actions/sessions.py` — reopen passes `user_requested=True`.
- `src/mcp_coder/hub/core/scheduler.py` — `DEBOUNCE`, `ItemState.requested_at` / `last_timer_run`, `due(min_gaps=..., wakes=...)`.
- `src/mcp_coder/hub/core/engine_cycles.py` — `request`, `min_gaps`, `wake_at` wakes, `requested` set on the context (`dataclasses.replace`).
- `src/mcp_coder/hub/core/engine.py` — signature check in `_publish` (`_request_changed`).
- `src/mcp_coder/hub/core/cycles/base.py` — `CycleContext.requested`, `TriggeredCycle`.
- `src/mcp_coder/hub/core/interactive.py` — `sessions_lock` (per-operation `SESSIONS_LOCK` with stop polling).
- `src/mcp_coder/hub/core/cycles/interactive_launch.py` — signature, `min_gap`, requested-run path, outcome accumulation.
- `src/mcp_coder/hub/core/cycles/launch_bot.py` — signature, pending check, timer skip, lock back-off.
- `src/mcp_coder/hub/core/assess/interactive_session.py`, `src/mcp_coder/hub/core/assess/attention.py` — texts.
- `vulture_whitelist.py` — only if vulture flags a new protocol member.

### Modified (tests)
- `tests/workflows/vscodeclaude/`: `test_assessment_layers.py`, `test_assessment_hold.py`, `test_cleanup.py`, `test_session_reopen.py`, `test_assessment_orchestration.py`, detection tests (`gather_signals`), cycle tests (`run_launch_cycle`).
- `tests/hub/conftest.py` (`FakeTriggeredCycle`).
- `tests/hub/core/`: `test_scheduler.py`, `test_engine_cycles.py`, `test_interactive.py`, `cycles/test_interactive_launch.py`, `cycles/test_launch_bot.py`, `actions/test_sessions_reopen.py`, `assess/test_attention.py`, `assess/test_interactive_session.py`.

### Modified (docs)
- `docs/coordinator-vscodeclaude.md`, `docs/hub/architecture.md`, `docs/hub/open-decisions.md`,
  `docs/hub/data-inventory/session.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`.

## Steps
| Step | Phase | Content |
|---|---|---|
| 1 | 1 | Time rule: `inactive_since`, signals/transition field, guard, `user_requested`, stamping |
| 2 | 1 | Reopen migration, phase 1 texts and docs |
| 3 | 2 | Engine run requests: `requested_at`, `due()`, `CycleRunner.request`, `CycleContext.requested` |
| 4 | 2 | Change signatures in `_publish`; interactive signature + `min_gap` |
| 5 | 3 | Extract `cleanup_session` |
| 6 | 3 | Split stamping from audit; audit only on change; restarted folders not stamped; grace-aware `occupied_count` for `run_launch_cycle` |
| 7 | 3 | Pure planner: `plan_ops`, back-off |
| 8 | 3 | Interactive requested-run path (per-issue ops, queue, outcomes); back-off on the requested path |
| 9 | 3 | Back-off on the timer path (`skip_issues`, settlement); wake on back-off expiry (`due(wakes=...)`, `wake_at`) |
| 10 | 4 | Bot trigger |
| 11 | 5 | Docs and texts |
