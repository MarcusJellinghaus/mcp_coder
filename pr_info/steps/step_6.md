# Step 6 — Dispatch lock in `run_dispatch_cycle`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_6.md`). TDD: write the fixtures and tests first, then the code.
> Run `run_format_code`, pylint, mypy and the fast pytest run; all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/coordinator/cycle.py` — modify
- `src/mcp_coder/workflows/coordinator/__init__.py` — export `LockHolder`
- `tests/workflows/coordinator/conftest.py` — autouse fixture
- `tests/cli/commands/coordinator/conftest.py` — autouse fixture
- `tests/workflows/coordinator/test_cycle_lock.py` — create

## WHAT

```python
class DispatchCycleResult(NamedTuple):
    started: int
    failed: bool
    stopped: bool = False
    lock_skipped: bool = False          # another driver held the dispatch lock
    holder: LockHolder | None = None    # that holder; None = unknown or not skipped

def run_dispatch_cycle(
    repo_names, jenkins_client, *, force_refresh, log_level, delay,
    stop=None, records=None, owner: str = "coordinator",
) -> DispatchCycleResult: ...

def _run_cycle(...same parameters without owner...) -> DispatchCycleResult: ...  # existing body
def _describe_holder(holder: LockHolder | None) -> str: ...
```

## HOW

- Imports in `cycle.py`: `LockHolder, dispatch_lock, dispatch_lock_path` from
  `.dispatch_lock`; `OUTPUT` from `...utils.log_utils`.
- Move the current body of `run_dispatch_cycle` unchanged into `_run_cycle`; keep the
  existing docstring content on `run_dispatch_cycle` and add `owner` + the lock behaviour
  (held for the whole cycle incl. the hold after the last start; outermost lock; skip line;
  `DispatchLockError` when the lock file can't be opened).
- `dispatch_lock_path()` is called in `cycle.py` (the autouse fixtures patch it here).
- Fixture (both conftests, identical):

```python
@pytest.fixture(autouse=True)
def _dispatch_lock_in_tmp(tmp_path: Path) -> Iterator[Path]:
    """Keep cycles off the real ~/.mcp_coder lock (xdist workers, a running coordinator)."""
    path = tmp_path / "coordinator_dispatch.lock"
    with patch("mcp_coder.workflows.coordinator.cycle.dispatch_lock_path", return_value=path):
        yield path
```

## ALGORITHM

```
path = dispatch_lock_path()
with dispatch_lock(path, owner) as lock:
  if not lock.acquired:
    logger.log(OUTPUT, "dispatch lock held by %s, cycle skipped (lock file: %s)", _describe_holder(lock.holder), path)
    return DispatchCycleResult(started=0, failed=False, lock_skipped=True, holder=lock.holder)
  logger.info("Dispatch lock acquired: %s", path)
  return _run_cycle(...)
```

`_describe_holder`: `"unknown"` for None, else `"<owner> (pid <pid>, since <started>)"`.
`path` is absolute (`Path.home()` based; `tmp_path` in tests).

## DATA

Skip: `DispatchCycleResult(started=0, failed=False, stopped=False, lock_skipped=True, holder=LockHolder(...) | None)`.

## Tests (`test_cycle_lock.py`, env pattern of `test_cycle.py`, path from the `_dispatch_lock_in_tmp` fixture)

- Skip with holder: inside `with dispatch_lock(path, "hub")` run the cycle →
  `lock_skipped is True`, `holder.owner == "hub"`, `holder.pid == os.getpid()`,
  `started == 0`, `get_job_url` / `get_all_cached_issues` not called; the only record from
  `mcp_coder.workflows.coordinator` loggers is the skip line, containing `"hub"`,
  the pid and `str(path)`.
- Skip unknown: hold `file_lock(path, 0)` (shim) without a holder line → `holder is None`,
  line contains `dispatch lock held by unknown`.
- Acquire: INFO record contains `str(path)`; `lock_skipped is False`, `holder is None`.
- Owner: during the run (e.g. in the `dispatch` side effect) `read_lock_holder(path).owner`
  equals the passed `owner="hub"`; default `"coordinator"`.
- Held during the hold: one started dispatch, `delay=15`; in the patched `sleep` side
  effect record `read_lock_holder(path)` → not None; after the cycle → None and a new
  `dispatch_lock(path, "x")` acquires (lock released after `dispatch_delay_seconds`).
- Released after an exception: `get_all_cached_issues` raising a rate limit /
  `JenkinsError` from `get_job_url` propagates; afterwards the lock acquires again.
- `DispatchCycleResult` default fields read (`lock_skipped is False`, `holder is None`)
  on a normal run (vulture).
