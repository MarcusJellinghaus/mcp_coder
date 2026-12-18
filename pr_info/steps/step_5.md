# Step 5 — Layout: Status column and Done lane

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 5** from `pr_info/steps/step_5.md`: the chart layout gets a Status column after the label and a Done lane before step 1. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/core/chart_layout.py`
- `tests/hub/core/test_chart_layout.py`

## WHAT

```python
@dataclass(frozen=True)
class ChartMetrics:
    ...                              # existing fields
    status_width: float = 0.0
    """The Status column between the label and the steps."""

@dataclass(frozen=True)
class ItemBox:
    key: IssueKey
    label: Rect
    status: Rect                     # new: the row's Status cell
    bar: Rect | None
    summary: bool

@dataclass(frozen=True)
class ChartLayout:
    ...                              # existing fields
    done_header: Rect | None         # new: the Done lane's header cell; None without done items
```

`colour_role` is not changed in this step (step 6 changes it together with `COLOURS`).

## HOW

The column x positions are:

| Column | x |
|---|---|
| label | `0` |
| status | `label_width` |
| Done lane | `label_width + status_width` |
| steps | `steps_x = label_width + status_width + done_width` |

`done_width = metrics.step_width if any(item.done for item in payload.items) else 0.0`.

`_bar` takes `steps_x` (and `done_x`) instead of reading `label_width`. Layout width = `steps_x + payload.steps * step_width`.

## ALGORITHM

```
done_x = metrics.label_width + metrics.status_width
done_w = metrics.step_width if any(i.done for i in payload.items) else 0.0
steps_x = done_x + done_w
bar(done item)   = Rect(done_x, row_top + margin, done_w * BAR_FRACTION, row_height - 2 * margin)
bar(other items) = as today, with steps_x as the left edge
status cell = Rect(metrics.label_width, row_top, metrics.status_width, row_height)
```

## DATA

- `ItemBox.status` is set for every row.
- `ChartLayout.done_header = Rect(done_x, 0, done_w, header_height)` when there are done items, else `None`.
- `steps` header cells start at `steps_x`.

## Tests (write first)

In `tests/hub/core/test_chart_layout.py`:

1. Existing tests keep passing with `status_width` left at 0 and no done items.
2. With `status_width=50`, the step headers and bars shift right by 50, and each `ItemBox.status` spans x 200..250.
3. A payload with a done item (add one with `replace(item, done=True, step=0, last_step=0)`, or build one through `chart_payload` with a closed sub-issue ref): the Done lane is one step wide, `done_header` is set, the done bar lies inside the lane, and step 1 starts after the lane.
4. A payload without done items: `done_header is None` and the steps start right after the Status column.
