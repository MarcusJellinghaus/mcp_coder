# Step 11 — Docs and interval-free texts

Phase 5. See `pr_info/steps/summary.md`, section "5. Docs".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_11.md`. Implement step 11 only (steps 1–10
> are done): update the two UI texts and their tests first, then the docs; run mypy, ruff and the
> pytest unit tests of the changed test files; finally run the full unit suite once (CLAUDE.md filter).
> One commit.

## Goal
No doc or UI text describes the launch cycles as "once per interval" or hard-codes their interval;
the new decision is recorded.

## WHERE
- `src/mcp_coder/hub/core/assess/interactive_session.py` — `LAUNCHES_NEXT_CYCLE` text and the module
  docstring ("launches next cycle").
- `src/mcp_coder/hub/core/assess/attention.py` — "the coordinator escalates on its next cycle".
- Tests: `tests/hub/core/assess/test_interactive_session.py` (if it asserts the literal),
  `tests/hub/core/assess/test_attention.py` (lines ~178, ~184, ~343).
- `docs/hub/open-decisions.md` — D-28 text and a new decision row.
- `docs/hub/architecture.md` — §3 Cycles row (line ~89), §4 "Cycles: launch toggles" (lines ~127–132).
- `docs/coordinator-vscodeclaude.md` — "every 3 min" (line ~95).
- `docs/hub/data-inventory/hub-memory-and-settings.md` — the interval table rows of the two cycles.

## WHAT / HOW
- `LAUNCHES_NEXT_CYCLE = "launches shortly"` (constant name kept); docstring "launches shortly".
- attention text: `" — the coordinator escalates it automatically"`; update the test literals.
- D-28: replace "The engine runs each cycle once per interval with that repo set" with "The engine
  runs each cycle when its observed state changes and on a fallback timer, always with that repo set".
- New decision row (next free D-number in `open-decisions.md`), e.g. **Reconcile on change**:
  cycles run when their signature of the published snapshot changes (debounce 15 s, fixed minimum
  gap), timers only as fallback; closed sessions act after 5 min inactive (`inactive_since`, CLI too,
  a deliberate D-94 change); per-issue operations with re-assessment under the locks, capacity
  counting sessions in grace, back-off after failures; bot keeps its own cache read and the dispatch
  lock (D-01), its timer acts only while bot work is pending. Rationale: safety independent of run
  frequency; sessions open within ~one sessions poll + debounce. Rejected: faster timers (collapse the
  two-run rule to seconds), trigger only on new work.
- `architecture.md` §3: "The engine runs each cycle on a change of its signature and on a fallback
  timer, with the set of enabled repos (D-28)." §4: drop "once per interval", "on a timer",
  "(1 min, …)"; describe: Launch interactive — per-issue cleanup / restart / launch on change, full
  cleanup → restart → launch pass on the fallback timer; Launch bot — one coordinator cycle on change
  and, while bot work is pending, on its timer; lock-skips back off.
- `coordinator-vscodeclaude.md`: "runs the same cleanup → restart → launch rules as
  `mcp-coder vscodeclaude launch --cleanup` whenever sessions or launchable issues change, plus a
  periodic full pass".
- `hub-memory-and-settings.md`: cycle rows say "on change + fallback timer" instead of a fixed
  interval.

## ALGORITHM
None (texts only).

## DATA
None.

## Tests (write first)
- Update the literal assertions in `test_attention.py` and, if present, `test_interactive_session.py`.

## Checks
mypy, ruff, pytest (unit filter) on the two test files, then the full unit suite once.
