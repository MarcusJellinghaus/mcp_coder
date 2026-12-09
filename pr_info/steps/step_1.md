# Step 1 — Docs: the UI thread budget (design first)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement only this step: documentation changes in `docs/hub/architecture.md` and `docs/hub/data-model.md`. No code changes. Commit once.

## WHERE

- `docs/hub/architecture.md`
- `docs/hub/data-model.md`

## WHAT

1. **New section** in `docs/hub/architecture.md`, placed as `### UI thread budget` at the end of §4 Runtime (after "Concurrency with the CLI"). Content (adapt wording, keep the rules and their ids):

   ```markdown
   ### UI thread budget

   The UI thread renders; it does not compute row values, wait for workers or write files. Budget: per snapshot, UI work grows with the rows that changed, not with the row count; per paint, cell values are lookups. Target: no UI stall above 200 ms at 10,000 rows (UAT).

   | Rule | What | Where |
   |---|---|---|
   | U1 Render-ready values | Once per snapshot, on the publish worker, right after the highlight stage: per row and column the text, the column's own colour (hex), a grey flag, the sort key, the filter values, the link text and the chip colour (`RowView.render`), the relation prefix and tooltip lines, and `RowView.inline_action`. `HubTreeModel.data()` and `CellDelegate` only look them up; the UI resolves hex, attention tints, `GREY` and palette colours through a cache. Tooltips and `refusal` stay lazy (read one at a time). | `hub/core/render.py`, `hub/ui/tree_model.py` |
   | U2 Object reuse | After a full build, a row equal to the previous published row is the previous object; equal group nodes reuse the previous `groups` tuple. The UI infers "unchanged" only from identity (`is`). | `publish.reuse_previous` |
   | U3 Model apply | `snapshot.groups is previous.groups`: no model work. Otherwise `dataChanged` for rows that are new objects; `layoutChanged` only when membership, a header row, the snapshot order or a value of the active sort column changed. | `HubTreeModel.apply_snapshot` |
   | U4 Footer-only publishes | A successful `cpu` poll republishes the previous rows and groups with a fresh envelope and footer. A full build runs instead when the global stale set or the pause state changed, a fact the rows read reached its stale deadline, or the last full build is 30 s old (contributors read `now`). `tick()` publishes in full when the registry, the intervals or the pause change. `rate_limit` is not footer-only (it drives the intervals). | `SourceRunner`, `HubEngine._publish`, `publish.footer_snapshot` |
   | U5 Extensions | The tray repaints only when (worst level, count) changes and diffs only new `scope_rows`; the filter header repaints only when the filtered columns change. | `hub/ui/tray.py`, `hub/ui/filter_header.py` |
   | U6 No file I/O | `SettingsStore.update` changes memory synchronously; the `hub-settings` writer thread writes `hub.json`, coalescing writes; `engine.stop()` flushes it. | `hub/core/settings.py` |
   | U7 Verification | The stall logger logs each UI stall above 500 ms (200 ms while the `hub.log` / log-dock level is DEBUG) to `mcp_coder.hub.ui.stall`, with the stacks of the UI thread and every `hub-*` thread; gaps above 30 s (sleep / resume) are dropped. Installed by `run_hub` only. Not covered: stalls during quit (`engine.stop()` joining the cycle workers), because the event loop has already ended and `engine.stop()` detaches the log handlers. | `hub/ui/stall.py` |

   Not done: moving the engine into a separate process. It would remove GIL contention between workers and the UI thread, but it serialises snapshots and actions and revises D-18; revisit only if the stall logger shows GIL contention as the cause.
   ```

2. **§3 Core model** in `architecture.md`:
   - Pipeline line: insert `render` after `highlight` (`... ──> highlight + render ──> filter stage ──> ...`).
   - Bullet "Filters hide, highlight greys": replace "(a Python sort per level plus `layoutChanged`)" with "(a Python sort per level on the precomputed sort keys; `layoutChanged` only per rule U3)".
   - Extension-point table, "Column specs" row: replace "`hub.ui` only maps them to Qt roles." with "The render stage calls them once per snapshot; `hub.ui` looks the values up (tooltips stay lazy)."

3. **§4 Threads** in `architecture.md`: add to the pool list the `hub-settings` writer thread (one daemon thread inside `SettingsStore`, started by `build_engine`, flushed and ended by `stop()`), and one sentence: "A successful `cpu` poll publishes footer-only (U4)."

4. **§5 Persistence** row "Repo toggles, …, geometry": append "Written by the `hub-settings` thread (U6)."

5. **`docs/hub/data-model.md` §4.10** (`RowView` table):
   - Row `next_action, why, inline_action`: state that `inline_action` is set at publish time by the render stage (the id of the applicable `inline=True` row action with the lowest `order`, `None` otherwise), not by a contributor.
   - Add rows: `render` (`Mapping[str, CellRender]`, per column id: text, colour hex, grey flag, sort key, filter values, link, chip hex; render stage; table cells), `relation_prefix` / `relation_lines` (`str` / `tuple[str, ...]` from `RELATIONS`; render stage; Title cells of group children). Note: these three are excluded from equality (derived).

## HOW / ALGORITHM / DATA

Docs only. Keep the existing style (tables, short bullets).

## Checks

- No code; skip pytest/mypy. Run `mcp__mcp-workspace__check_file_size` (limit 750).
- Commit: `docs(hub): UI thread budget (#1662)`.
