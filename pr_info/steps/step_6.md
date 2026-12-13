# Step 6 — `(done/total)` counter on every parent row

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`: every parent
row (any labels) shows ` (done/total)` after its title once; label-only group headers
keep their summary. Tests first, then code. One commit.

## WHERE
- `src/mcp_coder/hub/core/assess/epic.py`
- `src/mcp_coder/hub/core/columns/basic.py` — `_title_text`
- `src/mcp_coder/hub/ui/tree_model.py` — `_row_data`
- `docs/hub/data-model.md` (`progress` row), `docs/hub/data-inventory/work-groups.md`
- `tests/hub/core/assess/test_epic.py`, `tests/hub/core/columns/test_basic.py`,
  `tests/hub/ui/test_tree_model.py`, `tests/hub/core/assess/test_ignore_status.py`,
  `tests/hub/core/test_groups.py`

## WHAT
```python
# assess/epic.py
PROGRESS: CellKey[tuple[int, int]] = CellKey("progress")
"""``(done, total)`` sub-issues of a parent row; unset without listed sub-issues."""
```

## HOW
- `EpicContributor.contribute`: when `progress` exists, also `draft.set_cell(PROGRESS, progress)`;
  the `epic: d/t done` why-line stays. Update the module docstring (the tree no longer
  reads progress through `GroupNode.summary` for rows).
- `columns/basic.py`: import `PROGRESS` from `..assess.epic`; `_title_text` appends
  ` ({done}/{total})`. Sort key stays `row.title.casefold()`; tooltip unchanged.
- `tree_model._row_data`: delete the two lines appending `node.summary` to the Title.
  `_label_data` (label-only headers) unchanged.
- `groups.py` unchanged: issue-headed nodes keep `summary=_summary(links, head.key)`.
  Removing the `node.summary` append from `_row_data` is what prevents a double
  counter on a header row. The summary must stay on issue-headed nodes because
  `lift_favourites` turns such a node into a label-only header with
  `dataclasses.replace(node, row=None, ...)` when its head row moves to Favourites,
  and that header (rendered by `_label_data`) still needs the `(done/total)` counter.
- Docs: `(3/10)` is shown after the title of every parent row and in label-only group headers.

## ALGORITHM
```
marker = "★ " if local favourite else ""
text = f"{marker}{row.title}"
if (progress := row.cells.get(PROGRESS)) is not None:
    text += f" ({progress[0]}/{progress[1]})"
return text
```

## DATA
Title text e.g. `"Epic title (2/5)"`.

## Tests (write first)
- `test_epic.py`: cell set to `(2, 5)` for a key in `links.progress`; unset otherwise.
- `test_basic.py`: Title text with `PROGRESS` → `"Issue 1 (2/5)"`; with favourite marker → `"★ Issue 1 (2/5)"`; sort key without counter.
- `test_tree_model.py`: rewrite `test_row_group_summary_is_appended_to_the_title`:
  a header row whose title text already has `(1/2)` and node summary `(1/2)` shows
  `"Issue 1 (1/2)"` once; label-only header test (`"Epic (3/10)"`) unchanged; a child
  row (nested sub-epic) with `PROGRESS` shows its own counter.
- `test_groups.py` (existing summary tests unchanged): new test — a work group whose
  epic head row is a favourite; after `WorkGroupGrouper().group(...)` then
  `lift_favourites(...)`, the label-only header left behind (`row is None`, remaining
  children) keeps `summary == "(d/t)"` (e.g. `"(1/3)"`), so the header still shows the counter.
- `test_ignore_status.py`: the 2/5 and 5/5 epics' Title text ends with `(2/5)` / `(5/5)`;
  a non-epic parent at a real status keeps that status and shows `(1/3)`; a parent with
  `is_parent` but no progress shows no counter.
