# Step 2 — Status cell, state, reason and progress per item (core payload)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 2** from `pr_info/steps/step_2.md`: each chart item carries the main view's Status text and chip, a state class, a short reason and the epic progress. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/core/dependency_chart.py`
- `tests/hub/core/test_dependency_chart.py`

## WHAT

```python
ChartState = Literal["done", "error", "attention", "waiting", "progress", "other"]

@dataclass(frozen=True)
class ChartItem:
    ...                                  # existing fields unchanged
    status_chip: str | None = None       # "#rrggbb" or None
    state: ChartState = "other"
    reason: str = ""                     # short text drawn in the bar; "" for none
    progress: str = ""                   # "(d/t)" for a parent with progress, else ""
    done: bool = False                   # used from step 3 on

def _status_cell(row: RowView | None, issue: IssueData, catalogue: LabelCatalogue) -> tuple[str, str | None]:
    """Return the Status text and chip: the row's rendered Status cell, else from the catalogue."""

def _state(attention: Attention, status: StatusInfo | None, held: bool, assigned: bool) -> ChartState:
    """Return the state class; precedence red > yellow > waiting > in progress > other."""

def _row_state(row: RowView | None, issue: IssueData, key: IssueKey,
               links: LinkIndex, catalogue: LabelCatalogue, origin: IssueKey) -> tuple[ChartState, str]:
    """Return (state, reason) from the row, or from the issue and the catalogue without a row."""
```

Remove the old `_status_text`. `status` now holds the main view's text.

## HOW

- Rows: `rows = {r.key: r for r in snapshot.scope_rows if r.kind == "issue"}`. Cell: `row.render.get("status")` → `(cell.text, cell.chip)`. If the cell is missing, use the fallback.
- Imports: `Attention`, `RowView`, `StatusInfo` from `.model`; `progress_text` from `.assess.epic`; `AWAITING_BLOCKER_ID` from `.assess.awaiting_blocker`; `ignore_reasons` from `mcp_coder.workflow_utils.issue_helpers`; `Literal` from `typing`.
- Progress: `progress_text(*links.progress[key]) if key in links.progress else ""`.

## ALGORITHM

Catalogue fallback for `_status_cell` (must match `columns/basic.py` `_status_text` / `_status_chip`; the pending label is not used):

```
if (ign := catalogue.ignore_status_label(issue["labels"])): return ign.name, f"#{ign.color}"
names = status_labels(issue["labels"])
if len(names) == 1 and (info := catalogue.status(names[0])): return names[0].removeprefix("status-"), f"#{info.color}"
return ("?" if names else ""), None
```

**Overlap with #1919** (no native blocker). #1919 shows `—` in the Status cell of an issue without a status label. The catalogue fallback for an issue with no status label must match #1919, whichever of the two lands second. Before implementing, check `columns/basic.py` `_status_text`: if #1919 has landed and it returns `—` there, the last line returns `("?" if names else "—"), None`, and test 1 expects `—`. Members with a row need no change: they copy `row.render["status"]`.

`_state`:

```
if attention >= RED or (status and status.failure): return "error"
if attention == YELLOW: return "attention"
if held or (status and (status.default or status.internal_id == AWAITING_BLOCKER_ID or status.category == "bot_pickup")): return "waiting"
if status and (status.category == "bot_busy" or (status.category == "human_action" and assigned)): return "progress"
return "other"
```

`_row_state`:

- With a row, the inputs are `row.attention`, `row.status`, `row.held` and `row.assignment != "none"`.
- Without a row:
  - With an ignore_status label (`catalogue.ignore_status_label(issue["labels"])` is set): status = `None`, and the attention comes from labels only. That gives `NONE`: an `IgnoreLabel` carries no attention level. The `status-*` labels are not read, the same as `_status_cell` and `assess/status.py`, so a status label beside it adds no status-driven state and no `RED` for 2+ or unknown status labels.
  - Otherwise:
    - status = the single known status label's `StatusInfo`
    - attention:
      - `RED` for 2+ or unknown status labels, or for `info.attention` of `"red"` / `"dark_red"`
      - `YELLOW` for `info.attention == "yellow"`
      - else `NONE`
  - held = `bool(links.open_blockers.get(key)) or has_open_blocker(issue) or bool(ignore_reasons(issue["labels"], False, catalogue.ignore_labels))`
  - assigned = `bool(issue["assignees"])`
- Reason:
  - `"error"` / `"attention"` with a row → `row.attention_reasons[0]` if any
  - `"waiting"` with `links.open_blockers.get(key)` → `f"waiting for {short_ref(origin, blockers[0])}"`
  - `"progress"` with `row.assignment == "me"` and `row.status.category == "human_action"` → `"your turn"`
  - else `""`

Parents get a state too; the UI draws parents with the summary colour.

## DATA

`ChartItem(..., status="04:plan-review", status_chip="#xxxxxx", state="waiting", reason="waiting for #3", progress="(1/4)")`

## Tests (write first)

In `tests/hub/core/test_dependency_chart.py`:

1. Update `test_item_fields_follow_the_issue_and_its_status`: `status == "04:plan-review"` with the catalogue chip. An unknown label gives `"?"` and chip `None`.
2. A member with a row in `scope_rows` takes `row.render["status"]` text and chip (build the row with `make_row(key=..., status=catalogue.status(...))`).
3. An ignore_status label (`Epic`) in the fallback gives the label name and its colour.
4. `_state` parametrised, one case per row of the precedence table, plus precedence pairs: red beats waiting, yellow beats in progress, waiting beats in progress.
5. Reasons: an open blocker gives `waiting for #N`; a row with attention reasons gives the first reason; a human step assigned to me gives `your turn`.
6. A parent with `links.progress` gets `progress == "(d/t)"`.
7. A member without a row that carries an ignore_status label plus a status label (for example `Epic` plus a `bot_busy` or a red-attention status label): the Status cell is the ignore label's name and colour, and the state ignores the status label. It is not `"progress"` or `"error"`, and it is `"other"` unless the hold rules make it `"waiting"`.
