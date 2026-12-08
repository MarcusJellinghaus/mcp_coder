# Step 18 — Legend and Help → Legend

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_18.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/ui/tree_model.py` (`ATTENTION_LEGEND`)
- `src/mcp_coder/hub/ui/main_window.py` (Help menu)
- Tests: `tests/hub/ui/test_tree_model_roles.py`, `tests/hub/ui/test_window_chrome.py`

## WHAT
- `ATTENTION_LEGEND` gains two lines:
  - "Grey text = dimmed by the view mode, or data that is out of date."
  - "Underlined numbers in the link colour (Issue, PR, Jenkins) open the issue, PR or build on a click."
- `HubMainWindow.show_legend(self) -> None` — `QMessageBox.information(self, "Legend", ATTENTION_LEGEND)`.
- Menu `Help` → `Legend`, added after the extensions are installed (the last menu).

## HOW
- The Next Action header tooltip keeps returning `ATTENTION_LEGEND`, so both places show the same text.
- UI-only entry: not a `ui_registry.MenuEntry` (those always go through `engine.run_action`).

## ALGORITHM
```
help_menu = self.menu("Help"); act = help_menu.addAction("Legend"); act.triggered.connect(self.show_legend)
```

## DATA
Plain text.

## Tests
- Header tooltip of Next Action contains the grey and link lines.
- `menuBar()` has `Help` as last menu with a `Legend` entry; triggering it (with `QMessageBox.information` monkeypatched) passes `ATTENTION_LEGEND`.

## Commit
`feat(hub): legend explains grey and links, Help → Legend`
