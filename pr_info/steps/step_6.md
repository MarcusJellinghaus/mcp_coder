# Step 6 — Live re-apply on palette change

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` exactly. Write the tests first, then the code. Run mypy, ruff and `tests/hub/ui/test_main_window.py`, `test_chrome.py` with `markers=["hub_ui_integration"]`. Then run the full unit suite once and all `hub_ui_integration` tests once. Format, then make exactly one commit.

## WHERE

- `src/mcp_coder/hub/ui/main_window.py`
- Tests: `tests/hub/ui/test_main_window.py`

## WHAT

```python
class HubMainWindow(WindowChrome):
    def changeEvent(self, event: QEvent) -> None: ...   # Qt override
    def _apply_palette(self) -> None: ...
```

## HOW

- `changeEvent`: call `super().changeEvent(event)`; on `QEvent.Type.PaletteChange` schedule `_apply_palette` with `QTimer.singleShot(0, self, self._apply_palette)`. Deferred because the window receives `PaletteChange` before its children (footer, header) have their new palette. The receiver-context overload lets Qt drop the queued call once the window is destroyed. No "built" guard: a `singleShot(0, …)` queued during `__init__` fires only after `__init__` returns.
- `_apply_palette` re-applies everything that read the palette once:
  - `apply_chrome(self, self.toolbar)` (menu bar + toolbar stylesheets);
  - `self.model.reset_palette_cache()` and `self.tree.viewport().update()` (header band, dark backgrounds);
  - `self.tree.header().viewport().update()`;
  - `self._render_footer(snapshot.footer)` when `self.model.snapshot` is not `None` (attention backgrounds and message style).
- Covers all three triggers: View → Theme (`apply_theme` → Qt changes the app palette), Windows switching while on "System", and `window.setPalette` (tests).
- `QEvent` from `PySide6.QtCore`; pylint `invalid-name` disable on `changeEvent` like the other Qt overrides.

## ALGORITHM

```
changeEvent(event):
    super().changeEvent(event)
    if event.type() == QEvent.Type.PaletteChange:
        QTimer.singleShot(0, self, self._apply_palette)  # context: dropped once the window is destroyed
_apply_palette():
    apply_chrome(self, self.toolbar); self.model.reset_palette_cache(); self.tree.viewport().update()
    self.tree.header().viewport().update()
    if self.model.snapshot is not None: self._render_footer(self.model.snapshot.footer)
```

## DATA

None.

## Tests (write first, `tests/hub/ui/test_main_window.py`)

Dark palette: `Window` `#2d2d2d`, `Base` `#2a2a2a`, `Mid` `#505050`.

- `window.setPalette(dark)` → `qtbot.waitUntil`: the toolbar stylesheet contains `chrome_colours(dark)[0].name()`.
- A window with a published snapshot holding a RED footer item: `window.setPalette(dark)` → `qtbot.waitUntil`: that footer label's stylesheet contains `DARK_BACKGROUNDS["#f9c9c9"]`.
- Model cache reset: with a group header row shown, `QGuiApplication.setPalette(dark)` (save and restore the app palette in a fixture) → `qtbot.waitUntil`: the header row's `BackgroundRole` equals `header_band(dark)`. This also proves an application palette change reaches the window's `changeEvent`.
- Existing `tests/hub/ui/test_chrome.py` tests keep passing (they call `setPalette` + `apply_chrome`; the deferred re-apply yields the same stylesheets).
