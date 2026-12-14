# review-implementation review log 1

## Round 1 — 2026-12-14

**Findings**:

`src/mcp_coder/hub/ui/tree_view.py:30` — medium — At DEBUG, every tree repaint (hover repaints included) writes one log line on the UI thread. That line goes synchronously to the `RotatingFileHandler` (`hub/core/log_handlers.py:79`) and the ring buffer that feeds the log dock. This is file I/O on the UI thread, which `docs/hub/architecture.md` U6 forbids. It also adds load to the DEBUG session (0.2 s stall threshold) that the lines are meant to measure. Rate-limit or aggregate the lines, for example one summary per N repaints or per second.
`src/mcp_coder/hub/ui/delegate.py:70` — low — `_MARKER_COLUMN = "next_action"` repeats `tree_model._NEXT_ACTION` (`tree_model.py:133`). If the column id changes in one place only, the marker column loses its `CellDelegate` and the "!" stops painting. Use one shared constant.
`src/mcp_coder/hub/ui/tree_model.py:669` — low — `CHIP_ROLE` has no production reader left: the delegate now gets the chip from `PAINT_ROLE`, and only tests read `CHIP_ROLE`. It is dead code that this change created; remove it or fold it into `PAINT_ROLE`.

**Decisions**:

tasks

- src/mcp_coder/hub/ui/tree_view.py:30 — stop writing one DEBUG log line per tree repaint on the UI thread. Aggregate the repaint timings, for example by accumulating count, total wall time, total CPU time and max wall time, and emit one DEBUG summary line per second or per N repaints. Keep the per-repaint measurement cheap and skip all of it when DEBUG is not enabled. Update or add tests for the aggregation and emission behaviour.
- src/mcp_coder/hub/ui/delegate.py:70 — remove the duplicated `_MARKER_COLUMN = "next_action"` literal. Use one shared constant for the next-action column id, either by exposing tree_model's `_NEXT_ACTION` under a public name or by moving it to a module that both files import. The delegate and the model must reference the same symbol.
- src/mcp_coder/hub/ui/tree_model.py:669 — remove `CHIP_ROLE` now that the delegate reads the chip from `PAINT_ROLE`. Delete its data() branch and constant, and change the tests that read `CHIP_ROLE` to assert on the chip carried by `PAINT_ROLE`.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
