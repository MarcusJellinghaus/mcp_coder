# Step 8 — View → Pull requests without issue submenu

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_8.md`). Steps 1–7 are done. Write the tests first, then the code.
Run mypy, ruff and the pytest commands below; all must pass. One commit.

If `window_chrome.py` already has a View → Theme submenu with radio items (#1732),
build this submenu in the same form.

## WHERE

- `src/mcp_coder/hub/ui/window_chrome.py` (modify)
- `src/mcp_coder/hub/ui/main_window.py` (call the builder next to `self._build_help_menu()`)
- `tests/hub/ui/test_pr_rows_ui.py` (extend; `hub_ui_integration`)

## WHAT

```python
UNLINKED_LABELS: tuple[tuple[UnlinkedMode, str], ...] = (("mine", "Mine"), ("all", "All"), ("none", "None"))

def _build_prs_menu(self) -> None:
    """Add View → Pull requests without issue: Mine / All / None (exclusive, checkable)."""

def _on_unlinked_mode(self, mode: UnlinkedMode, checked: bool) -> None:
    """Save ``prs.unlinked`` when an item is checked."""
```

## HOW

- UI-only, like `_build_help_menu`: not a `ui_registry.MenuEntry`, because `MenuEntry`
  has no radio form.
- `submenu = self.menu("View").addMenu("Pull requests without issue")`. Add a
  `QActionGroup(self)` with `setExclusive(True)` and one checkable `QAction` per mode.
  Check the action for `unlinked_mode(self._engine.settings.snapshot())`.
- `act.triggered.connect(partial(self._on_unlinked_mode, mode))` → when `checked`, call
  `self._engine.settings.update(UNLINKED_KEY, lambda _old: mode)`. `notify` stays True,
  so the engine re-publishes and refreshes `pr_health` (step 2).
- In `main_window.py`, call `self._build_prs_menu()` after `self._build_menus()` and
  before `self._build_help_menu()`, so the submenu goes into the existing View menu.

## ALGORITHM

```
current = unlinked_mode(engine.settings.snapshot())
group = QActionGroup(self, exclusive)
for mode, label in UNLINKED_LABELS:
    act = submenu.addAction(label); act.setCheckable(True); act.setChecked(mode == current)
    group.addAction(act); act.triggered.connect(partial(self._on_unlinked_mode, mode))
```

## DATA

Writes `hub.json` → `{"prs": {"unlinked": "<mode>"}}`.

## Tests (write first) — `tests/hub/ui/test_pr_rows_ui.py`

Use the window fixture of the existing hub UI tests.

- The View menu has a "Pull requests without issue" submenu with Mine / All / None;
  Mine is checked by default.
- Triggering All writes `prs.unlinked == "all"` to the settings store and unchecks Mine.
- With `prs.unlinked = "none"` saved, None starts checked.

## Checks

```
mcp__mcp-tools-py__run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_pr_rows_ui.py"])
mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter>])        # full unit suite once
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
```
