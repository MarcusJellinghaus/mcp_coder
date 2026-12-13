# Step 2 — Blocked marker moves from the Issue cell to the Title cell

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`
> (issue #1819). Write the tests first, then the code, then update the docs
> listed below. Only `columns/basic.py` changes in `src/`. One commit.

## WHERE

- `src/mcp_coder/hub/core/columns/basic.py`
- Tests: `tests/hub/core/columns/test_basic.py`
- Docs: `docs/hub/requirements.md` (R-21), `docs/hub/data-model.md`
  (`held` row), `docs/hub/data-inventory/holds.md` (`BlockerHold(ref)`,
  `held` rows), `docs/hub/data-inventory/row-view.md` (`held` row)

## WHAT

```python
BLOCKER_MARKER = "🛑 "
"""Title cell prefix of a row with an open blocker (``BlockerHold``)."""

def hold_markers(row: RowView) -> str          # "⏸ " with a label hold, else ""
def _hold_line(reason: HoldReason) -> str      # label lines only (BlockerHold branch removed)
def _issue_tip(row: RowView) -> str            # HELD_TIP + label lines only when a label hold exists, then URL
def _title_text(row: RowView) -> str           # "🛑 📌 ★ title" order
```

Update the docstrings of `hold_markers`, `_issue_tip` and `_title_text` to
match (no mention of `⊘`).

## HOW

- No new imports; `BlockerHold` stays imported in `basic.py`.
- `hub/ui/tree_model.py` is unchanged: it renders `_title_text` for headers,
  Pinned & starred children and context rows, and puts `↳` before it for
  sub-issues (`↳ 🛑 ★ title`).

## ALGORITHM

```
labels  = [r for r in row.hold_reasons if not isinstance(r, BlockerHold)]
hold_markers: return f"{LABEL_MARKER} " if labels else ""
_issue_tip:   lines = [HELD_TIP, *map(_hold_line, labels)] if labels else []
              return "\n".join([*lines, row.url])
_title_text:  blocked = BLOCKER_MARKER if any BlockerHold in row.hold_reasons else ""
              return f"{blocked}{pinned}{starred}{row.title}"
```

## DATA

| hold reasons | Issue text | Issue tooltip | Title text (title "Fix Login") |
|---|---|---|---|
| none | `#1` | URL | `Fix Login` |
| blocker | `#1` | URL | `🛑 Fix Login` |
| count-only blocker | `#1` | URL | `🛑 Fix Login` |
| label `wait` | `⏸ #1` | `HELD_TIP`, `  ⏸ label "wait" — …`, URL | `Fix Login` |
| blocker + label | `⏸ #1` | `HELD_TIP`, label line, URL | `🛑 Fix Login` |
| blocker, pinned, starred | `#1` | URL | `🛑 📌 ★ Fix Login` |

Title sort key stays `"fix login"` in every case.

## Tests (write first)

- Rewrite the parametrize of `test_issue_column_hold_markers_and_tooltip`:
  blocker and count-only cases give `#1` and no tip lines; blocker + label and
  label + count-only give `⏸ #1` with only the label line.
- New `test_title_column_blocker_marker`: the Title rows of the DATA table
  (text, unchanged sort key, unchanged tooltip `Fix Login`).
- Add `BLOCKER_MARKER == "🛑 "` (import it) to the constants test.
- Optional tidy: `_COUNT_ONLY = BlockerHold("blocked by 2", more=2)`.

## Docs

- R-21: a row with an open blocker shows 🛑 before its title and names the
  blockers in the Blocked by column; a label hold shows `⏸` in the Issue cell
  and the Issue tooltip explains the label; "blocks" stays in the Next Action
  and Order tooltips.
- data-model `held` row: `🛑` Title prefix for a `BlockerHold`, `⏸` Issue-cell
  marker for a label hold; the Issue tooltip lists only label holds.
- holds.md / row-view.md: replace the `⊘` / `⊘⏸` "Shown as" texts accordingly.
