# Step 1 — Delete an empty crash log at interpreter exit

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Follow TDD: write the tests below first, then the implementation. Keep the
> change minimal. Run the checks listed at the end; all must pass. Make
> exactly one commit for this step.

## WHERE

- `src/mcp_coder/utils/crash_logging.py`
- `tests/utils/test_crash_logging.py`

## WHAT

```python
def _cleanup() -> None:
    """Stop logging to the crash log; delete it if empty; fall back to stderr."""

def _reset_for_testing() -> None:          # existing, new body
def enable_crash_logging(project_dir: Path, command_name: str) -> Path | None:  # existing
```

## HOW

- New imports in `crash_logging.py`: `atexit`, `sys`.
- In `enable_crash_logging`, after `faulthandler.enable(file=handle, all_threads=True)`
  succeeds for a newly created file: `atexit.register(_cleanup)`. The
  idempotent early-return path does not register again.
- `_reset_for_testing()` body becomes: `_cleanup()` then
  `atexit.unregister(_cleanup)`.
- Module docstring: replace "persistent per-process crash log file" with a
  per-process crash log that is deleted at interpreter exit when empty and kept
  when it has content; mention that a hard kill (no atexit) still leaves an
  empty file. Function docstring of `enable_crash_logging`: same wording
  ("persistent" → removed at exit if empty).

## ALGORITHM — `_cleanup()`

```
handle, path = _state["handle"], _state["path"]
if handle is None: return
faulthandler.disable(); handle.close()            # disable before close
try: if path.stat().st_size == 0: path.unlink()   # close before delete
except OSError: pass
try: faulthandler.enable(file=sys.__stderr__, all_threads=True)
except Exception: pass                            # pylint: disable=broad-exception-caught
_state["handle"] = None; _state["path"] = None
```

## DATA

- `_cleanup()` returns `None`; `_state` ends as `{"path": None, "handle": None}`.
- `enable_crash_logging` return value unchanged (`Path | None`).

## Tests (write first) — `tests/utils/test_crash_logging.py`

Import `_cleanup` alongside the existing private imports, and `faulthandler`.

1. **`test_enable_idempotent`** (existing): additionally assert
   `len(list((tmp_path / "logs" / "faulthandler").iterdir())) == 1`.
2. **New in-process test**, parametrized `write_traceback: bool` (`[False, True]`):
   - `path = enable_crash_logging(tmp_path, "test")`
   - if `write_traceback`: `faulthandler.dump_traceback(file=_state["handle"])`
   - `_cleanup()`
   - assert `path.exists() is write_traceback`
   - assert `path.parent.is_dir()` (folder kept)
   - assert `faulthandler.is_enabled()`
   - assert `_state["handle"] is None and _state["path"] is None`
3. **New subprocess test** (module level, next to
   `test_crash_log_captures_real_segfault`, same `execute_subprocess` pattern),
   parametrized over `(exit_line, expected_code)`: `("", 0)` and
   `("sys.exit(1)", 1)`:
   - script: `import sys`, `from pathlib import Path`,
     `from mcp_coder.utils.crash_logging import enable_crash_logging`,
     `print(enable_crash_logging(Path(r"{tmp_path}"), "test"), flush=True)`,
     then `exit_line`
   - assert `result.return_code == expected_code`
   - `printed = Path(result.stdout.strip())`; assert `result.stdout.strip()`
     is non-empty and not `"None"`, and `printed.parent == tmp_path / "logs" /
     "faulthandler"` with `printed.name.startswith("crash_test_")` — proves a
     crash log was created, not that creation failed silently
   - assert `not printed.exists()` and
     `list((tmp_path / "logs" / "faulthandler").glob("crash_*.log")) == []`
   - assert the `logs/faulthandler` folder still exists
4. `test_crash_log_captures_real_segfault` stays unchanged and must still pass
   (a real crash kills the process before atexit; the non-empty file is kept).
5. `test_reset_clears_state` stays unchanged and must still pass.

## Checks

- `mcp__mcp-tools-py__run_pytest_check` with the unit-filter `markers` from
  CLAUDE.md and `extra_args=["tests/utils/test_crash_logging.py"]`
- `mcp__mcp-tools-py__run_mypy_check`
- `mcp__mcp-tools-py__run_ruff_check`
- `mcp__mcp-tools-py__run_format_code`, then commit:
  `fix(crash_logging): delete empty faulthandler crash log at exit`
