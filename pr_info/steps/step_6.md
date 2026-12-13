# Step 6 — `(done/total)` counter on every parent row

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`: every parent
row (any labels) shows ` (done/total)` after its title once; label-only group headers
keep their summary. Tests first, then code. One commit.

## WHERE
- `src/mcp_coder/hub/core/assess/epic.py`
- `src/mcp_coder/hub/core/columns/basic.py` — `_title_text`
- `src/mcp_coder/hub/ui/tree_model.py` — `_row_data`
- `src/mcp_coder/hub/core/groups.py` — head-node `summary=None`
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
- `groups.py` `WorkGroupGrouper.group`: an issue-headed node gets `summary=None`
  (today `_summary(links, head.key)`); label-only nodes keep `_summary(links, header)`.
  So `GroupNode.summary` only holds label-only header text and the row's counter
  comes from `PROGRESS` alone. Update the `GroupNode.summary` docstring (`model.py`)
  if it says otherwise.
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
- `test_groups.py`: `test_work_group_epic_row_heads_its_children` and
  `test_work_group_lone_epic_keeps_its_summary` (rename, e.g. `..._has_no_summary`)
  assert the head node's `summary is None`;
  `test_work_group_header_not_a_row_gives_label_only_node` keeps `summary == "(1/3)"`.
- `test_ignore_status.py`: the 2/5 and 5/5 epics' Title text ends with `(2/5)` / `(5/5)`;
  a non-epic parent at a real status keeps that status and shows `(1/3)`; a parent with
  `is_parent` but no progress shows no counter.
