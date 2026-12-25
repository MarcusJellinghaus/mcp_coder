# Step 3: a collapsed closed-epic group stays collapsed

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step only
(`pr_info/steps/step_3.md`). Steps 1 and 2 are done. Write the tests first,
then the code, then run the project's checks. One commit for this step.

## WHERE

- `src/mcp_coder/hub/ui/expansion.py` — `prune_collapsed`, new private helper
- `tests/hub/ui/test_expansion.py`

## WHAT

```python
def _parent_keys(nodes: Sequence[GroupNode]) -> Iterator[GroupKey]:
    """Yield the key of every node with children, at any depth."""

def prune_collapsed(keys: Set[GroupKey], snapshot: HubSnapshot) -> set[GroupKey]:
    # signature unchanged
```

## HOW

In `prune_collapsed`, compute `in_tree = set(_parent_keys(snapshot.groups))`
once, and keep a key that is in `in_tree` before the trusted/closed check.
Import `GroupNode` from `..core.model` and `Iterator`, `Sequence` from
`collections.abc`. Update the `prune_collapsed` docstring ("a key whose node
is still in the tree is always kept") and the matching sentence of the module
docstring if it states the pruning rule.

Top-level nodes of open groups are remembered by their header issue, which is
open, so pruning never touched them; a closed-epic group has no header entry,
so its expansion key is its node key, which `_parent_keys` yields.

## ALGORITHM

```
in_tree = set of node keys with children in snapshot.groups (recursive)
for key in keys:
    if key in in_tree: keep; continue
    existing trusted / closed-or-missing rule
```

## DATA

Unchanged: `set[GroupKey]`.

## TESTS

`tests/hub/ui/test_expansion.py`:

- `prune_collapsed` unit test: `_prune({(R, 10)}, issues=..., groups=...)`
  with issue 1 open (the scope row, so the repo is trusted) and issue 10
  closed, `groups` holding a label-only node `(R, 10)` with a leaf child →
  `(R, 10)` is kept.
  `test_prune_drops_a_closed_issue` stays as is (no node in the tree).
- window test, after `test_collapse_survives_a_refresh_and_a_sort`: snapshots
  with a label-only node `(R, 10)` holding leaves of closed rows 11 and 12,
  issue 10 closed, repos `TRUSTED`; the second snapshot adds a new top-level
  row. Collapse `(R, 10)`, emit the second snapshot, then `window.model.sort(0)`
  → `(R, 10)` stays collapsed and stays in `window.expansion.collapsed`.

These tests need a Qt window (`qtbot`, `make_hub_window`) like the existing
tests of this file. `tests/hub/ui/test_expansion.py` sets a file-level
`pytestmark = pytest.mark.hub_ui_integration`, so the unit filter deselects
both new tests. Run this file with `markers=["hub_ui_integration"]`
(`extra_args=["tests/hub/ui/test_expansion.py"]`) so the new prune and window
tests actually run; they need only local Qt.
