# Summary — #1855 fix(hub): a multi-line last record sets the height of every log dock row

## Problem

The log dock's `QListView` uses `setUniformItemSizes(True)`. Qt measures the **last** row and
gives that size to every row. While a multi-line record (e.g. a `UI stalled` record with stack
samples) is the last row, every row takes its height: one record per screen, and scrolling is
useless. A multi-line record in the middle is clipped to one line.

## Fix

`LogListModel.data` returns a single line for `DisplayRole`. The full text moves to
`ToolTipRole`.

- **Display:** `format_line(line)` split into lines. The row shows the first line, plus
  ` (+N lines)` when N more lines follow. This applies to every record, not only stall records.
- **Tooltip:** the full `line.message`, then `"\n" + line.exc_text` when `exc_text` is set (the
  same joining as `_log_tail` in `hub/core/diagnostics.py`). `None` for a single-line message
  without `exc_text`.
- **Unchanged:** `setUniformItemSizes(True)` stays on. `format_line`, `copy_selection` and
  `_matches` are untouched, so copy and filter keep the full text.

## Architectural / design changes

- No new modules, classes, public functions or exports. The change sits inside
  `LogListModel.data` (UI layer, `hub/ui/log_view.py`). `hub/core` is untouched.
- The display text comes from `format_line`, so the display, copy and filter formats cannot drift
  apart.
- Rejected (per the issue): turning uniform item sizes off (90–121 ms per drain, and it also runs
  while the dock is hidden) and batched layout (same work).

## Files

| File | Change |
|---|---|
| `src/mcp_coder/hub/ui/log_view.py` | `LogListModel.data`: one-line `DisplayRole` with the ` (+N lines)` marker; `ToolTipRole` returns the full message plus `exc_text` |
| `tests/hub/ui/test_log_view.py` | New test: a multi-line **last** row keeps the single-line row height, shows the marker and has the full-text tooltip |
| `docs/hub/architecture.md` | Log dock bullet (ring buffer): multi-line records show their first line, with the full text in the tooltip |

No folders or files are created apart from these plan files.

## Steps

1. [step_1.md](./step_1.md) — one-line rows with the full-text tooltip: test, fix and docs (one commit).
