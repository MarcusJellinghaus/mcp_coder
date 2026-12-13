# Step 6 — PR-mode combo on the toolbar

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 6) and this file (`pr_info/steps/step_6.md`). Implement this step only, test first. Run the project's checks per CLAUDE.md and make one commit for this step.

## WHERE

- `src/mcp_coder/hub/ui/main_window.py` — create `self.prs_combo = QComboBox(self.toolbar)` and `self._unlinked_actions = {}` before `_build_toolbar()` (next to `view_mode_combo`)
- `src/mcp_coder/hub/ui/window_chrome.py` — toolbar combo, submenu, sync helper
- Tests: `tests/hub/ui/test_pr_rows_ui.py`

## WHAT

`WindowChrome` annotations: `prs_combo: QComboBox`, `_unlinked_actions: dict[str, QAction]`.

```python
_PRS_LABEL = "PRs:"

def _build_prs_combo(self) -> None          # called from _build_toolbar right after the view-mode combo
def _on_prs_combo_changed(self, index: int) -> None
def _show_unlinked_mode(self, mode: UnlinkedMode) -> None
```
- `_build_prs_combo`: `toolbar.addWidget(QLabel(_PRS_LABEL))`; one item per `UNLINKED_LABELS` (`addItem(label, mode)`); current = `unlinked_mode(settings.snapshot())`; set the index before connecting `currentIndexChanged` to `_on_prs_combo_changed`; `toolbar.addWidget(combo)`.
- `_build_prs_menu`: also store each action in `self._unlinked_actions[mode]`.
- `_on_prs_combo_changed(index)`: `mode = combo.itemData(index)`; for a known mode → `self._on_unlinked_mode(mode, True)`.
- `_on_unlinked_mode(mode, checked)`: when checked → save (as today) and `self._show_unlinked_mode(mode)`.
- `_show_unlinked_mode(mode)`: under `QSignalBlocker(self.prs_combo)` set the combo index; `setChecked(True)` on `self._unlinked_actions.get(mode)` (`setChecked` does not emit `triggered`, so the group slot does not run).

## ALGORITHM

```
user picks combo item  → _on_prs_combo_changed → _on_unlinked_mode(mode, True)
user picks submenu item → _on_unlinked_action → _on_unlinked_mode(mode, checked)
_on_unlinked_mode: if checked: settings.update(UNLINKED_KEY, lambda _: mode); _show_unlinked_mode(mode)
_show_unlinked_mode: block combo signals; combo.setCurrentIndex(findData(mode)); action.setChecked(True)
```

## DATA

The setting is written exactly once per user choice; `Settings.update` keeps `notify` on, so the engine re-publishes and refreshes `pr_health`.

## Tests (write first)

- The toolbar has a "PRs:" label and a combo with Mine / All / None; it starts at the saved mode (default All).
- Choosing an item in the combo saves `prs.unlinked` once and checks the matching submenu action.
- Triggering a submenu action moves the combo to the same mode and saves once (the combo's own slot does not write again).
