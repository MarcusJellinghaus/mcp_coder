# Step 4 — DEBUG timing per tree repaint

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`
> (this file) only. Write the test first, then the code, then make the
> project's checks pass. One commit for this step.

## WHERE

- New `src/mcp_coder/hub/ui/tree_view.py`
- `src/mcp_coder/hub/ui/main_window.py` (`self.tree = HubTreeView(self)`)
- `docs/hub/architecture.md` (rule U7)
- New test `tests/hub/ui/test_tree_view.py`

## WHAT

```python
"""The hub's tree view: a QTreeView that logs the cost of each repaint at DEBUG."""

logger = logging.getLogger(__name__)   # "mcp_coder.hub.ui.tree_view"
REPAINT_MESSAGE = "Tree repaint %.1f ms wall, %.1f ms CPU"

class HubTreeView(QTreeView):
    def paintEvent(self, event: QPaintEvent) -> None:
        """Paint as QTreeView does; at DEBUG, log wall and UI-thread CPU time."""
```

## HOW

- `QTreeView.paintEvent` paints the whole viewport: every `data`/`multiData`,
  `index`, `parent` and delegate `paint` call of one repaint happens inside it,
  so one line per call aggregates the repaint.
- CPU time is the UI thread's own (`time.thread_time()`); wall minus CPU shows
  waiting, e.g. for the GIL.
- No floor and no aggregation window: DEBUG is opt-in.
- `main_window.py`: `from .tree_view import HubTreeView`; construct
  `HubTreeView(self)` instead of `QTreeView(self)`. Everything else that uses
  `self.tree` stays as is (it is still a `QTreeView`).

## ALGORITHM

```text
paintEvent(event):
    if not logger.isEnabledFor(DEBUG): super().paintEvent(event); return
    wall, cpu = perf_counter(), thread_time()
    super().paintEvent(event)
    logger.debug(REPAINT_MESSAGE, (perf_counter() - wall) * 1000, (thread_time() - cpu) * 1000)
```

## DATA

One DEBUG record per repaint on `mcp_coder.hub.ui.tree_view`.

## Tests (write first)

`tests/hub/ui/test_tree_view.py` (marker `hub_ui_integration`, `qtbot`):

- With `caplog.set_level(logging.DEBUG, logger="mcp_coder.hub.ui.tree_view")`,
  a shown `HubTreeView` with a small `HubTreeModel` logs a record matching
  `Tree repaint \d+\.\d ms wall, \d+\.\d ms CPU` after `viewport().repaint()`.
- At INFO, the same repaint logs no record on that logger.
- The hub window's `tree` is a `HubTreeView` (`make_hub_window` fixture).

## Docs

`docs/hub/architecture.md`, rule U7: add "At DEBUG, `HubTreeView` logs wall
and CPU time of every tree repaint (`hub/ui/tree_view.py`)."
