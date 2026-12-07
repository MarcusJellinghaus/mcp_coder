# Step 9 — CPU source

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- New: `src/mcp_coder/hub/core/sources/cpu.py`
- New: `tests/hub/core/sources/test_cpu.py`
- Modified: `src/mcp_coder/hub/core/sources/__init__.py` (append `CpuSource()`)
- Modified: `tests/hub/core/test_app.py::test_sources_are_registered`

## WHAT

```python
SOURCE_NAME = "cpu"
CPU: PartKey[float] = PartKey("cpu")

def _read_cpu() -> float:
    return float(psutil.cpu_percent(interval=None))

class CpuSource:
    name = SOURCE_NAME
    cost: Literal["local"] = "local"
    interval = timedelta(seconds=3)
    after: tuple[str, ...] = ()
    def __init__(self, *, read: Callable[[], float] = _read_cpu,
                 clock: Callable[[], datetime] = utc_now) -> None: ...
    def enabled(self, settings: Settings) -> bool: ...   # True
    def poll(self, ctx: PollContext) -> SourceResult: ...
```

## HOW

- The only `psutil.cpu_percent` caller in the hub (the value is process-wide: each call measures since the previous one).
- Module docstring states that rule.

## ALGORITHM

```
value = self._read()
if not self._primed: self._primed = True; return SourceResult()   # first reading is always 0.0
return SourceResult(global_facts={CPU: Fact(value, self._clock())})
```

## DATA

Global fact `CPU`: `float` percent.

## Tests

- first poll → no `CPU` fact; second poll → `CPU` with the reader's value and the clock's time
- reader called once per poll
- `test_sources_are_registered` lists `CpuSource`
