# Step 10 — `tree_model.index_of` fix and `hub_ui_integration` tests

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_10.md`), then issue #1576 (Edits to H1a / H1b code → `hub/ui/tree_model.py`; the two `hub_ui_integration` acceptance criteria).
> Implement test-first: write the UI tests, see the `index_of` tests fail, fix `index_of`, and run format, pylint, mypy, the fast unit tests and `markers=["hub_ui_integration"]`.
> Also run the scale test serially as CI does, so its timing bounds are checked after the `index_of` change: `run_pytest_check(markers=["hub_ui_integration"], extra_args=["-n", "0", "--no-cov", "tests/hub/ui/test_scale.py"])`.
> Commit once with message `fix(hub): index_of finds grouped rows and headers; work-group UI tests`.

## WHERE

- `src/mcp_coder/hub/ui/tree_model.py`
- `tests/hub/ui/test_tree_model.py`: `index_of` cases.
- `tests/hub/ui/test_work_groups.py`: new, `pytestmark = pytest.mark.hub_ui_integration`, the same `importorskip` lines as `test_tree_model.py`.

## WHAT

```python
# HubTreeModel.__init__
self._header_of: dict[IssueKey, GroupKey] = {}     # header row key -> its group key

# _reorder: next to the _parent_of rebuild
self._header_of = {g.node.row.key: g.key for g in groups if g.node.row is not None}

def index_of(self, key: IssueKey) -> QModelIndex:
    """Return the column-0 index of row ``key``: a header row, a child, else a label-only group."""
```

## ALGORITHM (`index_of`)

```
if (group_key := self._header_of.get(key)) is not None: return self._index_at((group_key, None, 0))
if (parent_key := self._parent_of.get(key)) is not None: return self._index_at((parent_key, key, 0))
if key in self._by_key: return self._index_at((key, None, 0))   # label-only group
return QModelIndex()
```

## HOW

- `_reorder` runs on every `apply_snapshot` and `sort`, so both maps stay current.
- `_on_inline` in `main_window.py` already resolves the row through `index_of`. No other UI change.

## Tests

`tests/hub/ui/test_tree_model.py`:
- Group key `(R, 1)`, header row `(R, 5)`, child row `(R, 1)`:
  - `row_view(index_of((R, 1))).key == (R, 1)` (the child, not the header);
  - `row_view(index_of((R, 5))).key == (R, 5)`.
- The existing label-only case still passes.

`tests/hub/ui/test_work_groups.py`:

1. **Tree in Next tasks in groups.**
   - Build a real snapshot with `build_snapshot`:
     - registries: `rows.ROW_SELECTORS`, `assess.CONTRIBUTORS`, `view_modes.VIEW_MODES`, `links.LINK_INDEX_BUILDERS`, `groups.GROUPER`, no footer segments;
     - `Settings({"view_mode": "next_in_groups"})`;
     - an epic with no status and no assignee, one active child (`status-04` assigned to me), and one sleeping child (`status-01`, unassigned);
     - follow `tests/hub/ui/test_scale.py` for building `PublishInputs` / `StateView`.
   - Feed it to `HubTreeModel.apply_snapshot` and run `qtmodeltester.check(model, force_py=True)`.
   - Assert:
     - one top-level node with two children (one level deep: children have no rows);
     - the sleeping child is not dimmed (it is in `next_to_pick`);
     - the epic and the active child are dimmed (`GREY` foreground).
2. **Inline action on a grouped child and on a header.**
   - Use `make_hub_window` with a `FakeEngine` whose scripted snapshot has `groups=(GroupNode(key=(R, 1), label=…, row=header_row(R, 5), children=[child_row(R, 1)], summary="(0/1)"),)`.
   - Register an inline action, following `tests/hub/ui/test_window_actions.py::_window` / `_action`.
   - Emit `window._delegate.inline_clicked.emit("go", (R, 1))` → `runner.calls == [("go", (R, 1), None)]`.
   - Emit the same for `(R, 5)` → the call carries `(R, 5)`.
