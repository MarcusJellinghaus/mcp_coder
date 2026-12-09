# Step 5 — Object reuse on the worker (rule U2)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`). Steps 2–4 are done. Implement only this step with TDD: tests first, then code. Run the checks, then commit once.

## WHERE

- Modify: `src/mcp_coder/hub/core/publish.py`, `src/mcp_coder/hub/core/engine.py`
- New tests: `tests/hub/core/test_publish_reuse.py`

## WHAT

```python
# publish.py
def reuse_previous(prev: HubSnapshot, new: HubSnapshot) -> HubSnapshot:
    """Swap rows equal to ``prev``'s for ``prev``'s objects; reuse ``prev.groups`` when all nodes are equal."""
```

`engine.py` `_publish`: after `build_snapshot(...)` and `record_first_seen`, `snapshot = reuse_previous(self._snapshot, snapshot)`.

## HOW

"Previous" is the engine's last *published* snapshot (`self._snapshot`). Equality is `RowView.__eq__` (render fields excluded — they follow from the compared fields and the fixed column set). `scope_rows`, `rows` get new tuples holding reused objects; `groups` is rebuilt from the reused objects, then replaced by `prev.groups` when every node compares equal.

## ALGORITHM

```text
old = {r.key: r for r in prev.scope_rows}
scope = tuple(old[r.key] if r.key in old and old[r.key] == r else r for r in new.scope_rows)
by_key = {r.key: r for r in scope}
rows = tuple(by_key[r.key] for r in new.rows)
groups = tuple(replace(n, row=by_key[n.row.key] if n.row else None,
                       children=[by_key[c.key] for c in n.children]) for n in new.groups)
if len(groups) == len(prev.groups) and all(a == b for a, b in zip(groups, prev.groups)): groups = prev.groups
return replace(new, scope_rows=scope, rows=rows, groups=groups)
```

## DATA

Same snapshot values as `new`; only object identities change.

## Tests (write first)

`tests/hub/core/test_publish_reuse.py` (rows via `make_row`, snapshots via `make_snapshot` / `GroupNode`):
- Unchanged rows are the previous objects (`is`); a changed row is the new object.
- All nodes equal → `result.groups is prev.groups`.
- One changed child → new `groups` tuple; unchanged nodes' rows still reused.
- Header row change (`GroupNode.row` other key or `None`) → new `groups`.
- Result `==` `new` field by field (values unchanged).
- Engine: two publishes without state change (`HubEngine` with fake sources, as in `tests/hub/core/test_engine_sources.py`) → second snapshot's `groups is` first's.

## Checks

Format, mypy, ruff; pytest unit filter on `tests/hub/core/test_publish_reuse.py tests/hub/core/test_publish.py tests/hub/core/test_engine_sources.py`; full unit suite. Commit: `perf(hub): reuse unchanged rows and groups across publishes (#1662)`.
