# Step 2 — Show buttons: tooltips, ✓/✗ text, neutral checked fill

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 2** from `pr_info/steps/step_2.md`.
> Write the tests first, then the code, and make all checks pass. One commit for this step.

## Goal

The three Show buttons (Bot, Human, Unassigned) read as "shown / hidden", not "selected":
- ✓ / ✗ before the label;
- a neutral checked fill instead of the palette `Highlight`;
- tooltips that say what "off" does.

View → Pinned & starred group stays unchanged: native check mark, no tooltip.

## WHERE

- `src/mcp_coder/hub/core/ui_registry.py` — `TOOLBAR_TOGGLES` tooltips, `toggle_text`, the `ToggleKind` docstring
- `src/mcp_coder/hub/ui/chrome.py` — `toggle_colours`, module and function docstrings
- `docs/hub/architecture.md` — line 97 defines `ToggleKind` `filter` as "state shown by the
  pressed look"; update it to say a filter shows its state as ✓ / ✗ before the label.
- `src/mcp_coder/hub/ui/window_chrome.py` — nothing to change. `_toggle_button` already sets
  `toggle.tooltip` and uses `toggle_text`; `_build_pinned_group_action` uses neither.

## WHAT

```python
# ui_registry.py
ToggleKind = Literal["filter", "switch"]
"""``filter``: ✓ / ✗ before the label shows the state; ``switch``: ``ON`` / ``OFF`` after it."""

SHOW_BOT_TOOLTIP = (
    "Bot: rows waiting for or run by the bot. Off hides them "
    "(pinned and starred rows stay while View → Pinned & starred group is on). "
    "Rows without a category (PR rows, ignore_status rows) are never hidden by Show."
)
SHOW_HUMAN_TOOLTIP = (
    "Human: rows waiting for a human step. Off hides them "
    "(pinned and starred rows stay while View → Pinned & starred group is on). "
    "Rows without a category (PR rows, ignore_status rows) are never hidden by Show."
)
SHOW_UNASSIGNED_TOOLTIP = (
    "Unassigned: rows past status-01 with nobody assigned (red rows stay visible). "
    "Off hides them. "
    "Rows without a category (PR rows, ignore_status rows) are never hidden by Show."
)

def toggle_text(toggle: ToolbarToggle, checked: bool, no_launch: bool) -> str:
    # filter: f"✓ {label}" when checked, f"✗ {label}" when not

# chrome.py
def toggle_colours(palette: QPalette) -> tuple[QColor, QColor, QColor, QColor]:
    # (checked fill = palette Mid, checked text = palette ButtonText, switch fill, switch text)
```

## HOW

- Pass `tooltip=` to the three `ToolbarToggle(...)` entries in `TOOLBAR_TOGGLES`.
- `toggle_text`: replace `return toggle.label` for filters with the ✓/✗ form. The
  `_set_toggle_text` slot in `window_chrome.py` already updates the text on `toggled`.
- `toggle_colours`: change only the first two values. `apply_chrome` and the stylesheet stay as
  they are. Update the docstrings so they no longer say `Highlight`.

## ALGORITHM

```
toggle_text(toggle, checked, no_launch):
    if toggle.kind == "filter":
        return f"{'✓' if checked else '✗'} {toggle.label}"
    ... switch branch unchanged
```

## DATA

- Button texts: `"✓ Bot"` / `"✗ Bot"`, `"✓ Human"`, `"✓ Unassigned"`.
- `toggle_colours` returns `(palette.color(Mid), palette.color(ButtonText), switch_fill, switch_text)`.

## Tests (write first)

- `tests/hub/core/test_ui_registry.py::test_toggle_text`: filter rows expect `"✓ Bot"` (checked)
  and `"✗ Bot"` (unchecked); switch rows unchanged.
- `tests/hub/core/test_ui_registry.py`: each of `show_bot`, `show_human`, `show_unassigned` in
  `TOOLBAR_TOGGLES` has a tooltip containing "Off hides them"; the Bot and Human tooltips
  contain "Pinned & starred group".
- `tests/hub/ui/test_chrome.py::test_toggle_colours_follow_the_palette`: expect
  `ColorRole.Mid` / `ColorRole.ButtonText` instead of `Highlight` / `HighlightedText`.
  `test_toolbar_stylesheet_carries_the_checked_rules` should pass unchanged.
- `tests/hub/ui/test_window_chrome.py`: if a test pins a Show button's text (search for
  `toggle_actions`), update it to the ✓/✗ form. Add one test: the `show_human` button's text
  becomes `"✗ Human"` after `setChecked(False)`. The Pinned & starred action stays checkable
  with an empty `toolTip()` or one equal to its text.
