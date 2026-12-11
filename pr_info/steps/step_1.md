# Step 1 — Retry `PermissionError` on the cursor replace and the startup read

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> TDD: add the tests first, then the implementation. Keep `tools/jenkins_watch_follow.py`
> standard-library only. Do not change the per-line save or the loop in `main` —
> that is step 2. One commit for this step.

## WHERE

- `tools/jenkins_watch_follow.py`
- `tests/tools/test_jenkins_watch_follow.py`

## WHAT

```python
from typing import TypeVar

T = TypeVar("T")

_RETRY_ATTEMPTS = 5
_RETRY_DELAY = 0.05  # seconds; a lock released after 120 ms cleared on the 4th try


def _retry(call: Callable[[], T]) -> T:
    """Run ``call``, retrying a ``PermissionError`` (a Windows file lock)."""


def save_cursor(cursor_file: Path, cursor: int) -> None:
    """Replace the cursor file in one step, so a kill leaves the old or new value.

    A ``PermissionError`` on the replace is retried; the last one is raised.
    """
```

Place the constants next to `POLL_SECONDS` / `IDLE_LIMIT_SECONDS`, `_retry` just above
`save_cursor`.

## HOW

- `save_cursor`: keep the fixed `<file>.cursor.tmp` and `tmp.write_text(...)`;
  replace `os.replace(tmp, cursor_file)` with `_retry(lambda: os.replace(tmp, cursor_file))`.
- `main` startup read:
  `cursor = int(_retry(lambda: cursor_file.read_text(encoding="ascii"))) if cursor_file.exists() else 0`.
  A final failure still propagates (unchanged behaviour).
- `_retry` calls `time.sleep(_RETRY_DELAY)` — never `main`'s `sleep` parameter.

## ALGORITHM

```
for attempt in range(_RETRY_ATTEMPTS):
    try: return call()
    except PermissionError:
        if attempt == _RETRY_ATTEMPTS - 1: raise
        time.sleep(_RETRY_DELAY)
```
(mypy may need a trailing `raise AssertionError("unreachable")` after the loop.)

## DATA

- `_retry` returns `call()`'s result; raises the last `PermissionError`; other
  exceptions pass through unretried.
- `save_cursor` returns `None`.

## Tests (write first)

All tests: `monkeypatch.setattr(jenkins_watch_follow, "_RETRY_DELAY", 0)`. Fake
`os.replace` with `monkeypatch.setattr(jenkins_watch_follow.os, "replace", fake)`,
where `fake` counts calls and delegates to the real `os.replace` captured beforehand.
No timing assertions.

1. `test_save_cursor_retries_transient_permission_error` — fake raises
   `PermissionError` on calls 1–2, then delegates → `save_cursor(cursor_file, 42)`
   returns; cursor file reads `"42"`; 3 calls.
2. `test_save_cursor_raises_after_last_attempt` — fake always raises
   `PermissionError` → `pytest.raises(PermissionError)`; calls ==
   `jenkins_watch_follow._RETRY_ATTEMPTS`.
3. `test_startup_read_retries_transient_permission_error` — file
   `b"[10:00:00] one\n[10:00:01] RESULT: idle\n"`, cursor file holds
   `len(b"[10:00:00] one\n")`; monkeypatch `pathlib.Path.read_text` with a fake that
   raises `PermissionError` the first time it is called on the cursor file, otherwise
   delegates to the original → `main(...) == 0`, stdout is only
   `"[10:00:01] RESULT: idle\n"`.

All existing tests must still pass unchanged.
