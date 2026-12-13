# Step 3 — "Label: X" groups (lift + publish)

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Steps 1–2 are done (`extra_labels` selector, `LABELS` cell). Write the tests first,
then the code. One commit: tests + implementation, checks passing.

## WHERE
- Modify `src/mcp_coder/hub/core/groups.py`
- Modify `src/mcp_coder/hub/core/publish.py` (call site + module docstring stage list)
- Modify `tests/hub/core/test_groups.py`
- Create `tests/hub/core/test_publish_extra_labels.py` (model it on `tests/hub/core/test_publish_favourites.py`)

## WHAT
`groups.py`:
```python
LABEL_GROUP_PREFIX = "label:"
"""Key prefix of the label groups; their key is ``(f"label:{name.casefold()}", 0)``."""

def is_pinned_group(key: GroupKey) -> bool:
    """Return whether ``key`` is the Favourites group or a label group (kept first under any sort)."""

def _remove_rows(nodes: Sequence[GroupNode], keys: AbstractSet[IssueKey]) -> list[GroupNode]:
    """Remove the rows of ``keys``; a node losing its header keeps a label-only header, an emptied node is dropped."""

def lift_label_groups(
    nodes: Sequence[GroupNode],
    rows: Sequence[RowView],
    labels: Sequence[str],
    favourites_lifted: bool,
) -> list[GroupNode]:
    """Move the label-only rows into one "Label: <name>" group per chosen label.

    Label-only: ``extra_labels`` picked the row and no other selector did;
    with ``favourites_lifted`` False (Show favourites off) favourite selectors
    may have picked it too, so such a favourite is not left as a loose node.
    """
```
- `_remove_rows` is the loop now inside `lift_favourites`; `lift_favourites` calls it (behaviour unchanged).
- Imports: `EXTRA_LABELS` from `.rows.extra_labels`, `FAVOURITE_SELECTORS` from `.rows.favourites`, `LABELS` from `.assess.status`.

`publish.py`, right after the favourites lift:
```python
groups = lift_favourites(grouped, rows) if filters.show_favourites else grouped
groups = lift_label_groups(
    groups,
    rows,
    clean_extra_labels(settings.get(EXTRA_LABELS_KEY, [])),
    favourites_lifted=filters.show_favourites,
)
```
Import `EXTRA_LABELS_KEY`, `clean_extra_labels` from `.rows.extra_labels` and `lift_label_groups` from `.groups`.
Ordering rule (issue #1813): the label lift runs right after the favourites lift and before #1806's
group-header attention pass. If that pass exists when this step is implemented, insert the
`lift_label_groups` call between the favourites lift and that pass.
Add "→ label groups lift" after "favourites lift" in the module docstring's stage list
(before the group-header attention pass when it is listed there).

## ALGORITHM
```
is_pinned_group(key): key == FAVOURITES_KEY or (key[1] == 0 and key[0].startswith(LABEL_GROUP_PREFIX))
lift_label_groups(nodes, rows, labels, favourites_lifted):
    others_ok = frozenset() if favourites_lifted else FAVOURITE_SELECTORS
    buckets = {label.casefold(): (label, []) for label in labels}   # order of labels
    for row in rows where EXTRA_LABELS in row.selected_by
                      and set(row.selected_by) - {EXTRA_LABELS} <= others_ok:
        have = {l.casefold() for l in row.cells.get(LABELS) or ()}
        first = next((f for f in buckets if f in have), None); if first: append row
    groups = [GroupNode((f"label:{f}", 0), f"Label: {name}", None, members, None) for non-empty buckets]
    if not groups: return list(nodes)
    rest = _remove_rows(nodes, {keys of lifted rows}); at = 1 if rest and rest[0].key == FAVOURITES_KEY else 0
    return [*rest[:at], *groups, *rest[at:]]
```

## DATA
- Label group: `GroupNode(key=("label:bug", 0), label="Label: bug", row=None, children=[...], summary=None)`; children keep the order of `rows`.
- A label-only row whose `LABELS` cell has no chosen label is not lifted (stays in place).

## Tests
`test_groups.py`:
- No labels / no label-only rows → nodes unchanged.
- Label-only row moves out of its work group (header moved → label-only header; emptied node dropped).
- A row with `selected_by` `("active", "extra_labels")` is not moved (either `favourites_lifted` value).
- A row with `selected_by` `("favourites", "extra_labels")`: moved with `favourites_lifted=False`; not moved with `favourites_lifted=True`.
- Two chosen labels on one row → goes into the first in `labels` order; groups follow `labels` order.
- Placement: right after a leading Favourites node; first without one.
- `is_pinned_group`: Favourites, label key → True; work-group key, `PR_GROUP_KEY` → False.
- Existing `lift_favourites` tests still pass.

`test_publish_extra_labels.py` (real `ROW_SELECTORS` + `CONTRIBUTORS`, settings with `view.extra_labels`) — the acceptance cases:
- `["bug"]`: an open `bug` issue no other selector lists is in group "Label: bug"; an active `bug` issue stays in its normal group.
- `[]` → no label group.
- View mode `all` → no label group.
- A column filter excluding `bug` on `labels`, or a Show toggle hiding the row, removes it from the group (group gone when empty).
  The column-filter case must build the registries with `columns=COLUMNS` (or at least `LABELS_COLUMN`):
  `build_snapshot` ignores filters of columns not in `registries.columns`, so without it the filter is silently dropped.
- Show favourites on with a favourite → label group is second.
- A favourite `bug` issue (favourite label + chosen `bug`): Show favourites on → in Favourites, not in "Label: bug";
  Show favourites off → in "Label: bug", not a loose top-level node.
