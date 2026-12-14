# Step 1 — Symbol constants, formatters and the core legend table

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) of issue #1822. Write the test file first, then
the code. Cells must render exactly as before; only the literals move into
constants and formatters. One commit for the whole step.

## WHERE

- New: `src/mcp_coder/hub/core/legend.py`
- New: `tests/hub/core/test_legend.py`
- Modified tests: `tests/hub/core/assess/test_epic.py`,
  `tests/hub/core/columns/test_work_order.py`
- Modified: `src/mcp_coder/hub/core/assess/epic.py`,
  `src/mcp_coder/hub/core/assess/interactive_session.py`,
  `src/mcp_coder/hub/core/columns/basic.py`,
  `src/mcp_coder/hub/core/columns/jenkins.py`,
  `src/mcp_coder/hub/core/columns/work_order.py`,
  `src/mcp_coder/hub/core/groups.py`

## WHAT

Constants and formatters (each with a one-line docstring):

```python
# assess/epic.py (next to PROGRESS)
def progress_text(done: int, total: int) -> str:  # "(done/total)"

# columns/work_order.py
def order_text(position: int) -> str:  # "#<position>"

# columns/jenkins.py
SUCCESS_MARK = "✓"
FAILURE_MARK = "✗"

# columns/basic.py
STATUS_UNKNOWN = "?"

# assess/interactive_session.py
SESSION_OPEN = "▶ open"
SESSION_UNKNOWN = "?"
```

Uses (same output as today):
- `basic._title_text`: `text += f" {progress_text(*progress)}"`.
- `groups._summary`: `return progress_text(done, total)`.
- `work_order._text`: `"" if cell is None else order_text(cell.order.position)`.
- `jenkins_text`: `f"#{cell.number} {SUCCESS_MARK}"` and
  `f"#{cell.number} {FAILURE_MARK} {cell.status}"`.
- `basic._status_text`: returns `STATUS_UNKNOWN` instead of `"?"`.
- `interactive_session._session_text`: returns `SESSION_UNKNOWN` / `SESSION_OPEN`.

New module `hub/core/legend.py` (Qt-free):

```python
@dataclass(frozen=True)
class SymbolEntry:
    glyph: str           # symbol or example, without trailing space
    column: ColumnSpec   # its header is shown; its order gives the reading order
    meaning: str

SYMBOLS: tuple[SymbolEntry, ...]   # 13 entries, list position = legend number
```

## HOW

- `legend.py` imports `ISSUE_COLUMN`, `TITLE_COLUMN`, `STATUS_COLUMN`,
  `NEXT_ACTION_COLUMN`, `BLOCKER_MARKER`, `LABEL_MARKER`, `PINNED_MARKER`,
  `LOCAL_FAVOURITE_MARKER` and `STATUS_UNKNOWN` from `.columns.basic`;
  `WORK_ORDER_COLUMN`, `order_text` from `.columns.work_order`;
  `JENKINS_COLUMN`, `SUCCESS_MARK`, `FAILURE_MARK` from `.columns.jenkins`;
  `SESSION_COLUMN` from `.columns.session`; `SESSION_OPEN`, `SESSION_UNKNOWN`
  from `.assess.interactive_session`; `progress_text` from `.assess.epic`;
  `NO_ACTION` from `.assess.next_action`; `ATTENTION_MARKER` from `.notify`.
- Marker constants that end in a space are stored with `.strip()`.
- Entries, glyphs and meaning texts exactly as in the table in `summary.md`.
  Meanings contain none of `—`, `!`, `?`, `✓`, `✗`, `#<digit>`.
- Module docstring: the ordered table behind Help → Legend's Symbols section;
  the numbers are list positions, not stable identifiers.
- `groups.py` imports `progress_text` from `.assess.epic`.

## ALGORITHM

None: constants plus one literal tuple.

## DATA

`SYMBOLS` as `(glyph, column header)` in order:
`(⏸, Issue) (🛑, Title) (📌, Title) (★, Title) ((2/5), Title) (?, Status)
(#1, Order) (✓, Jenkins) (✗, Jenkins) (▶ open, Session) (?, Session)
(!, Next Action) (—, Next Action)`.

## Tests — `tests/hub/core/test_legend.py` (write first)

One list `CASES: list[tuple[str, ColumnSpec, str]]` of
`(glyph, column, text the cell code produces for a matching row)`:

| glyph | column | produced by |
|-------|--------|-------------|
| `⏸` | `ISSUE_COLUMN` | `ISSUE_COLUMN.text(make_row(held=True, hold_reasons=(LabelHold("wait"),)))` |
| `🛑` | `TITLE_COLUMN` | `TITLE_COLUMN.text(make_row(held=True, hold_reasons=(BlockerHold("blocked by 2", more=2),)))` |
| `📌` | `TITLE_COLUMN` | `TITLE_COLUMN.text(make_row(selected_by=(FAVOURITES,)))` |
| `★` | `TITLE_COLUMN` | `TITLE_COLUMN.text(make_row(selected_by=(LOCAL_FAVOURITES,)))` |
| `(2/5)` | `TITLE_COLUMN` | `TITLE_COLUMN.text(make_row(cells=CellMap({PROGRESS.name: (2, 5)})))` |
| `?` | `STATUS_COLUMN` | `STATUS_COLUMN.text(make_row(attention_reasons=("2+ status labels: status-01:created, status-03:planning",)))` |
| `#1` | `WORK_ORDER_COLUMN` | `WORK_ORDER_COLUMN.text(make_row(cells=CellMap({WORK_ORDER.name: WorkOrderCell(WorkOrder(1, 0, False, False), (), ())})))` |
| `✓` | `JENKINS_COLUMN` | `JENKINS_COLUMN.text(...)` of a `JenkinsCell` with `status="success"` |
| `✗` | `JENKINS_COLUMN` | `JENKINS_COLUMN.text(...)` of a `JenkinsCell` with `status="failure"` |
| `▶ open` | `SESSION_COLUMN` | `_session_text(True, (SessionPart(make_session(1), make_assessment("C:/w/repo_1"), False),))` |
| `?` | `SESSION_COLUMN` | `_session_text(False, ())` |
| `!` | `NEXT_ACTION_COLUMN` | `ATTENTION_MARKER` — pins the literal constant only (see below) |
| `—` | `NEXT_ACTION_COLUMN` | `NEXT_ACTION_COLUMN.text(_row(_facts(("Epic", S04)), make_context(labels=CATALOGUE, global_facts=SUMMARY_OK, links=LinkIndex(is_parent=frozenset({KEY}), progress={KEY: (2, 5)}))))` — the next_action contributor's text for an ignore_status parent with open sub-issues |

The glyphs are written as literals in `CASES`, so the test pins them.
The `!` case cannot go through cell code: no `hub.core` function emits
`ATTENTION_MARKER`; only the Qt delegate (`hub/ui/delegate.py`) draws it, and
this test stays Qt-free. So that case only pins the literal constant.
Helpers: `make_row`, `make_context`, `NOW` from `tests.hub.builders`;
`make_session`, `make_assessment` from `tests.hub.session_fixtures`;
`_row`, `_facts`, `CATALOGUE`, `SUMMARY_OK`, `KEY`, `S04` from
`tests.hub.core.assess.next_action_rows` (as `test_next_action_status.py`
does); `LinkIndex` from `mcp_coder.hub.core.model`; build the
`JenkinsCell` inline as in `tests/hub/core/columns/test_jenkins.py::_cell`.

Tests:
1. `test_symbols_are_in_row_reading_order` — `[(e.glyph, e.column) for e in SYMBOLS] == [(g, c) for g, c, _ in CASES]`,
   and `[e.column.order for e in SYMBOLS] == sorted(e.column.order for e in SYMBOLS)`
   (Decision 4: column `order` first, so a reordered column or a misplaced
   entry fails too).
2. `test_each_glyph_is_what_the_cell_shows` — parametrised over `CASES`: `glyph in produced`.

Formatter tests, next to their modules' existing tests:
- `tests/hub/core/assess/test_epic.py`: `test_progress_text` — `progress_text(2, 5) == "(2/5)"`.
- `tests/hub/core/columns/test_work_order.py`: `test_order_text` — `order_text(3) == "#3"`.

Existing tests (`test_basic.py`, `test_jenkins.py`, `test_work_order.py`,
`test_session.py`, `test_groups*.py`, `test_interactive_session.py`) must pass
unchanged. They pin the unchanged cell output.
