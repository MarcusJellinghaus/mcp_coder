# Step 12 — Remaining hub docs

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_12.md`).
Implement step 12 only (documentation; no code). Run
`mcp__mcp-workspace__search_files` with pattern `PINNED|notifications` over
`docs/hub/**/*.md` before and after the edits. This step is exactly one commit.

## WHERE / WHAT
- `docs/hub/architecture.md`
  - line ≈ 78: replace "notifications come with F11" with: notifications are not
    a snapshot field; F11's tray extension diffs delivered snapshots with
    `hub/core/notify.py`.
  - line ≈ 91 (grouping hook row): replace the `PINNED` sentence with: F11's
    favourites lift runs after the grouper and moves favourite rows into a
    label-only Favourites group (`FAVOURITES_KEY`), kept first under any sort.
- `docs/hub/data-model.md`
  - line ≈ 151: remove the `PINNED` cell row; state membership as
    `"favourites" in row.selected_by`.
  - line ≈ 340 (`cells`): drop "(`PINNED`: F11)".
  - line ≈ 366: replace with: notifications are computed by the tray extension
    (`notify.diff` over non-context `scope_rows`, keys in both snapshots,
    start-up gate) and are not part of `HubSnapshot`.
  - §4.12 F11 row → `tray` | `{close_to_tray: bool}` | F11 | `{true}` | R-105;
    favourite label lives in `labels.json` `hub_labels`, not in `hub.json`.
- `docs/hub/data-inventory/row-view.md`: line ≈ 31 remove `PINNED` from `cells`;
  favourites via `selected_by`.
- `docs/hub/data-inventory/snapshot-footer.md`: line ≈ 38 — `notifications` is not
  a snapshot field; rewrite the row as computed in the tray extension from
  delivered snapshots (`hub/core/notify.py`), status "F11", or remove it and add
  one sentence saying so.
- `docs/hub/data-inventory/work-groups.md`: line ≈ 28 — derived from
  `selected_by` (favourites selector), not `PINNED`; "copy vs. move" settled: move.
- `docs/hub/data-inventory/status-label.md`: line ≈ 32 — favourite label is a
  `labels.json` `hub_labels` entry (`"favourite": true`), created by
  `define-labels` create-only in each repo; remove `PINNED` and the open choice.
- `docs/hub/data-inventory/hub-memory-and-settings.md`:
  - line ≈ 42: key `tray.close_to_tray`, default `true`, toggled from the tray menu.
  - line ≈ 43: favourite label is in `labels.json` `hub_labels`, not `hub.json`
    (remove the open alternative).
  - line ≈ 45: `minimized` exists (`HubOptions.minimized`, `--minimized`).

## Checks
- `search_files` with `PINNED` over `docs/` returns nothing.
- No snapshot `notifications` field mentioned anywhere in `docs/hub/`.
- `tray.close_to_tray`, `hub_labels` and `--minimized` are each documented.
