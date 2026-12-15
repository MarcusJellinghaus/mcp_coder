# Step 1 — `utils/watch_follow.py`: the follower as a stdlib-only module

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Port `tools/jenkins_watch_follow.py` into `src/mcp_coder/utils/watch_follow.py` and
`tests/tools/test_jenkins_watch_follow.py` into `tests/utils/test_watch_follow.py`, add the
image-name walk, and add the regex-vs-formatter test. Tests first, then the module. Do not change
anything under `tools/` or `tests/tools/`. One commit; all checks pass.

## WHERE

- New: `src/mcp_coder/utils/watch_follow.py`
- New: `tests/utils/test_watch_follow.py`
- Modified: `tests/hub/core/watch/test_scenarios_all.py` (one new test)

## WHAT

`src/mcp_coder/utils/watch_follow.py` — standard library only, **no `mcp_coder` import and no
relative import** (a test loads it by file path):

```python
EVENT = re.compile(r"^(?:\[\d\d:\d\d:\d\d\] |  label: )")
RESULT = re.compile(r"^\[\d\d:\d\d:\d\d\] RESULT: ")
POLL_SECONDS = 1.0
IDLE_LIMIT_SECONDS = 35 * 60  # above the skills' Monitor timeout_ms 1800000; change together
LAUNCHER_IMAGES = frozenset({"python.exe", "pythonw.exe", "mcp-coder.exe"})
_RETRY_ATTEMPTS = 5
_RETRY_DELAY = 0.05

def watched_ancestor(start: int | None, table: Mapping[int, tuple[int, str]]) -> int | None: ...
def make_parent_alive() -> Callable[[], bool]: ...          # win32 and POSIX variants
def _retry(call: Callable[[], T]) -> T: ...                 # same logic
def save_cursor(cursor_file: Path, cursor: int) -> None: ... # same logic
def follow(
    file: Path,
    sleep: Callable[[float], None] = time.sleep,
    parent_alive: Callable[[], bool] | None = None,
) -> int: ...
```

- `follow` is the old `main` minus argparse: it takes the file directly. The loop body, the
  cursor handling, the messages (`ERROR: <file> disappeared`, `WARNING: could not save …`) and the
  exit codes keep their behaviour. It does not reconfigure stdout (the CLI does, step 2).
- **Not a verbatim copy:** `src/` has no `tools/**` ruff relaxations (`pyproject.toml`
  per-file-ignores: `DOC201`, `PLC0415`), so the copy must pass ruff as `src/` code:
  - `import ctypes` / `from ctypes import wintypes` move out of `make_parent_alive` to module level,
    under `if sys.platform == "win32":` (PLC0415; "Windows-only" is not an allowed noqa reason).
  - The docstrings of `make_parent_alive`, `_retry` and `follow` get a `Returns:` section (DOC201).
- Module docstring: adapted from the old one (usage `mcp-coder watch --follow FILE`; exit codes
  0 / 1 / 3; stdlib only so it can be loaded by file path; the old script stays as fallback).

## HOW

- `make_parent_alive` (win32): build `table = {th32ProcessID: (th32ParentProcessID, szExeFile)}`
  from the Toolhelp snapshot (the old script's ctypes calls, imports at module level as above). Keep the existing venv check,
  then call the walk:
  ```
  start = os.getppid()
  if sys.executable != getattr(sys, "_base_executable", sys.executable):
      start = table[start][0] if start in table else None   # skip the venv launcher
  ancestor = watched_ancestor(start, table)
  ```
  then `OpenProcess(SYNCHRONIZE)` / `WaitForSingleObject` exactly as before. POSIX variant unchanged.
- `watched_ancestor` reads the module global `LAUNCHER_IMAGES` at call time (the real-process test
  overrides it, see below).

## ALGORITHM — `watched_ancestor`

```
pid, seen = start, set()
while pid and pid in table and pid not in seen and table[pid][1].lower() in LAUNCHER_IMAGES:
    seen.add(pid)          # guards against a PID-reuse cycle
    pid = table[pid][0]
return pid or None         # None / 0 → caller treats the parent as alive
```

## DATA

- `table`: `{pid: (parent pid, image name)}`; `watched_ancestor` returns the pid to watch or `None`.
- `follow` returns 0 (printed `RESULT:`), 1 (file gone after a read, stdout write failed),
  3 (parent gone — checked before each read — or `IDLE_LIMIT_SECONDS` without a new line).

## Tests (write first)

`tests/utils/test_watch_follow.py`: `from mcp_coder.utils import watch_follow`.

1. Port all 19 tests of `tests/tools/test_jenkins_watch_follow.py` one-to-one, same names and
   assertions; replace `jenkins_watch_follow.main([str(file)], …)` by
   `watch_follow.follow(file, …)` and the module references by `watch_follow`. Keep the helpers
   (`Stop`, `_stop`, `_BrokenStdout`, `_counting_sleep`, `_append`, `_flaky_replace`,
   `_count_saves`, `_set_three_poll_limit`) and `execute_subprocess` for the real-process test.
2. Real-process test `test_default_parent_alive_turns_false_when_parent_exits`: `_FOLLOWER_SIDE`
   loads the module by file path instead of `sys.path` + import (importing
   `mcp_coder.utils.watch_follow` by name costs about 5 s in the grandchild):
   ```python
   spec = importlib.util.spec_from_file_location("watch_follow", sys.argv[1])
   mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
   mod.LAUNCHER_IMAGES = frozenset()   # the test's intermediate is itself a python.exe
   ```
   Pass `str(Path(watch_follow.__file__))` instead of `tools_dir`. Comment why `LAUNCHER_IMAGES`
   is emptied: the intermediate process is a `python.exe`, which the name walk would skip; the walk
   itself is covered by the table tests below.
3. Walk tests on fake tables (one parametrised test on `watched_ancestor`):
   - measured `.venv` chain after the venv skip: start = `mcp-coder.exe` (pid 30) → shell `bash.exe`
     (pid 40) is returned;
   - tool-env chain: redirector `python.exe` → `mcp-coder.exe` → `bash.exe` → `bash.exe`'s pid;
   - case-insensitive (`Python.EXE`);
   - no launcher layer: start is `bash.exe` → start;
   - start missing from the table → start; `start=None` → `None`;
   - cycle (`python.exe` whose parent is itself) → terminates.

`tests/hub/core/watch/test_scenarios_all.py`: one new test, e.g.
`test_follower_regexes_match_the_watch_lines`, reusing the WC-41 setup
(`start_running(make_harness)`, `harness.jenkins.finish(7, "success", harness.clock(), label_log(IMPL, REVIEW))`,
`harness.run(LONG) == 0`). On the raw lines `harness.out` (not `lines()`):
every line matches `watch_follow.EVENT`; the `  label:` line is among them; only the last line matches
`watch_follow.RESULT`. Comment: the regexes in `utils/watch_follow.py` must keep matching what
`stamped`, `result_text` and `Watch._finished` print.
