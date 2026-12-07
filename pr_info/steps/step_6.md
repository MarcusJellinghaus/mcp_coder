# Step 6 — `engine_actions.py` split + `long_running` action pool

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Also run
> `mcp__mcp-workspace__check_file_size` (`engine.py` < 750 lines). Produce one
> commit for this step.

## WHERE

- New: `src/mcp_coder/hub/core/engine_actions.py`
- Modified: `src/mcp_coder/hub/core/engine.py`, `src/mcp_coder/hub/core/actions/base.py`
- Tests: `tests/hub/core/test_engine_actions.py` (add cases); the existing engine
  tests (`test_engine_busy.py`, `test_engine_stop.py`, …) must pass unchanged.

## WHAT

`actions/base.py`: add the last field of `Action`

```python
    long_running: bool = False
    """Runs on the separate long-running pool (sessions, launches)."""
```

`engine_actions.py`:

```python
_Slot = tuple[Action, IssueKey | None, RepoName | None]

def action_error(exc: BaseException) -> str:        # moved from engine._action_error (+ _as_utc use)

class ActionRunner:
    """Runs actions on two pools (normal 2, long-running 2) with row / repo busy slots."""

    def __init__(
        self,
        actions: Sequence[Action],
        state: EngineState,
        publish_workers: DaemonWorkers,
        *,
        merge: Callable[[ActionResult], None],
        publish: Callable[[], None],
        refresh: Callable[[str, bool], object],
    ) -> None:
        self._workers = DaemonWorkers("hub-action", 2)
        self._long_workers = DaemonWorkers("hub-action-long", 2)

    def run(self, action_id: str, key: IssueKey | None, repo: RepoName | None,
            ctx: ActionContext) -> Future[ActionResult]: ...
    def shutdown(self, timeout: float) -> None:      # both pools, one shared deadline
    # private, moved unchanged: _take_slot, _free_slot, _run, _finish
```

`engine.py`:

```python
self._action_runner = ActionRunner(
    actions, self._state, self._publish_workers,
    merge=self._merge_action, publish=self._publish, refresh=self.refresh,
)

def run_action(self, action_id, key=None, repo=None) -> Future[ActionResult]:
    """(docstring kept) Build the context from the current snapshot; delegate."""
    ctx = ActionContext(options=self._options, settings=self._store.snapshot(),
                        registry=self._registry[0], snapshot=self._snapshot, repo=repo)
    return self._action_runner.run(action_id, key, repo, ctx)

def _merge_action(self, result: ActionResult) -> None:
    self._state.merge(None, result, registry=self._registry[0], replace_globals=False)
```

`stop()`: replace `self._action_workers` in the shutdown loop with
`self._action_runner.shutdown(max(0.0, deadline - time.monotonic()))`, keeping the
order sources → actions → publish under the same deadline.

## HOW

- Move the code; do not rewrite it. The behaviour of every existing action is
  unchanged: unknown action, rejected slot, `"hub is stopping"`, merge → free
  slot → publish → resolve → refresh.
- `_as_utc` is used by both `engine._pause` and `action_error`. Move it into
  `engine_actions.py` as `as_utc` and import it in `engine.py`
  (`engine_actions` must not import `engine`).
- Remove the now-unused imports from `engine.py` (`_Slot`, `as_rate_limit` if
  unused, …); pylint / ruff will list them.
- Update the module docstring of `engine.py` (threads: actions 2 + long-running 2).

## ALGORITHM (`ActionRunner.run`)

```
action = self._actions.get(action_id); if None → resolved(ok=False, "unknown action …")
rejected = self._take_slot(action, key, repo); if rejected → resolved(ok=False, rejected)
row = next((r for r in ctx.snapshot.scope_rows if r.key == key), None)
pool = self._long_workers if action.long_running else self._workers
if row action with busy_label: self._publish_workers.submit(self._publish)
pool.submit(self._run, slot, ctx, row, future)  # RuntimeError → free slot, "hub is stopping"
```

## DATA

`Future[ActionResult]`, as before. `Action.long_running` defaults to `False`, so
existing actions keep the normal pool.

## Tests (write first, `test_engine_actions.py`, events only)

- A `long_running=True` action runs on a thread named `hub-action-long-*`; a
  normal one on `hub-action-*` (record `threading.current_thread().name`).
- Two long-running actions blocked on an event do not block a normal action.
  The normal pool is unaffected: a normal action completes while both
  long-running workers are blocked.
- At most 2 long-running actions run at once: a third waits until one is
  released.
- Row busy slot: a second action on the same row while a long-running one runs
  → `ok=False, "row is busy"`; the busy label is published.
- `engine.stop()` returns within `stop_timeout` while a long-running action is
  blocked (`stop_timeout` small; join is bounded, the test releases the event
  afterwards).
- A rate limit raised inside an action → `ok=False`, message names the reset
  time, and the engine is not paused (`snapshot.paused_until is None`).
