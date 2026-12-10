# Step 1 — `RowMemory` fields and the engine's seen-active marker

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Follow TDD: write the tests first, then the code. Run the code quality checks from `.claude/CLAUDE.md` (mypy, ruff, the targeted pytest run with the unit marker filter), format, and make exactly one commit.

## WHERE

- `src/mcp_coder/hub/core/memory.py`
- `src/mcp_coder/hub/core/state.py`
- `src/mcp_coder/hub/core/engine.py` (`_publish`)
- Tests:
  - `tests/hub/core/test_state.py`
  - an engine test in `tests/hub/core/test_engine_sources.py`, using the `tests/hub/conftest.py` helpers (`EngineFactory`, `FakeSource`, `make_issue`, `wait_for`)

## WHAT

```python
# memory.py — RowMemory, new fields appended last (all fields keep defaults)
seen_active_open: bool = False
"""This hub run saw the issue open and picked by ``active``; Dismiss / Clear reset it."""
last_pr_number: int | None = None
"""Last open PR number ``pr_health`` reported; never cleared."""

# state.py
class EngineState:
    def record_seen_active(self, keys: Iterable[IssueKey]) -> None:
        """Set ``RowMemory.seen_active_open`` for each key (under the merge lock)."""
```

`last_pr_number` is only declared here; step 2 writes it.

## HOW

In `Engine._publish`, inside the full-build branch, right after `self._state.record_first_seen(first_seen)` and `reuse_previous(...)`, call:

```python
self._state.record_seen_active(
    row.key
    for row in snapshot.scope_rows
    if "active" in row.selected_by and snapshot.issues[row.key]["state"] == "open"
)
```

`snapshot.issues` holds every scope-row key, because selectors drop keys without cached issues. Footer-only publishes reuse the rows, so they need no call.

## ALGORITHM

```
record_seen_active(keys):
    with lock:
        for key in keys:
            old = memory.get(key, RowMemory())
            if not old.seen_active_open:
                memory[key] = replace(old, seen_active_open=True)
```

## DATA

- `RowMemory` gains the two fields above.
- `record_seen_active` returns `None`.

## Tests (write first)

- `test_state.py`:
  - `record_seen_active({KEY1})` sets the flag and keeps the other fields (e.g. `status_first_seen_at`);
  - an empty iterable changes nothing;
  - a second call keeps the flag `True`.
- Engine test: after a publish with an open issue picked by `active` (e.g. a `status-04` issue), its memory has `seen_active_open=True`. A closed issue and an open issue with no status label (not active) do not get it.
- The `RowMemory()` defaults are `seen_active_open=False` and `last_pr_number=None`.
