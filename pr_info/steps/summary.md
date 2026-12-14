# Summary — #1822 feat(hub): Help → Legend lists every row symbol, numbered

## Goal

Help → Legend (`legend_html(dark)` in `hub/ui/legend.py`) gets a numbered
**Symbols** section as its last section: one line per row symbol, with the
column it appears in and its meaning. Users can then name a symbol by its
number. The section replaces the `! = hover for the reason` line and the
`TASKS_TEXT` line.

## Architectural / design changes

- **One source for cells and legend.** Literal symbols that the column and
  assessor code typed inline become module constants or tiny formatters. The
  cells and the legend table both use them, so they cannot drift apart:
  - `progress_text(done, total) -> "(d/t)"` in `hub/core/assess/epic.py`
    (next to `PROGRESS`), used by `columns/basic._title_text` and
    `groups._summary`, which today hold two inline copies.
  - `order_text(position) -> "#n"` in `hub/core/columns/work_order.py`.
  - `SUCCESS_MARK = "✓"`, `FAILURE_MARK = "✗"` in `hub/core/columns/jenkins.py`.
  - `STATUS_UNKNOWN = "?"` in `hub/core/columns/basic.py`.
  - `SESSION_OPEN = "▶ open"`, `SESSION_UNKNOWN = "?"` in
    `hub/core/assess/interactive_session.py`.
  - Existing constants are reused as they are: `BLOCKER_MARKER`,
    `LABEL_MARKER`, `PINNED_MARKER`, `LOCAL_FAVOURITE_MARKER`
    (`hub/core/columns/basic.py` — not `notify.py` as the issue says),
    `ATTENTION_MARKER` (`hub/core/notify.py`) and `NO_ACTION`
    (`hub/core/assess/next_action.py`).
- **A new Qt-free table in `hub/core/legend.py`.** It holds
  `SymbolEntry(glyph, column: ColumnSpec, meaning)` and `SYMBOLS`, a tuple of
  13 entries in row reading order: column `order`, then position in the cell.
  Glyphs are stored without trailing spaces. The column header comes from
  `ColumnSpec.header`. The list position is the number; it is not a stable
  identifier across versions.
- **The UI only renders.** `hub/ui/legend.py` appends
  `<h3>Symbols</h3><ol>…</ol>`; `QTextDocument` numbers the `<ol>` items
  itself. Each item reads `<b>glyph</b> (Column): meaning`, HTML-escaped, with
  no colours of its own (it inherits the light / dark theme).
- **Header tooltip.** `NEXT_ACTION_HEADER_TIP` (`hub/ui/tree_model.py`) now
  says that Help → Legend explains "the colours and symbols".
- Import contracts are unaffected: `hub.core.legend` imports only `hub.core`
  modules; `hub.ui.legend` imports `hub.core.legend`.

## Symbols table (order = number)

| # | Glyph | Column | Meaning (no `— ! ? ✓ ✗ #<digit>`) |
|---|-------|--------|-----------------------------------|
| 1 | `⏸` (`LABEL_MARKER`) | Issue | held by an ignore label; the bot will not start it |
| 2 | `🛑` (`BLOCKER_MARKER`) | Title | has an open blocker; the Blocked by column names it |
| 3 | `📌` (`PINNED_MARKER`) | Title | pinned by GitHub label |
| 4 | `★` (`LOCAL_FAVOURITE_MARKER`) | Title | starred on this machine |
| 5 | `progress_text(2, 5)` → `(2/5)` | Title | epic progress: done / total sub-issues of the epic, at the end of every parent row's title and of group headers |
| 6 | `STATUS_UNKNOWN` | Status | status unknown, or two or more status labels |
| 7 | `order_text(1)` → `#1` | Order | work order in the group; the tooltip lists what it blocks (and how many transitively), the critical path, its blockers and a dependency cycle. Parents, lone children and PR rows show nothing |
| 8 | `SUCCESS_MARK` | Jenkins | newest build succeeded |
| 9 | `FAILURE_MARK` | Jenkins | newest finished build did not succeed; its result follows (failure, aborted, unstable …) |
| 10 | `SESSION_OPEN` | Session | the issue's VS Code session is open |
| 11 | `SESSION_UNKNOWN` | Session | sessions unknown |
| 12 | `ATTENTION_MARKER` | Next Action | attention marker on rows at yellow or above and on group headers with a red child; hover it for the reason |
| 13 | `NO_ACTION` | Next Action | an ignore_status parent with open sub-issues |

Meaning texts must not contain `—`, `!`, `?`, `✓`, `✗` or `#` followed by a
digit, or the glyph counts of the UI test break.

## Files

Created:
- `src/mcp_coder/hub/core/legend.py`
- `tests/hub/core/test_legend.py`

Modified:
- `src/mcp_coder/hub/core/assess/epic.py` — `progress_text`
- `src/mcp_coder/hub/core/assess/interactive_session.py` — `SESSION_OPEN`, `SESSION_UNKNOWN`
- `src/mcp_coder/hub/core/columns/basic.py` — `STATUS_UNKNOWN`; `_title_text` uses `progress_text`
- `src/mcp_coder/hub/core/columns/jenkins.py` — `SUCCESS_MARK`, `FAILURE_MARK`
- `src/mcp_coder/hub/core/columns/work_order.py` — `order_text`
- `src/mcp_coder/hub/core/groups.py` — `_summary` uses `progress_text`
- `src/mcp_coder/hub/ui/legend.py` — Symbols section; `TASKS_TEXT` and the `!` line removed
- `src/mcp_coder/hub/ui/tree_model.py` — `NEXT_ACTION_HEADER_TIP` text
- `tests/hub/ui/test_legend.py` — old assertions removed, Symbols tests added
- `tests/hub/core/assess/test_epic.py` — `progress_text` test
- `tests/hub/core/columns/test_work_order.py` — `order_text` test

## Steps

1. `step_1.md` — constants, formatters and the core table `hub/core/legend.py`, with `tests/hub/core/test_legend.py`.
2. `step_2.md` — render the Symbols section in `ui/legend.py`, update the header tooltip, update `tests/hub/ui/test_legend.py`.

## Testing notes

- `tests/hub/core/test_legend.py` is a unit test (Qt-free).
- `tests/hub/ui/test_legend.py` carries `hub_ui_integration`; the unit filter
  excludes it. Run it with `markers=["hub_ui_integration"]`.
- Do not add tests to `tests/hub/core/test_groups.py` or
  `tests/hub/core/assess/test_interactive_session.py` (near the file-size limit).
