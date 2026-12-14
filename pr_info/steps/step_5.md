# Step 5 — Engine: `load_build_phases` on the long action pool

## LLM prompt

Read `pr_info/steps/summary.md` and this file. Implement only this step with
TDD: tests first (`tests/hub/core/test_engine_build_phases.py`, the
`FakeEngine` test in `tests/hub/test_fixtures.py`), then the code. Run the
checks, then commit once.

## WHERE

- `src/mcp_coder/hub/core/engine_actions.py` — `ActionRunner.submit_long`
- `src/mcp_coder/hub/core/engine_commands.py` — `EngineCommands.load_build_phases`
- `src/mcp_coder/hub/ui/base.py` — `HubEngineLike.load_build_phases`
- `tests/hub/fakes.py` — `FakeEngine.load_build_phases`
- Tests: new `tests/hub/core/test_engine_build_phases.py`; `tests/hub/test_fixtures.py` (add)

## WHAT

```python
# ActionRunner
def submit_long(self, fn: Callable[..., T], *args: object) -> Future[T]:
    """Run ``fn(*args)`` on the long-running pool (``hub-action-long``), outside any slot.

    Raises:
        RuntimeError: The pool is shut down (the engine is stopping).
    """
    return self._long_workers.submit(fn, *args)

# EngineCommands
def load_build_phases(self, job_path: str, number: int) -> Future[BuildPhases]:
    """Load one build's phase timeline on the long-running pool.

    Returns:
        The load's future; already resolved with ``RuntimeError("hub is stopping")``
        while the engine stops.
    """

# HubEngineLike
def load_build_phases(self, job_path: str, number: int) -> Future[BuildPhases]:
    """Load one build's phase timeline; the future resolves off the UI thread."""
```

## ALGORITHM

```
try:
    return self._action_runner.submit_long(
        build_phases.load_build_phases, job_path, number, utc_now())
except RuntimeError:
    future = Future(); future.set_exception(RuntimeError("hub is stopping")); return future
```

## HOW

- `engine_commands.py`: `from mcp_coder.services.issue_timeline import build_phases`
  (called through the module so tests can patch it), `from .rate_budget import utc_now`.
  Not the publish worker: a Jenkins load there would stall every snapshot publish.
- `base.py`: import `BuildPhases` from `mcp_coder.services.issue_timeline.build_phases` (Qt-free).
- `FakeEngine`: `self.build_phases_calls: list[tuple[str, int]] = []` and
  `self.build_phases_result: BuildPhases | BaseException | None = None`.
  `load_build_phases` records the call and returns a future resolved with the
  result (or its exception); with `None` the future stays pending (dialog
  "loading…" tests).

## DATA

`Future[BuildPhases]`; an exception on the future means the load failed as a
whole (engine stopping, `get_build` failed, unexpected error).

## Tests

- `test_engine_build_phases.py` (use the `engine_factory` fixture; patch
  `build_phases.load_build_phases` with a stub recording the thread name and
  its arguments):
  - the load runs on a `hub-action-long-*` thread and the future resolves to the
    stub's value; arguments are `(job_path, number, <aware now>)`.
  - after `engine.stop()`, `load_build_phases` returns a future that is already
    done and whose `exception()` is a `RuntimeError`.
- `test_fixtures.py`: `FakeEngine.load_build_phases` records calls and returns
  the scripted result / exception / pending future.
