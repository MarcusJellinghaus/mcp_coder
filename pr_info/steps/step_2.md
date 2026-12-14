# Step 2 — Persistence: `COLLAPSED_KEY` and its loader

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`:
add `COLLAPSED_KEY` and `load_collapsed` to `hub/ui/persistence.py`, tests
first. One commit; nothing reads or writes the key yet.

## WHERE
- `src/mcp_coder/hub/ui/persistence.py` — beside `TABLE_KEY` / `ZOOM_KEY`;
  add both names to `__all__`; mention the key in the module docstring.
- `tests/hub/ui/test_persistence_collapsed.py` (new; marker
  `hub_ui_integration`, importorskip `pytestqt` / `PySide6.QtWidgets`, since
  `persistence.py` imports PySide6).

## WHAT
```python
COLLAPSED_KEY = "collapsed"
"""Tree nodes the user collapsed: a sorted list of ``[repo, number]`` pairs."""

def load_collapsed(value: Any) -> set[GroupKey]:
    """Return the collapsed keys saved under ``COLLAPSED_KEY``; malformed parts are skipped."""
```
`GroupKey` imported from `..core.model`.

## ALGORITHM
```
if not isinstance(value, (list, tuple)): return set()     # None (reset_layout) → empty
for entry in value:
    if list/tuple of length 2 and isinstance(repo, str)
       and isinstance(number, int) and not isinstance(number, bool):
        keys.add((repo, number))
return keys
```

## DATA
- Stored form: `[["owner/repo", 7], ["", 0], ["", -1], ["label:bug", 0]]`.
- Sentinel shapes are accepted on purpose (empty repo, numbers 0 / -1,
  `label:` repos), so `parse_stored`'s rules are not reused.

## Tests (write first)
- `COLLAPSED_KEY == "collapsed"`.
- `None`, a dict, a string → empty set.
- Valid pairs (issue key and every sentinel shape) → set of tuples.
- Skipped: wrong length, non-str repo, `bool` number (`["o/r", True]`),
  float number, non-list entry; valid neighbours kept.
- Tuples as entries are accepted too.
