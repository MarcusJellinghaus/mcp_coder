# Step 2 — Hold markers split by cause + Issue tooltip

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/core/columns/basic.py`
- Tests: `tests/hub/core/columns/test_basic.py`, UI tests that assert `⏸ #1`
- Docs: `docs/hub/data-model.md` (`held` row), `docs/hub/data-inventory/holds.md`, `docs/hub/data-inventory/row-view.md`

## WHAT
- Replace `HELD_MARKER` with `BLOCKER_MARKER = "⊘"` and `LABEL_MARKER = "⏸"`.
- `hold_markers(row: RowView) -> str` — `""`, `"⊘ "`, `"⏸ "` or `"⊘⏸ "`.
- `_issue_text(row) -> str` — `f"{hold_markers(row)}#{row.key[1]}"`.
- `_issue_tip(row) -> str` — hold explanation lines (if held), then `row.url`; set as `ISSUE_COLUMN.tooltip`.

## HOW
- Import `BlockerHold`, `LabelHold` from `..assess.hold`. A plain `HoldReason` counts as a label hold.
- Sort key stays `row.key`.

## ALGORITHM
```
blocker = any(isinstance(r, BlockerHold) for r in row.hold_reasons)
label = any(not isinstance(r, BlockerHold) for r in row.hold_reasons)
markers = ("⊘" if blocker else "") + ("⏸" if label else "")
tip lines: "Held — the bot will not start work on this issue."
  BlockerHold: f"  ⊘ {r.text}" + (f" — {r.ref.state}" if r.ref else "")
  LabelHold with description: f'  ⏸ label "{r.text}" — {r.description}'; else f'  ⏸ label "{r.text}"'
then row.url
```

## DATA
Example tooltip:
```
Held — the bot will not start work on this issue.
  ⊘ blocked by #1588 (MarcusJellinghaus/mcp_coder) — open
  ⏸ label "wait" — <description>
https://github.com/…/issues/1660
```

## Tests
Table-driven: no hold → `#1`, URL-only tooltip; blocker only → `⊘ #1`; label only (LabelHold and plain HoldReason) → `⏸ #1`; both → `⊘⏸ #1`; count-only blocker line (`blocked by 2`, no state); tooltip line order.

## Commit
`feat(hub): split hold markers by cause, explain holds in Issue tooltip`
