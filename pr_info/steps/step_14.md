# Step 14 — Link cells

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_14.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/core/columns/base.py` (`link`), `basic.py`, `pr.py`, `jenkins.py`
- `src/mcp_coder/hub/ui/tree_model.py` (`LINK_ROLE`), `delegate.py`, `main_window.py`
- Tests: core column tests, new `tests/hub/ui/test_link_cells.py`

## WHAT
- `ColumnSpec.link: Callable[[RowView], str | None] | None = None`
  - Issue: `f"#{row.key[1]}"`; PR: `f"#{cell.number}"` when the PR cell has a number; Jenkins: `f"#{cell.number}"` when a Jenkins cell exists.
- `LINK_ROLE: int = Qt.ItemDataRole.UserRole + 4` → link text or `None`.
- `CellDelegate`:
  - `link_clicked = Signal(int, object)` — column, row key.
  - `link_rect(self, index: QModelIndex) -> QRect | None` — viewport coordinates of the link text.
  - `eventFilter(self, obj, event) -> bool` — installed on `tree.viewport()` by the window.
- `HubMainWindow._on_link(column: int, key: IssueKey) -> None` — runs `_first_applicable(row, spec.double_click)` via `_trigger`.
- `tree.setMouseTracking(True)`.

## HOW
- Paint (via `_paint_cell` from step 13): prefix and suffix in the normal text colour, the link text underlined in `palette.color(QPalette.ColorRole.Link)`; a dimmed / stale cell (`ForegroundRole` grey) keeps grey but keeps the underline.
- `link_rect`: option from `tree.visualRect(index)` + `initStyleOption`; text rect via `SE_ItemViewItemText`; x offset = `fm.horizontalAdvance(text[:start]) + style text margin`; width = `fm.horizontalAdvance(link)`.
- Event filter on the viewport:
  - `MouseMove`: hand cursor over a link rect, else `unsetCursor()`.
  - `MouseButtonDblClick` (left) on a link: set `_swallow_release = True`, return `True` (no `doubleClicked`, no second open).
  - `MouseButtonRelease` (left): if `_swallow_release` → clear it, return `True`; if on a link → emit `link_clicked`, return `False` (selection behaves normally).
  - A click elsewhere in the cell only selects; a double-click elsewhere keeps running `_on_double_click`.

## ALGORITHM
```
hit(pos): index = tree.indexAt(pos); rect = link_rect(index); return index if rect and rect.contains(pos)
Move → cursor; DblClick on hit → swallow + flag; Release → flag? swallow : hit? emit
```

## DATA
Link text is only `#N` — not hold markers, PR flags or the Jenkins `· N min` suffix.

## Tests
- Core: link values per column; `None` without PR / build.
- UI (pytest-qt): click on the Issue link → `open_issue` sent once; click on the Issue cell outside the link → nothing sent, row selected; double-click on the link → sent exactly once in total; double-click outside the link → `open_issue` sent once; PR / Jenkins links run `open_pr` / `open_console`; `LINK_ROLE` empty for Title.

## Commit
`feat(hub): clickable Issue, PR and Jenkins link cells`
