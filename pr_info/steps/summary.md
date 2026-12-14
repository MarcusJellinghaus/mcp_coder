# Summary — #1849 fix(hub): UI stalls of 0.5–7.5 s with only 17 rows

## Goal

Cut the UI stalls caused by **GIL contention × Python crossings per repaint**
(issue Finding 1): every call from Qt (C++) into a Python override has to take
the GIL, and while a `hub-*` worker (e.g. `build_snapshot`) holds it, each
crossing waits up to one switch interval. A 17-row repaint makes ≈ 2,567
`data()` + 255 `index()` + 238 `paint()` + 85 `parent()` calls today, plus the
`rowCount()` / `columnCount()` calls of `hasIndex`.

Two levers, plus diagnostics to verify them after merge:

1. Fewer crossings per repaint (model + delegate).
2. A lower GIL switch interval, so a waiting crossing gets the GIL sooner.
3. Per-thread CPU time in stall records, and DEBUG timing lines for repaint
   and `build_snapshot`.

Findings 2–5 of the issue need no change.

## Architectural / design changes

| Area | Before | After |
|---|---|---|
| `HubTreeModel.index()` | `hasIndex()` → 2 extra crossings (`rowCount`, `columnCount`) per call | Own bounds check in Python |
| `HubTreeModel.flags()` | Python override, same result as Qt's default → 1 crossing per painted cell | Removed; Qt's C++ default answers |
| `HubTreeModel.multiData()` | Not overridden: Qt's `initStyleOption` asks 7 roles → 7 `data()` crossings per cell | Overridden: one crossing per cell fills every requested role. `data()` and `multiData()` share one role resolver (`_value`) |
| Delegate role lookup | `CellDelegate.paint` makes up to 5 `data()` calls (chip, link, display, foreground, marker) | One `data(PAINT_ROLE)` call returning a `CellPaint` named tuple `(chip, link, marker, plain)` |
| Delegate installation | `CellDelegate` tree-wide → every cell's `paint` crosses into Python | `RowHeightDelegate` (only `sizeHint`) tree-wide; `CellDelegate(RowHeightDelegate)` only on the columns that paint something custom (a `chip`, a `link`, or `next_action`'s "!"). Plain cells paint in C++ |
| GIL switch interval | Python default 5 ms | `run_hub` sets 0.5 ms (`GIL_SWITCH_SECONDS`, the value measured in the issue) and restores the previous value on return |
| Tree view | Plain `QTreeView` | `HubTreeView(QTreeView)`: `paintEvent` logs wall and CPU time per repaint at DEBUG |
| Publish | `build_snapshot` untimed | `EnginePublish._publish` logs wall and CPU time per `build_snapshot` run, with the cached issue count, at DEBUG |
| Stall record | Duration + condensed stacks | Duration + one `CPU over stall: …` line (per-thread CPU time of the UI and `hub-*` threads between detection and end, via psutil) + condensed stacks. `MAX_STALL_TEXT` shrinks by the CPU line's cap, so the record still fits the diagnostics `MAX_TEXT` |

psutil is already a runtime dependency (`pyproject.toml`, used by
`hub/core/sources/cpu.py`); no dependency is added.

The decisions (from the issue and the plan review):

- The CPU window runs from stall **detection** to its end (no per-poll psutil
  call); the part before the threshold is crossed is not measured.
- Repaint DEBUG lines: one per tree repaint, no floor; DEBUG is opt-in.
- Switch interval: 0.5 ms, no new measurement.
- The call-count unit test bounds calls; it times nothing.

## Files

### Created

| File | Content |
|---|---|
| `src/mcp_coder/hub/ui/tree_view.py` | `HubTreeView` with timed `paintEvent` (step 4) |
| `tests/hub/ui/test_repaint_calls.py` | Python call count per repaint of a fixed 17-row tree (step 2) |
| `tests/hub/ui/test_tree_view.py` | DEBUG repaint line (step 4) |

### Modified

| File | Steps |
|---|---|
| `src/mcp_coder/hub/ui/tree_model.py` | 1 — `index()` bounds check, `flags()` override removed, `_value` resolver, `multiData`, `PAINT_ROLE`, `CellPaint` |
| `src/mcp_coder/hub/ui/delegate.py` | 2 — `RowHeightDelegate`, `paint` via `PAINT_ROLE`, `install_delegates` |
| `src/mcp_coder/hub/ui/main_window.py` | 2 (`install_delegates`), 4 (`HubTreeView`) |
| `src/mcp_coder/hub/ui/app.py` | 3 — switch interval |
| `src/mcp_coder/hub/core/engine_publish.py` | 5 — `build_snapshot` DEBUG line |
| `src/mcp_coder/hub/ui/stall.py` | 6 — per-thread CPU time |
| `src/mcp_coder/hub/core/stall_text.py` | 6 — `MAX_STALL_TEXT` lowered; `MAX_CPU_TEXT`, `format_cpu` |
| `docs/hub/architecture.md` | 2, 3, 4, 5, 6 — UI thread budget rules (new U8, U7 update) |
| `tests/hub/ui/test_tree_model_roles.py` | 1 |
| `tests/hub/ui/test_tree_model.py` | 1 |
| `tests/hub/ui/test_delegate.py`, `tests/hub/ui/test_attention_marker.py`, `tests/hub/ui/test_scale.py` | 2 — delegate setup through `install_delegates` |
| `tests/hub/ui/test_app.py` | 3 |
| `tests/hub/core/test_engine_footer_only.py` | 5 |
| `tests/hub/ui/test_stall.py`, `tests/hub/core/test_stall_text.py` | 6 |

## Steps

1. Model: `index()` bounds check, `multiData` override, `PAINT_ROLE`.
2. Delegate: `RowHeightDelegate` tree-wide, `CellDelegate` per custom column, `paint` via `PAINT_ROLE`; call-count test.
3. GIL switch interval in `run_hub`.
4. DEBUG timing per tree repaint (`HubTreeView`).
5. DEBUG timing per `build_snapshot` run.
6. Per-thread CPU time in stall records.

## After merge (not part of the steps)

A comparable hub session (≈ 17 rows) logs no stall ≥ 1 s and few ≥ 0.5 s;
the cause of any remaining stall is written into issue #1849.
