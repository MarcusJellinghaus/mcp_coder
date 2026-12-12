# Step 1 — Source split: `interactive_ops.py` and `settle_timer_backoff`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`), then
> implement Step 1 of issue #1778. It is a **pure move**: besides moved top-level
> statements, only imports, patch targets and the edits named below are allowed
> (`.claude/knowledge_base/refactoring_principles.md`). Re-read the files before
> moving; refer to symbols, not line numbers. Do not touch the test files' layout —
> that is Step 2. Produce exactly one commit.

## Preconditions

- No open PR touches `src/mcp_coder/hub/core/cycles/` or `tests/hub/core/cycles/`.
  If one does: write one line to `pr_info/.blocked.txt` and stop.
- Record the baseline test counts (`--collect-only -q -n 0`, unit filter):
  `tests/hub/core/cycles/test_interactive_launch.py` = 40,
  `tests/hub/core/cycles/test_interactive_reconcile.py` = 28. If they differ:
  write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/cycles/interactive_ops.py` — **new**
- `src/mcp_coder/hub/core/cycles/interactive_plan.py` — modified
- `src/mcp_coder/hub/core/cycles/interactive_launch.py` — modified
- `tests/hub/core/cycles/test_interactive_reconcile.py` — modified (fixture patch loops,
  one import only)

## Tests first (patch targets that the move requires)

In `tests/hub/core/cycles/test_interactive_reconcile.py`:

1. Import the new module: `from mcp_coder.hub.core.cycles import interactive_launch, interactive_ops`.
2. Do **not** touch the `NOT_STARTED_REASON` import by hand: `move_symbol` (HOW, step 1)
   rewrites it to `mcp_coder.hub.core.cycles.interactive_ops` itself. Only the fixture
   loops below are edited by hand.
3. In `fixture_fakes`, replace the single patch loop with two loops (the `_now` line stays):

```python
for name in (
    "build_assessments",
    "stamp_inactive_since",
    "append_assessment_audit",
    "cleanup_session",
):
    monkeypatch.setattr(interactive_launch, name, getattr(fakes, name))
for name in (
    "build_assessments",
    "restart_closed_sessions",
    "process_eligible_issues",
):
    monkeypatch.setattr(interactive_ops, name, getattr(fakes, name))
monkeypatch.setattr(interactive_launch, "_now", lambda: fakes.clock)
```

These fail until `interactive_ops` exists.

## WHAT — implementation

### `interactive_ops.py` (new, ~200 lines)

Module docstring, e.g. `"""Per-operation helpers of the interactive_launch cycle's requested run."""`,
then `from __future__ import annotations`. **No logger.** Relative imports for package
modules, like `interactive_launch`.

Moved unchanged (in this order):

```python
NOT_STARTED_REASON = "session not started — see hub.log"
OpResult = Literal["done", "failed", "skipped", "capacity"]   # with its docstring
@dataclass
class _Batch: occupied: int; acted: bool = False
def _restart(session, assessment, cache, outcomes) -> OpResult
def _start(ref, issue, config, occupied, outcomes) -> OpResult
def _grace_wakes(store, now, assessments=None) -> list[datetime]
def _launch_op(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    op: Op, ctx: CycleContext, config: VSCodeClaudeConfig,
    cache: dict[str, dict[int, IssueData]], store: list[VSCodeClaudeSession],
    batch: _Batch, outcomes: list[LaunchOutcome],
) -> OpResult                                                  # body unchanged; `self` dropped
```

Imports it needs (name-bound — the `fakes` fixture patches the module attributes):

- `logging`, `Mapping`, `Sequence`, `dataclass`, `datetime`, `Literal`
- `IssueData` from `mcp_coder.mcp_workspace_github`
- `build_assessments`, `occupied_count` from `…vscodeclaude.assessment`
- `launch_grace_end` from `…vscodeclaude.detection`
- `process_eligible_issues` from `…vscodeclaude.eligible_launch`
- `restart_closed_sessions` from `…vscodeclaude.session_restart`
- `LaunchOutcome`, `SessionAssessment`, `VSCodeClaudeConfig`, `VSCodeClaudeSession`,
  `record_outcome` from `…vscodeclaude.types`
- `DETECTION_LOCK` from `..detection_lock`; `RepoRef` from `..repos`;
  `CycleContext` from `.base`; `Op`, `has_session` from `.interactive_plan`

It must **not** import from `interactive_launch`.

### `interactive_plan.py` (201 → ~245)

Add, next to `next_backoff` / `timer_op_failed` (after `timer_op_failed`), moved from
`interactive_launch`:

```python
_SUCCESS_KINDS = frozenset({"started", "restarted", "deleted", "removed_missing"})  # + docstring
_CAPACITY_REASON = "at capacity"                                                    # + docstring

def settle_timer_backoff(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    backoff: dict[IssueKey, Backoff],
    retried: Mapping[IssueKey, Op],
    outcomes: Sequence[LaunchOutcome],
    restart_skips: Mapping[str, str],
    store: Sequence[VSCodeClaudeSession],
    registry: RepoRegistry,
    now: datetime,
) -> None:
```

Docstring and body unchanged except every `self._backoff` → `backoff`. No new imports
needed. Module docstring untouched.

### `interactive_launch.py` (732 → ~520)

- Remove the moved statements (`NOT_STARTED_REASON`, `OpResult`, `_SUCCESS_KINDS`,
  `_CAPACITY_REASON`, `_restart`, `_start`, `_grace_wakes`, `_Batch`, methods
  `_settle_timer_backoff` and `_launch_op`).
- `_run_full`: `settle_timer_backoff(self._backoff, retried, outcomes, restart_skips, store, ctx.registry, start)`.
- `_run_op`: `return _launch_op(op, ctx, config, cache, store, batch, outcomes)`.
- Add imports: `OpResult`, `_Batch`, `_grace_wakes`, `_launch_op`, `_restart` from
  `.interactive_ops`; `settle_timer_backoff` from `.interactive_plan`.
- Drop imports left unused: `Mapping`, `launch_grace_end`, `process_eligible_issues`,
  `restart_closed_sessions`, `record_outcome`, `SessionAssessment`,
  `VSCodeClaudeSession`, `RepoRef`, `has_session`, `timer_op_failed`.
- Keep: `logging`, `build_assessments`, `occupied_count`, `stamp_inactive_since`,
  `append_assessment_audit`, `cleanup_session`, `DETECTION_LOCK`,
  `LAUNCH_GRACE_SECONDS`, `Literal`, `next_backoff`, `find_session`, `plan_ops`.

## HOW — move procedure

1. Dry-run `move_symbol` (source `interactive_launch.py`, dest `interactive_ops.py`) with
   `NOT_STARTED_REASON`, `OpResult`, `_Batch`; apply. Then check the
   `NOT_STARTED_REASON` import in `test_interactive_reconcile.py`: it must come from
   `interactive_ops`, exactly once. Fix it by hand only if `move_symbol` did not.
2. Dry-run and apply `move_symbol` with `_restart`, `_start`, `_grace_wakes`.
   Order matters: constants/types first, else `interactive_ops` imports from
   `interactive_launch` → import cycle.
3. Move `_launch_op` (as module function) and `settle_timer_backoff` (+ its two
   constants) by hand — whole statements.
4. Apply the #1629 fix-up: module-qualified call sites → plain `from .interactive_ops import …`;
   absolute → relative imports; add the module docstring; no logger.
   If the `move_symbol` output gets messy, move all statements by hand instead.

## ALGORITHM

None — code is moved, not changed. `settle_timer_backoff` logic is unchanged:

```
succeeded   = canonical keys of outcomes with kind in _SUCCESS_KINDS
at_capacity = casefolded repos with a repo-level "skipped" outcome starting with _CAPACITY_REASON
for key in keys of backoff expired at now:
    op = retried.get(key)
    if op is None or key in succeeded: delete backoff[key]
    elif timer_op_failed(op, ...):    backoff[key] = next_backoff(backoff[key], now)
```

## DATA

- `OpResult`: `Literal["done", "failed", "skipped", "capacity"]` (unchanged).
- `_Batch(occupied: int, acted: bool = False)` (unchanged).
- `settle_timer_backoff` returns `None`, mutates `backoff` in place.

## Done when

- Targeted tests of `tests/hub/core/cycles/test_interactive_launch.py`,
  `test_interactive_reconcile.py` and `test_interactive_plan.py` pass; the project's
  checks pass.
- Compact diff shows only moves, imports, the two named edits and the fixture loop split.
- One commit, e.g. `refactor(hub): move interactive_launch operation helpers to interactive_ops`.
