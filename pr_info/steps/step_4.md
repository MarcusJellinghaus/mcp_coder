# Step 4 — Engine: `set_column_filters`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` exactly.
> Write the tests first, then the code. Run format, pylint, mypy and the fast pytest
> set; everything must pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/engine.py`
- `src/mcp_coder/hub/ui/base.py` — `HubEngineLike`
- `tests/hub/conftest.py` — `FakeEngine` (keep the addition minimal; the file is ~719 lines)
- New test: `tests/hub/core/test_engine_column_filters.py`

## WHAT

```python
# engine.py
def set_column_filters(self, mapping: Mapping[str, Sequence[str]]) -> Future[None]:
    """Save the column filters (registered columns only) and re-publish without a poll.

    ``mapping`` is the full set for the registered filterable columns: a registered
    column missing from it loses its filter, ``{}`` clears them all. Filters of columns
    not registered (dormant) are kept in ``hub.json``.

    Returns:
        A future resolving once the re-publish ran.
    """

# base.py — HubEngineLike
def set_column_filters(self, mapping: Mapping[str, Sequence[str]]) -> Future[None]:
    """Save the column filters and re-publish without a poll."""

# conftest.py — FakeEngine
self.column_filters_set: list[dict[str, list[str]]] = []      # in __init__
def set_column_filters(self, mapping: Mapping[str, Sequence[str]]) -> Future[None]:
    """Save the column filters to the store and record them."""
```

## HOW

- `engine.py`: in `__init__`, `Registries(..., columns=self._columns)`
  (`self._columns` is already set before). Import `COLUMN_FILTERS_KEY`,
  `filterable_columns`, `merge_column_filters` from `.filters`.
- Built like `set_filters`: `self._store.update(..., notify=False)` then
  `self._publish_workers.submit(self._publish)`; independent of `set_filters`.
- `FakeEngine.set_column_filters` writes through the store like `set_filters` does, so the
  class docstring ("Setters write through the store like the real engine") stays true:
  `self.settings.update(COLUMN_FILTERS_KEY, lambda old: merge_column_filters(old, mapping, frozenset(filterable_columns(self.columns))), notify=False)`,
  then records `{k: list(v) for k, v in mapping.items()}` in `column_filters_set` and
  returns `_resolved_none()`. It does not re-publish (it has no publish), so UI tests that
  need the filtered rows use the real engine.

## ALGORITHM

```
ids = frozenset(filterable_columns(self._columns))
self._store.update(COLUMN_FILTERS_KEY,
                   lambda old: merge_column_filters(old, mapping, ids),
                   notify=False)
return self._publish_workers.submit(self._publish)
```

## DATA

`hub.json` after `set_column_filters({"repo": ["b"]})` with a dormant `"gone": ["x"]`
already stored: `"column_filters": {"gone": ["x"], "repo": ["b"]}`.

## Tests first (`tests/hub/core/test_engine_column_filters.py`)

Use the `_start` pattern of `tests/hub/core/test_engine_sources.py`: `FakeSource` with
issues in repos `a` and `b` (`issue_facts(..., repo="owner/a")`),
`engine_factory(repos=make_registry("a", "b"), columns=[REPO_COLUMN], ...)`.

- `set_column_filters({"repo": ["b"]}).result(5)` → `engine.snapshot.rows` only repo `a`;
  `src.polls` unchanged (no poll); `snapshot.column_filters == {"repo": ("b",)}`.
- Persisted: reading the engine's `hub.json` gives `{"repo": ["b"]}` under `column_filters`.
- `set_column_filters({"repo": []})` removes the `repo` key.
- Dormant: start with `settings={"column_filters": {"gone": ["x"]}}`; after
  `set_column_filters({"repo": ["b"]})` and after `set_column_filters({})` the file still has
  `"gone": ["x"]`; `snapshot.column_filters` never contains `"gone"`.
- Unregistered id in the mapping (`{"title": ["x"]}`) is not stored.
- `tests/hub/ui/test_engine_protocol.py` (unchanged) still passes — mypy checks both
  `HubEngine` and `FakeEngine` against the extended Protocol.
