# Step 8 — Chart dialog: Show done checkbox

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 8** from `pr_info/steps/step_8.md`: the chart window gets a Show done checkbox (default on) that hides and shows the done rows and the Done lane; its state is not remembered. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/ui/chart_dialog.py`
- `tests/hub/ui/test_chart_dialog.py`

## WHAT

```python
def shown_payload(payload: ChartPayload, show_done: bool) -> ChartPayload:
    """Return ``payload``, or a copy without done items when ``show_done`` is off."""
```

`ChartDialog`:

- New `self.show_done = QCheckBox("Show done", self)`, checked by default, added above the buttons. `toggled` → `self.canvas.set_payload(shown_payload(self.payload, checked))`. Not persisted.
- `set_payload` keeps the full payload in `self.payload` and gives the canvas `shown_payload(self.payload, self.show_done.isChecked())`.
- `__init__` builds the checkbox before the first `set_payload` / canvas payload.

## HOW

- Imports: `QCheckBox`; `dataclasses.replace` for `shown_payload`.
- `open_dependency_chart` is unchanged (`set_payload` handles a reused dialog, keeping its checkbox state).
- The layout adds a Done lane only when the payload has done items, so a payload without them also has no lane.

## DATA

`dialog.payload` is always the full payload (used by `on_snapshot` and dialog reuse); `dialog.canvas.payload` is what is drawn.

## Tests (write first)

In `tests/hub/ui/test_chart_dialog.py` (`hub_ui_integration`):

1. `shown_payload(payload, False)` drops exactly the done items; `shown_payload(payload, True)` returns the payload unchanged.
2. The checkbox is checked by default. Unchecking it removes done items from `dialog.canvas.payload` and the Done lane (`canvas.chart_layout.done_header is None`); checking it restores them. `dialog.payload` keeps the done items throughout.
3. With Show done off, a new `set_payload` (snapshot follow or reuse) still hides done items.
