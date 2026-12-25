# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

pr_info/steps/step_4.md:42 — low — The save runs in `finally`, and `save_run_budget` only catches `OSError` (step_3.md:73). Any other exception from `get_rate_limit_status()` or from building the JSON would replace the original error and change the exit code. The issue requires that a failed save changes neither the exit code nor the original error. Either guard the whole save call or state why an `OSError` guard is enough.

pr_info/steps/step_3.md:63 — low — In the `skip_until` pseudocode, the budget reason is built from `low` (`name`, `remaining`, `limit`) on every path. `low` is `None` when no record is known, so a literal implementation fails. Build the reason only when a budget time was added.

pr_info/steps/step_3.md:43 — low — The plan adds a new local `_utc` and a new `RATE_LIMIT_PAUSE`. Both copy the hub's `as_utc` (`hub/core/engine_actions.py`) and `RATE_LIMIT_PAUSE` (`hub/core/engine_publish.py`). They could move to `workflow_utils/rate_budget.py` with the other shared rules, so the hub and the coordinator share one copy. Otherwise state that the copy is deliberate, since the issue lists only `stretch_factor`, `lowest_ratio` and `COUNTED_RESOURCES` for the move.

pr_info/steps/step_1.md:55 — low — Acceptance criterion "the footer shows the pause and no budget segment" is covered only by two separate renderer tests (`render_rate_limit` → `None`, and the pause in `render_engine_state`). Add one parametrized case that renders both segments from the same snapshot (pause set, `core` 3 988/5 000), so the criterion is checked as stated.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 42), make the save in `finally` unable to replace the original error or change the exit code: wrap the whole `save_run_budget(...)` call (including `get_rate_limit_status()` and JSON building) in a broad `except Exception` that logs and continues. Say in the step that a failed save changes neither the exit code nor the original error, and add a test where `get_rate_limit_status()` raises a non-OSError.
- In pr_info/steps/step_3.md (around line 63), fix the `skip_until` pseudocode so the budget reason (`low.name`, `low.remaining`, `low.limit`) is built only when a budget time was added, i.e. when `low` is not None. Add a test for the case where no record is known.
- In pr_info/steps/step_3.md (around line 43), drop the new local `_utc` and `RATE_LIMIT_PAUSE` copies. Plan to move `as_utc` (from hub/core/engine_actions.py) and `RATE_LIMIT_PAUSE` (from hub/core/engine_publish.py) into workflow_utils/rate_budget.py with the other shared rules, and have both the hub and the coordinator import them from there.
- In pr_info/steps/step_1.md (around line 55), add one parametrized test case that renders the footer from a single snapshot (pause set, `core` 3 988/5 000) and asserts that the pause segment is shown and no budget segment is shown.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-25

**Findings**:

pr_info/steps/step_3.md:49 — medium — The `load_budget_state` pseudocode rejects bad JSON structure but never checks the type of each record value. `RateLimitStatus` is a plain NamedTuple with no validation, so a file with `"limit": "5000"`, `"remaining": 4000.0` or `null` loads without error. `skip_until` then fails: `s.limit > 0` raises in `lowest_ratio`, and `Fraction(float, int)` raises in `_ratio`. That error happens outside load's `try`, reaches the outer `except Exception` in `execute_coordinator_run` and is re-raised. The skipped run saves nothing, so every following `--all` run crashes the same way. This contradicts "a broken file means a normal run". Fix: have load require `int` (not `bool`) for `limit` / `remaining` / `used` and return `None` otherwise. Name these field-type cases in the "wrong types → None" test (step_3.md:96).

**Decisions**:

tasks

- In pr_info/steps/step_3.md (load_budget_state pseudocode, around line 49), add a check that each record's `limit`, `remaining` and `used` is an `int` and not a `bool`. Return `None` for any other type (string, float, null), so a broken file gives a normal run and not a crash in `skip_until`. In the 'wrong types → None' test (around line 96), list these field-type cases explicitly: `"limit": "5000"`, `"remaining": 4000.0`, `null` and a bool value.

**Changes**:

applied
applied

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
