# Summary — #1662 Hub responsiveness: UI thread budget

## Goal

The hub window sometimes stops responding. This change writes down a **UI thread budget** (`docs/hub/architecture.md`), implements its rules, and adds a **stall logger** that confirms the result.

The issue body (#1662) is the requirement source; this plan is its simplified implementation (KISS review agreed in the discussion).

## Architectural / design changes

| # | Change | Where | Replaces |
|---|---|---|---|
| U1 | **Render stage (core).** Right after the highlight stage, each scope row gets precomputed per-column values `CellRender(text, colour, grey, sort_key, filter_values, link, chip)` keyed by column id (`RowView.render`), the relation prefix / tooltip lines (`RowView.relation_prefix`, `relation_lines`) and the inline action id (`RowView.inline_action`). One `dataclasses.replace` per row sets `dimmed` and all of these (`apply_highlight(..., finish=...)`). The new fields are `compare=False` (they follow entirely from the other fields and the fixed column set). | new `hub/core/render.py`; `view_modes.py`; `publish.py`; `model.py` | `ColumnSpec` functions run on every `data()` call |
| U1 | **Inline action at publish time.** `inline_action()` moves Qt-free to `hub/core/actions/base.py`; `Registries.actions` added; `applies` gets a provisional snapshot (`issues`, `global_facts`, `links`, no rows). `RowDraft.inline_action` (unused hook) removed. The UI maps id → `Action`. | `actions/base.py`, `publish.py`, `assess/base.py`, `ui/tree_model.py` | `applies` of every row action per Next Action paint |
| U1 | **Model as lookup.** `HubTreeModel.data()` checks the role first and only reads `render.cell(row, spec)`; hex → `QColor` through `functools.lru_cache`; the header band is computed once per applied snapshot. Tooltips (`spec.tooltip`) and `refusal` stay lazy. `CellDelegate` is unchanged: its role reads are now lookups. | `ui/tree_model.py` | per-call colour construction, palette reads |
| U1 | **Filters read precomputed values.** `apply_filters` gets lookup functions; `distinct_values` reads `row.render`. `filters.py` keeps its API. | `publish.py`, `filters.py` | `spec.filter_values` per row per publish / popup |
| U2 | **Object reuse on the worker.** After a full build, a row equal to the previous *published* row is replaced by the previous object; if every group node is equal the previous `groups` tuple is reused. | `publish.reuse_previous`, `engine.py` | always-new `RowView`s |
| U3 | **Conditional model apply.** `snapshot.groups is previous.groups` → only `self._snapshot` is updated. Otherwise `dataChanged` for rows that are new objects (identity only), and `_reorder()` (`layoutChanged`) only when membership, a header row (`GroupNode.row`), group/child order in the snapshot, or the active sort column's sort key changed. | `ui/tree_model.py` | `_reorder()` + value compare on every snapshot |
| U4 | **Footer-only publishes.** A successful `cpu` poll whose result carries only global facts calls `publish(footer_only=True)`. The engine then republishes the previous rows/groups with a fresh envelope (repos, sources, cycles, global facts with the previous `STATUS_ROWS`, `taken_at`, pause, config error) and footer — unless the global stale set changed, the pause state changed, the stale deadline (computed once per full build: earliest future `fetched_at + 3 × interval` over facts the build reads; none while paused) passed, or the last full build is ≥ 30 s old. `tick()` submits a full publish when registry (`==`), intervals or pause state change. | `engine_sources.py`, `engine.py`, `publish.py`, `staleness.py` | full `build_snapshot` every 3 s |
| U5 | **Extensions skip unchanged snapshots.** Tray: icon/tooltip only when `(worst level, count)` changes; `diff` / `attention_count` skipped when `scope_rows is prev.scope_rows`. Filter header: repaint only when the filtered column set changes. | `ui/tray.py`, `ui/filter_header.py` | repaint + shell call per snapshot |
| U6 | **Settings writes off the UI thread.** Opt-in `hub-settings` daemon writer in `SettingsStore` (`start_writer()`, `flush()`, `close()`); `update` stays synchronous in memory, the writer serialises under the lock and writes outside it, coalescing. `build_engine` turns it on; `engine.stop()` calls `close()` (flushes) before `stop_all()` and `_resources.close()`. | `core/settings.py`, `core/app.py`, `core/engine.py` | disk write + 50 ms retry under the store lock on the UI thread |
| U7 | **Stall logger.** `QTimer` heartbeat (100 ms) + watcher thread `stall-watch`; when the UI is late beyond the threshold it takes one stack sample of the UI thread and every `hub-*` thread and logs once when the beat resumes to `mcp_coder.hub.ui.stall` (WARNING > 500 ms; 200 ms when the hub.log / log-dock handler is at DEBUG; gaps > 30 s dropped). Installed only from `run_hub`, stopped in its `finally`. | new `hub/ui/stall.py`, `ui/app.py` | — |

Unchanged on purpose: core stays Qt-free (D-90, D-97); column specs stay the single definition of a column; incremental model apply (no reset); `QtSnapshotBridge` latest-wins; the engine stays in-process (process split only if the stall logger shows GIL contention — recorded manually on the issue after a real run, not part of these steps).

### Agreed simplifications (vs. the issue's implementation ideas)

- No new delegate role: existing roles become lookups.
- UI "unchanged" decisions by identity only (`is`); a non-identical but equal row just gets a harmless `dataChanged`.
- `GroupNode.summary` already is the per-group overlay; nothing new.
- Stale deadline computed once per full build (`tick()` forces a full build whenever intervals change). It leaves out the facts of footer-only producers (`cpu`): footer-only publishes refresh them, so a deadline frozen at the full build would go stale. The per-publish stale-globals comparison catches their staleness instead.
- One stack sample per stall.
- Header band refreshed per applied snapshot (theme change shows at the next snapshot).
- `render.cell(row, spec)` falls back to computing the value when a row lacks it (hand-built test rows with custom columns); production rows always carry every registered column (asserted by a test).

## Files

### Created

| Path | Step |
|---|---|
| `src/mcp_coder/hub/core/render.py` | 2, 3 |
| `src/mcp_coder/hub/ui/stall.py` | 11 |
| `tests/hub/core/test_render.py` | 2, 3 |
| `tests/hub/core/test_publish_reuse.py` | 5 |
| `tests/hub/core/test_publish_footer_only.py` | 9 |
| `tests/hub/core/test_engine_footer_only.py` | 9 |
| `tests/hub/core/test_settings_writer.py` | 10 |
| `tests/hub/ui/test_tree_model_apply.py` | 6 |
| `tests/hub/ui/test_stall.py` | 11 |

### Modified

| Path | Step |
|---|---|
| `docs/hub/architecture.md`, `docs/hub/data-model.md` | 1 |
| `src/mcp_coder/hub/core/model.py` (`RowView` fields) | 2 |
| `src/mcp_coder/hub/core/view_modes.py` (`finish` hook) | 2 |
| `src/mcp_coder/hub/core/publish.py` | 2, 3, 5, 9 |
| `src/mcp_coder/hub/core/filters.py` (`distinct_values`) | 2 |
| `src/mcp_coder/hub/core/columns/base.py` (docstring) | 2 |
| `src/mcp_coder/hub/core/actions/base.py` (`inline_action`) | 3 |
| `src/mcp_coder/hub/core/assess/base.py` (remove `RowDraft.inline_action`) | 3 |
| `src/mcp_coder/hub/core/engine.py` | 3, 5, 9, 10 |
| `src/mcp_coder/hub/core/engine_sources.py` | 9 |
| `src/mcp_coder/hub/core/staleness.py` (`next_stale_at`) | 9 |
| `src/mcp_coder/hub/core/settings.py` | 10 |
| `src/mcp_coder/hub/core/app.py` | 10 |
| `src/mcp_coder/hub/ui/tree_model.py` | 3, 4, 6 |
| `src/mcp_coder/hub/ui/favourites.py` (docstring) | 6 |
| `src/mcp_coder/hub/ui/tray.py` | 7 |
| `src/mcp_coder/hub/ui/filter_header.py` | 8 |
| `src/mcp_coder/hub/ui/app.py` | 11 |
| `tests/hub/conftest.py` (`make_row`) | 2 |
| `tests/hub/core/test_publish.py`, `tests/hub/core/assess/test_base.py`, `tests/hub/core/actions/test_base.py`, `tests/hub/core/test_view_modes.py`, `tests/hub/core/test_filters.py` | 2, 3 |
| `tests/hub/ui/test_delegate.py`, `test_merge_ui.py`, `test_window_actions.py`, `test_work_groups.py`, `test_tree_model_roles.py` | 3, 4 |
| `tests/hub/ui/test_tray.py` | 7 |
| `tests/hub/ui/test_filter_header.py` | 8 |
| `tests/hub/core/test_app.py`, `tests/hub/core/test_engine_stop.py` | 10 |
| `tests/hub/ui/test_app.py` | 11 |
| `tests/hub/ui/test_scale.py` | 12 |

## Steps

1. Docs: UI thread budget section, architecture §3/§4/§5, data-model §4.10.
2. Core render values (`render.py`, `RowView` fields, `finish` hook, filter lookups, `make_row`).
3. Inline action at publish time (core + model id mapping).
4. Model `data()` as lookups + colour cache + header band per snapshot.
5. Object reuse on the worker (`reuse_previous`).
6. Conditional model apply (skip path, identity `_store_values`, conditional `_reorder`).
7. Tray skips unchanged snapshots.
8. Filter header repaints only on filter changes.
9. Footer-only publishes with staleness guard and `tick()` triggers.
10. Async settings writer.
11. Stall logger.
12. `test_scale.py` rework (new-object snapshots, view attached).

## Checks (every step)

- `mcp__mcp-tools-py__run_format_code`, `run_mypy_check`, `run_ruff_check`.
- Pytest on the changed modules' tests with the unit filter from `.claude/CLAUDE.md`; UI test files (`tests/hub/ui/`, marker `hub_ui_integration`, needs only local Qt) with `markers=["hub_ui_integration"]` and the file paths.
- Full unit suite once at the end of each step.
- Files stay ≤ 750 lines; put new tests into the new test files listed above.
