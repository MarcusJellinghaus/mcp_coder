# Summary — #1778: split `hub/core/cycles/interactive_launch.py` (732 lines) and its tests

Part of epic #1629. Pure move: every resulting file well below 650 lines.
Rules: `.claude/knowledge_base/refactoring_principles.md`,
`docs/processes-prompts/refactoring-guide.md`, and the `move_symbol` fix-up in #1629
(except: **no logger** in the new module — `interactive_launch` has none either).

## Architectural / design changes

No behaviour change. The `interactive_launch` cycle is split along one seam:
the **per-operation helpers of a requested run** move out of the cycle module, and the
**timer-path back-off settlement** joins the pure planner.

| Module | Before | After |
|--------|--------|-------|
| `cycles/interactive_launch.py` | cycle class + all helpers (732) | `InteractiveLaunchCycle`, its facts/keys and snapshot helpers (~520) |
| `cycles/interactive_ops.py` | — (new) | per-operation helpers of a requested run (~200) |
| `cycles/interactive_plan.py` | planner, `next_backoff`, `timer_op_failed` (201) | + `settle_timer_backoff`, `_SUCCESS_KINDS`, `_CAPACITY_REASON` (~245) |

Import direction (no cycle, pylint R0401 enabled):

```
interactive_launch ──► interactive_ops ──► interactive_plan
        └─────────────────────────────────► interactive_plan
```

`interactive_ops` never imports `interactive_launch`.

### What moves where

- **`interactive_ops.py`** ← `NOT_STARTED_REASON`, `OpResult`, `_Batch`, `_restart`,
  `_start`, `_grace_wakes`, `_launch_op` (now a module function). Private names kept.
- **`interactive_plan.py`** ← `_SUCCESS_KINDS`, `_CAPACITY_REASON`,
  `settle_timer_backoff` (was the method `_settle_timer_backoff`). Module docstring untouched.
- **`interactive_launch.py` keeps** (complete): `InteractiveLaunchCycle`, `CYCLE_NAME`,
  `LaunchCapacity`, `LAUNCH_OUTCOMES`, `LAUNCH_CAPACITY`, `STATUS_ROWS_KEY`, `_now`,
  `_delivered`, `_row_facts`, `_status_rows`, `_prev_capacity`, `_repo_order`,
  `_OP_ACTIONS`, `OUTCOME_TTL_FACTOR`, `LaunchFn`, `RowFactMap`. Callers in `assess/`
  and `footer/` are unchanged.

### The only two non-move edits (named in the issue)

1. `_launch_op` drops `self` (never used):
   `_launch_op(op, ctx, config, cache, store, batch, outcomes) -> OpResult`.
2. `_settle_timer_backoff` takes the back-off dict instead of reading `self._backoff`:
   `settle_timer_backoff(backoff, retried, outcomes, restart_skips, store, registry, now) -> None`
   — mutates `backoff` in place; body unchanged except `self._backoff` → `backoff`.

Plus the allowed test edit: the `fakes` fixture's single patch loop becomes two `for`
loops, one per module.

### Patch targets after the move (`fakes` fixture)

- `interactive_launch` — `build_assessments`, `stamp_inactive_since`,
  `append_assessment_audit`, `cleanup_session`, `_now`
- `interactive_ops` — `build_assessments`, `restart_closed_sessions`,
  `process_eligible_issues`

`build_assessments` is used by both modules → patched on both (a missed patch is
silent: it runs real detection). `_now` is not used by moved code → `interactive_ops`
has no `_now`.

### Test layout

Tests stay mapped to `interactive_launch` (they call `cycle.run`). Shared helpers stay
where they are; new files import them. No helper modules, no renames, no
`cycles/conftest.py` edit, no `test_interactive_ops.py`.

| Original (count) | Kept | New file |
|------------------|------|----------|
| `test_interactive_launch.py` (40) | 25 — helpers, properties, signature, timer-run tests, `test_both_locks_are_held_while_launch_runs` | `test_interactive_launch_backoff.py` (15) — `# --- back-off on the timer path` section + its helpers |
| `test_interactive_reconcile.py` (28) | 16 — `Fakes`, `fakes` fixture, helpers, carry-over / audit / cleanup / restart / accumulation tests | `test_interactive_reconcile_launch.py` (12) — the whole `# --- launch` section incl. `_in_grace` |

## Files created or modified

```
src/mcp_coder/hub/core/cycles/
    interactive_launch.py        modified  (helpers moved out, imports, two call sites)
    interactive_ops.py           CREATED
    interactive_plan.py          modified  (+ settle_timer_backoff and its two constants)
tests/hub/core/cycles/
    test_interactive_launch.py           modified  (back-off section moved out, imports)
    test_interactive_launch_backoff.py   CREATED
    test_interactive_reconcile.py        modified  (fixture patch loops, launch section moved out, imports)
    test_interactive_reconcile_launch.py CREATED
```

No changes to `tach.toml`, `.importlinter`, `vulture_whitelist.py`, conftest files or docs.

## Steps

1. **Source split** — create `interactive_ops.py`, move `settle_timer_backoff` into
   `interactive_plan.py`, adjust the `fakes` fixture patch targets and the
   `NOT_STARTED_REASON` import. One commit.
2. **Test split** — move the back-off and launch sections into the two new test files;
   verify test counts and file sizes. One commit.
