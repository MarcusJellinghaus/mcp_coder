# Step 1 — Shim exports and `dispatch_lock.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_1.md`). TDD: write the tests first, then the code. Run
> `run_format_code`, pylint, mypy and the fast pytest run; all must pass. One commit.

## Precondition

`mcp_workspace.utils.file_lock` must export `file_lock` and `FileLockTimeout` in the
project environment (check with `get_library_source("mcp_workspace.utils.file_lock")`).
If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/mcp_workspace.py` — modify
- `src/mcp_coder/workflows/coordinator/dispatch_lock.py` — create
- `tests/workflows/coordinator/test_dispatch_lock.py` — create

## WHAT

Shim (skip if #1571 already added them):

```python
from mcp_workspace.utils.file_lock import FileLockTimeout, file_lock
# + "FileLockTimeout", "file_lock" in __all__
```

`dispatch_lock.py`:

```python
class LockHolder(NamedTuple):
    owner: str    # "coordinator" or "hub"
    pid: int
    started: str  # ISO timestamp, local time with offset, seconds precision

class LockState(NamedTuple):
    acquired: bool
    holder: LockHolder | None  # set only when not acquired; None = unknown

class DispatchLockError(Exception):
    """The dispatch lock file could not be opened or written."""

def dispatch_lock_path() -> Path: ...          # get_user_app_data_dir("mcp_coder") / "coordinator_dispatch.lock"
def read_lock_holder(path: Path) -> LockHolder | None: ...
@contextlib.contextmanager
def dispatch_lock(path: Path, owner: str) -> Iterator[LockState]: ...
def _write_holder(handle: BinaryIO, owner: str) -> None: ...
```

## HOW

- Imports: `from ...mcp_workspace import FileLockTimeout, file_lock`,
  `from ...utils.user_app_data import get_user_app_data_dir`.
- `dispatch_lock` takes the path as an argument: the caller (`cycle.py`, step 6) calls
  `dispatch_lock_path()`, so tests patch it there.
- Module docstring states: shared by `mcp-coder coordinator` and the hub; released by the
  OS when the process dies; no PID- or age-based takeover; informational holder line.

## ALGORITHM

```
dispatch_lock(path, owner):
  with ExitStack() as stack:
    handle = None
    try: handle = stack.enter_context(file_lock(path, timeout=0)); _write_holder(handle, owner)
    except FileLockTimeout: pass                       # held by another cycle
    except OSError as exc: raise DispatchLockError(f"Cannot use dispatch lock file {path}: {exc}") from exc
    if handle is None: yield LockState(False, read_lock_holder(path)); return
    try: yield LockState(True, None)
    finally: handle.truncate(0)          # inside the with: a skipper never reads a released holder
```

Both `yield`s are outside the acquire `try`, so exceptions of the caller's body are never
caught or wrapped.

```
_write_holder(handle, owner):
  handle.seek(0); handle.write(json line {owner, pid, started} + "\n" as UTF-8)
  handle.truncate()   # clears a killed holder's longer leftover
  handle.flush()
read_lock_holder(path):
  try: read first line (separate "rb" handle) → json.loads → LockHolder(str, int, str)
  except (OSError, ValueError, KeyError, TypeError): return None   # local file read only
```

## DATA

- Lock file content while held: `{"owner": "coordinator", "pid": 1234, "started": "2026-12-06T10:00:00+01:00"}\n`; empty after release.
- `LockState(acquired=True, holder=None)` / `LockState(acquired=False, holder=LockHolder|None)`.

## Tests (`test_dispatch_lock.py`, use `tmp_path`)

- `dispatch_lock_path()` ends with `.mcp_coder/coordinator_dispatch.lock` (patch
  `get_user_app_data_dir` in the module, or `Path.home`).
- Acquire: `acquired is True`; inside the block `read_lock_holder(path)` equals
  `LockHolder(owner, os.getpid(), <str>)`; after the block the file is empty and
  `read_lock_holder` returns `None`.
- Leftover: pre-write a long garbage line to the file; after acquire the file holds exactly
  one JSON line.
- Skip in-process: inside `with dispatch_lock(path, "hub")`, a nested
  `with dispatch_lock(path, "coordinator") as state` gives `acquired is False` and
  `state.holder.owner == "hub"` (MW2's per-path thread lock is not re-entrant).
- Unknown holder: hold `file_lock(path, 0)` from the shim without writing → nested
  `dispatch_lock` yields `holder is None`.
- Unopenable: `path = <a regular file> / "x.lock"` → `pytest.raises(DispatchLockError)`.
- An `OSError` subclass raised in the body (`ConnectionError`, standing in for a network
  error) propagates unchanged: `pytest.raises(ConnectionError)`, the caught exception is
  the raised instance and not a `DispatchLockError`. Afterwards the lock is released (a
  new `dispatch_lock` acquires).
- `read_lock_holder` on missing file / empty file / invalid JSON / missing key → `None`.
