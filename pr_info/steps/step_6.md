# Step 6 — Per-thread CPU time in stall records

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`
> (this file) only. Write the tests first, then the code, then make the
> project's checks pass. One commit for this step.

## Precondition

psutil must be a runtime dependency of mcp-coder (`[project] dependencies` in
`pyproject.toml`; it is at the time of planning). If it is not, write one line
to `pr_info/.blocked.txt` and stop — do not add a dependency.

## WHERE

- `src/mcp_coder/hub/ui/stall.py` (`thread_cpu_times`, `watched_threads`,
  `StallWatch`)
- `src/mcp_coder/hub/core/stall_text.py` (`MAX_CPU_TEXT`, `format_cpu` next to
  `MAX_STALL_TEXT`; they share its size budget)
- `docs/hub/architecture.md` (rule U7)
- Tests: `tests/hub/core/test_stall_text.py` (`format_cpu`),
  `tests/hub/ui/test_stall.py`

## WHAT

In `hub/core/stall_text.py` (Qt-free; add both to `__all__`):

```python
MAX_CPU_TEXT = 150
"""Cap of the CPU line; MAX_STALL_TEXT is lowered by as much."""

def format_cpu(names: Mapping[int, str], before: Mapping[int, float],
               after: Mapping[int, float]) -> str:
    """'CPU over stall: UI 1.20 s, hub-publish-0 0.85 s' — largest first,
    threads in both samples only; '' when none; capped at MAX_CPU_TEXT."""
```

In `hub/ui/stall.py`:

```python
def thread_cpu_times() -> dict[int, float]:
    """User + system CPU seconds per native thread id of this process (psutil).

    Returns {} when psutil fails (psutil.Error / OSError).
    """

def watched_threads(ui_ident: int) -> dict[int, str]:
    """Native id -> label of the UI thread (UI_NAME) and every live hub-* thread."""

class StallWatch:
    def __init__(self, handlers, *, clock=time.monotonic, ui_ident=None,
                 loop_code=None,
                 cpu_times: Callable[[], Mapping[int, float]] = thread_cpu_times) -> None
```

`stall_text.MAX_STALL_TEXT`: 1800 → 1650 (keeps head + CPU line + stacks below
the diagnostics `MAX_TEXT` of 2000; update its docstring).

## HOW

- `psutil.Process().threads()` returns `(id, user_time, system_time)`; on
  Windows and Linux `id` is the native thread id, which `Thread.native_id`
  gives for Python threads.
- `watched_threads`: `threading.enumerate()`; the UI thread is the one whose
  `ident == ui_ident`; `hub-*` by the existing `_HUB_THREAD_PREFIX`.
- `check()`: at detection (where `sample_stacks` runs) store
  `self._names = watched_threads(self._ui_ident)` and
  `self._cpu = self._cpu_times()`; at the end call `self._cpu_times()` again
  and prepend `format_cpu(...)` (plus `"\n"` when non-empty) to the stacks in
  the logged record. `STALL_MESSAGE` and `stall_ms` stay unchanged. Reset the
  new fields where `_stacks` is reset (`check`, `stop`).
- The window runs from detection to the end: the part of the stall before the
  threshold is crossed is not in the CPU figures. A thread that exits during
  the stall is left out.
- Update the module docstring.

## ALGORITHM

```text
format_cpu(names, before, after):
    deltas = [(after[i] - before[i], name) for i, name in names.items() if i in before and i in after]
    if not deltas: return ""
    deltas.sort(reverse=True)
    text = "CPU over stall: " + ", ".join(f"{name} {d:.2f} s" for d, name in deltas)
    return text if len(text) <= MAX_CPU_TEXT else text[:MAX_CPU_TEXT] + "…"
```

## DATA

Stall record text: `UI stalled N ms\nCPU over stall: …\n--- UI --- …`.

## Tests (write first)

In `tests/hub/core/test_stall_text.py`:

- `format_cpu`: largest delta first, two decimals; threads missing from either
  sample are left out; `""` without data; a long line is cut at
  `MAX_CPU_TEXT` with `…`.

In `tests/hub/ui/test_stall.py`:
- `StallWatch` with a fake `cpu_times` returning increasing values per call:
  the WARNING record contains `CPU over stall: UI` with the expected delta,
  before `--- UI ---`.
- `cpu_times` returning `{}`: the record has no `CPU over stall` line and
  still the stacks.
- `watched_threads(threading.get_ident())` labels this thread `UI` and
  includes a running `hub-test-0` thread (existing `named_thread` fixture),
  not `stall-watch`.
- `thread_cpu_times()` (real psutil) contains `threading.get_native_id()`.

## Docs

`docs/hub/architecture.md`, rule U7: the record also carries one
`CPU over stall:` line — per-thread CPU seconds of the UI and `hub-*` threads
from detection to the end of the stall (psutil), largest first.
