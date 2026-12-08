# Step 15 — Group header band and bold

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_15.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/ui/tree_model.py`
- Tests: `tests/hub/ui/test_tree_model_roles.py`

## WHAT
- `_is_header(group: _Group) -> bool` — top-level node with children, a label-only node (`node.row is None`), or `FAVOURITES_KEY`.
- `header_band(palette: QPalette) -> QColor` — `palette.color(QPalette.ColorRole.Base).darker(105)`.
- `data()` for header indexes: `FontRole` → bold font; `BackgroundRole` → band when the row has no attention (`row is None or row.attention == Attention.NONE`) and the column has no own background.

## HOW
- Standalone rows (top-level, no children) are not headers.
- A header row with attention keeps its attention tint.
- No extra spacing (uniform row heights).
- Hover highlight: no code — mouse tracking is on since step 14 and the Windows style draws row hover; listed as a manual check in the summary.

## ALGORITHM
```
if top-level and _is_header(group):
    FontRole → bold(QApplication.font() or tree font)
    BackgroundRole → spec colour or attention tint or header_band(QApplication.palette())
```

## DATA
Band colour derived from the palette (dark themes get a dark band).

## Tests
- Header with children, label-only node and Favourites: bold + band; standalone row: neither; header with attention: attention tint, still bold; child rows: neither.

## Commit
`feat(hub): bold group headers on a light band`
