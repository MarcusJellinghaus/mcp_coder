# Step 1 — Follower exits 3 when its parent is gone or after the idle limit

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) exactly. Test-driven: first add the tests below to `tests/tools/test_jenkins_watch_follow.py` and see the new ones fail, then change `tools/jenkins_watch_follow.py`, then update `.claude/skills/jenkins_watch/SKILL.md` and `docs/repository-setup/internal.md`. Don't touch `tools/jenkins_watch_follow.sh` or `.bat`. Run pylint, pytest (`-n auto`, the fast unit-test marker set from CLAUDE.md), mypy and ruff until all pass, format, then make one commit with all four files.

## WHERE

- `tools/jenkins_watch_follow.py`
- `tests/tools/test_jenkins_watch_follow.py`
- `.claude/skills/jenkins_watch/SKILL.md`
- `docs/repository-setup/internal.md`

## WHAT

```python
IDLE_LIMIT_SECONDS = 35 * 60  # comment: above every Monitor timeout (jenkins_watch skill step 1.4
                              # `timeout_ms` 30 min, 10-min cap under -p); change with it

if sys.platform == "win32":
    def make_parent_alive() -> Callable[[], bool]:
        """Return a check whether the first ancestor that isn't the venv launcher still runs."""
else:
    def make_parent_alive() -> Callable[[], bool]:
        """Return a check whether the parent process still runs."""

def main(
    argv: list[str] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    parent_alive: Callable[[], bool] | None = None,
) -> int: ...
```

## HOW

- `make_parent_alive` sits in a module-level `if sys.platform == "win32": … else: …`. `import ctypes` and `from ctypes import wintypes` go **inside** the win32 function (ruff allows `PLC0415` in `tools/**`). No `ctypes` name appears outside the win32 branch.
- `main()` resolves `parent_alive = make_parent_alive()` after `parse_args` when the argument is `None`, so bad arguments still exit 2 first and importing the module (the tests do) never takes a snapshot.
- Read `sys._base_executable` as `getattr(sys, "_base_executable", sys.executable)`. This avoids pylint's protected-access warning and needs no typeshed attribute.
- Every ctypes call wrapped in a lambda returns `bool(...)`, so `mypy --strict` sees no `Any` returned.
- Set `restype` / `argtypes` on every kernel32 function used. `CreateToolhelp32Snapshot` and `OpenProcess` need `restype = wintypes.HANDLE`: the default `c_int` truncates 64-bit handles.
- The process handle stays open for the life of the process (no `CloseHandle`). Close the snapshot handle after the walk.

## ALGORITHM

Windows `make_parent_alive`:

```
snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS=0x2, 0); invalid → return lambda: True
parents = {entry.th32ProcessID: entry.th32ParentProcessID for each Process32FirstW/NextW entry}; CloseHandle(snapshot)
ancestor = os.getppid()
if sys.executable != base_executable: ancestor = parents.get(ancestor)   # skip the venv launcher
handle = OpenProcess(SYNCHRONIZE=0x00100000, False, ancestor) if ancestor else None; falsy → return lambda: True
return lambda: bool(WaitForSingleObject(handle, 0) == WAIT_TIMEOUT)      # WAIT_TIMEOUT = 0x102
```

`PROCESSENTRY32W` is a `ctypes.Structure` with these fields: `dwSize` DWORD, `cntUsage` DWORD, `th32ProcessID` DWORD, `th32DefaultHeapID` `c_size_t`, `th32ModuleID` DWORD, `cntThreads` DWORD, `th32ParentProcessID` DWORD, `pcPriClassBase` LONG, `dwFlags` DWORD, `szExeFile` `WCHAR * 260`. Set `dwSize = ctypes.sizeof(entry)` before `Process32FirstW`. The invalid snapshot handle is `None` or `ctypes.c_void_p(-1).value`.

POSIX `make_parent_alive`: `parent = os.getppid(); return lambda: os.getppid() == parent`.

`main()` loop; only the marked lines are new:

```
idle_limit = int(IDLE_LIMIT_SECONDS / POLL_SECONDS); idle = 0           # new
while True:
    if not parent_alive(): return 3                                     # new, before reading
    start = cursor                                                      # new
    read + print + save cursor exactly as today (exit 0 / 1 unchanged)
    idle = 0 if cursor > start else idle + 1                            # new
    if idle >= idle_limit: return 3                                     # new, before sleep
    sleep(POLL_SECONDS)
```

So with a limit of N polls, N polls in a row without a new complete line return 3 after N − 1 sleeps.

## DATA

- `make_parent_alive()` returns a `Callable[[], bool]`: True while the watched ancestor runs. It also always returns True when the ancestor can't be found or opened.
- `main()` returns 0, 1 or 2 as before, plus **3** when the parent is gone or the idle limit is reached.
- Module docstring:
  - Exit codes add `3  the process that started it is gone, or IDLE_LIMIT_SECONDS passed without a new line`.
  - The cursor paragraph adds that "never skips one" holds because a follower whose Monitor is gone exits (3) instead of reading on unseen.

## Tests (`tests/tools/test_jenkins_watch_follow.py`)

Use an injected `parent_alive` and counted `sleep` calls; no clocks. For the idle tests, call `monkeypatch.setattr(jenkins_watch_follow, "IDLE_LIMIT_SECONDS", 3 * jenkins_watch_follow.POLL_SECONDS)` (limit = 3 polls). Each `sleep` appends to `calls` and raises `Stop` after 10 calls as a safety net.

| Test | Setup | Assert |
|---|---|---|
| `test_parent_gone_returns_3_before_reading` | file `[10:00:00] #12 running\n`, `parent_alive=lambda: False` | returns 3; stdout empty; no cursor file |
| `test_parent_gone_mid_run_stops_before_new_line` | file `[10:00:00] one\n`; `parent_alive` returns True on the first poll and False on every later poll; the sleep appends `[10:00:01] two\n` on call 1 | returns 3; `len(calls) == 1`; stdout is `[10:00:00] one\n` only; the cursor file holds `len(b"[10:00:00] one\n")` |
| `test_idle_limit_returns_3` | limit 3; file with one event line, no `RESULT:`; `parent_alive=lambda: True` | returns 3; `len(calls) == 3`; the event line printed once |
| `test_new_bytes_reset_idle_count` | as above, and the sleep appends `[10:00:01] two\n` on call 2 | returns 3; `len(calls) == 5`; both lines printed |
| `test_missing_file_at_cursor_0_returns_3_via_idle_limit` | limit 3; no file; `parent_alive=lambda: True` | returns 3; `len(calls) == 2`; no cursor file |
| `test_default_parent_alive_is_true_while_parent_runs` | none | `jenkins_watch_follow.make_parent_alive()() is True` |

A live follower printing every event and exiting 0 on `RESULT:`: add `parent_alive=lambda: True` to the existing `test_waits_for_missing_file_and_exits_only_after_result`. Its assertions stay.

Also add `parent_alive=lambda: True` to the existing `test_prints_only_event_lines_and_exits_after_result`, `test_cursor_resumes_without_skipping_or_repeating` (both `main()` calls), `test_file_gone_after_reading_returns_1` and `test_stdout_error_returns_1_without_saving_cursor`; their assertions stay. That leaves `test_default_parent_alive_is_true_while_parent_runs` as the only unit test that calls the real `make_parent_alive()`.

## Docs

- `.claude/skills/jenkins_watch/SKILL.md`:
  - Step 1.4: after "`timeout_ms` 1800000.", add: "The follower ends itself (exit 3) after 35 min without a new line (`IDLE_LIMIT_SECONDS` in `tools/jenkins_watch_follow.py`): keep that above this `timeout_ms` and change both together."
  - Notices table: directly below the "Follower non-zero exit" row, add `| Follower exit 3 (no reader left, or no new line for 35 min) | As a non-zero exit: re-arm once |`.
  - Name no launcher, PID or handle mechanism in the skill.
- `docs/repository-setup/internal.md`, line 37: change "exits after `RESULT:`" to "exits after `RESULT:`, and with exit 3 when its parent is gone or after an idle limit".

## Checks and commit

- pylint, pytest (`-n auto`, the unit-test marker set), mypy, ruff: all pass. Local mypy on Windows checks the win32 branch; CI's Linux `mypy --strict src tests tools` checks the POSIX branch.
- If passing pylint, mypy or ruff would require changing `pyproject.toml`, the wrappers, or putting `ctypes` code outside the win32 branch, write one line to `pr_info/.blocked.txt` and stop.
- `run_format_code`, then one commit with the four files, e.g. `fix(tools): end jenkins_watch_follow when its Monitor is gone (exit 3)`.
