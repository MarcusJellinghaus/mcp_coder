# Step 4 — Zoom-scaled indentation

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`:
indentation 16 px per level at zoom 1.0, scaled with the zoom. Tests first.
One commit.

## WHERE
- `src/mcp_coder/hub/ui/main_window.py` — `_INDENT`, `_setup_tree`, `_apply_zoom`
- `tests/hub/ui/test_window_actions.py` — `test_tree_decoration_sits_in_the_title_column`
- `tests/hub/ui/test_zoom.py` — new test beside `test_reset_layout_returns_to_zoom_one`

## WHAT / HOW
```python
_INDENT = 16
"""Tree indentation per level at zoom 1.0, in pixels; scaled like the column widths."""
```
- Remove `tree.setIndentation(_INDENT)` from `_setup_tree` (`_restore_state`
  always runs `_apply_zoom` during construction).
- In `_apply_zoom`, after setting the fonts:
  `self.tree.setIndentation(round(_INDENT * level))`; mention it in the docstring.
- `reset_layout` needs nothing: it already calls `_apply_zoom(1.0)`.

## DATA
Indentation: 16 at 1.0, 24 at 1.5, 32 at 2.0.

## Tests (write first)
- `test_window_actions.py`: `indentation() == 16`.
- `test_zoom.py` `test_indentation_follows_the_zoom`: `set_zoom(1.5)` → 24,
  `set_zoom(2.0)` → 32, Reset layout → 16; a window built over saved
  `zoom = 1.5` starts at 24.
