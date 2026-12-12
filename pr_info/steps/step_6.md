# Step 6 — Executor capacity in `JenkinsExecutors` and the footer

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Independent of steps 1–5. Write the tests first, then the implementation.
> Keep it minimal (KISS). Produce exactly one commit for this step.

## WHERE

- Modify: `src/mcp_coder/hub/core/sources/jenkins.py`, `src/mcp_coder/hub/core/footer/jenkins.py`
- Tests modify: `tests/hub/core/sources/test_jenkins.py`, `tests/hub/core/sources/jenkins_fakes.py`,
  `tests/hub/core/test_engine_jenkins.py`, `tests/hub/core/footer/test_jenkins.py`
- Docs: `docs/hub/data-model.md` §3 (`JenkinsExecutors` row of the global facts),
  §4.7 footer line, §4.11 footer segments; `docs/hub/data-inventory/snapshot-footer.md`
  (executors segment)

## WHAT

```python
@dataclass(frozen=True)
class JenkinsExecutors:
    summary: ExecutorSummary
    waiting: BuildInfo | None
    capacity: int | None = None
    """Configured ``coordinator.executor_capacity``; ``None`` when unset or invalid."""

class JenkinsSource:
    def __init__(self, *, client_factory=..., config_mtime=..., clock=...,
                 log_cache_factory=...,
                 capacity_reader: Callable[[], int | None] = user_config.get_executor_capacity) -> None: ...
    def _client(self) -> JenkinsClient | None: ...   # also refreshes self._capacity
```

`render_executors(snapshot)` — signature unchanged, stays pure.

## ALGORITHM

```
_client(): if loaded and mtime unchanged: return cached          # one mtime check for both
           build client (ValueError -> None)
           try: self._capacity = self._capacity_reader()
           except ValueError: self._capacity = None
poll():    EXECUTORS: JenkinsExecutors(summary, _waiting(builds), capacity=self._capacity)
footer:    cap = f" · capacity {value.capacity}" if value.capacity is not None else ""
           text = f"Jenkins {busy}/{total} busy{cap} · queue {queued}"; tooltip adds one capacity line
```

`self._capacity: int | None = None` in `__init__`; read lazily (constructing
`JenkinsSource()` reads no config).

## DATA

- Footer with capacity: `Jenkins 3/8 busy · capacity 2 · queue 1`; tooltip line
  e.g. `Capacity: 2 builds at once (coordinator.executor_capacity in config.toml).`
  placed after the queue line.
- Capacity unset → today's text and tooltip, unchanged.

## Tests (write first)

- Test helpers inject `capacity_reader=lambda: None` so no test reads the
  developer's `config.toml`: `_source()` in `test_jenkins.py`, `make_harness()` in
  `jenkins_fakes.py`, `_jenkins()` in `test_engine_jenkins.py`, and the direct
  `JenkinsSource(...)` construction in `test_jenkins.py::test_clock_time_on_facts`
  (~line 385), which polls. Existing equality
  checks `JenkinsExecutors(summary, None)` keep passing.
- `test_jenkins.py` (source):
  - reader returns 2 → `EXECUTORS` value has `capacity == 2`;
  - reader raises `ValueError` → `capacity is None`, poll succeeds;
  - reader called once per mtime: two polls with the same mtime → 1 call; change
    `Mtime.value` → 2 calls and the new value is published;
  - not configured (client factory raises `ValueError`) still returns `Fact(None)`.
- `footer/test_jenkins.py`: extend `_executors(...)` with `capacity: int | None = None`;
  capacity 2 → text `Jenkins 2/4 busy · capacity 2 · queue 0` and the tooltip line;
  `None` → existing expectations unchanged.
