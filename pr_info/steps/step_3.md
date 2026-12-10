# Step 3 — Help → About…

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only. Steps 1 and 2 are done (`hub/core/about.py`, `show_text_dialog(..., copy=True)`).
> TDD: add the test to `tests/hub/ui/test_window_chrome.py` first, then change `src/mcp_coder/hub/ui/window_chrome.py`.
> Run the checks listed at the end; all must pass. One commit for the step.

## WHERE

- Modified: `src/mcp_coder/hub/ui/window_chrome.py`
- Modified: `tests/hub/ui/test_window_chrome.py` (module already marked `hub_ui_integration`)

## WHAT

```python
def current_about() -> AboutInfo:
    """Return the About text and startup lines with this process's PySide6 / Qt versions."""

class WindowChrome(WindowActions):
    def _build_help_menu(self) -> None: ...   # Legend, then "About…"
    def show_about(self) -> None: ...         # opens the About dialog
```

Add `"current_about"` to `__all__`. Update the module and class docstrings ("Help → Legend" → "Help → Legend and About").

## HOW

- Imports: `import PySide6`, `from PySide6.QtCore import Qt, qVersion`, `from ..core.about import AboutInfo, build_about`, `from .text_dialog import show_text_dialog`.
- `current_about()` → `build_about(PySide6.__version__, qVersion())`.
- `_build_help_menu`: after the Legend entry, `about = self.menu("Help").addAction("About…")` and `about.triggered.connect(partial(self._on_view_entry, self.show_about))` (same pattern as Legend).
- `show_about()` → `show_text_dialog("About mcp-coder hub", current_about().text, self, copy=True)`.
- The About text is built on each click (cheap: metadata reads plus one git HEAD read).

## ALGORITHM

```
help = self.menu("Help")
help.addAction("Legend") → show_legend
help.addAction("About…") → show_about
show_about: show_text_dialog("About mcp-coder hub", current_about().text, self, copy=True)
```

## DATA

`current_about()` returns `hub.core.about.AboutInfo` (`text`, `log_lines`).

## Tests

`test_help_about_opens_the_about_dialog(make_hub_window, qtbot)`:

- Help is still the last menu-bar entry; its action texts are `["Legend", "About…"]`.
- Trigger About…; find the visible top-level `QDialog` titled `About mcp-coder hub`; its `QPlainTextEdit` text starts with `Version\n` and contains `\n\nEnvironment\n`; it has a `QPushButton` with text `Copy`.
- Close the dialog at the end.
- Do not assert real version or path values (covered in step 1 with injected lookups).

Keep the existing `test_help_legend_is_the_last_menu_and_shows_the_legend` passing.

## Checks

- `run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_window_chrome.py"])`
- `run_mypy_check`, `run_ruff_check`, `run_lint_imports_check`
- `run_format_code` before the commit.

Commit message: `feat(hub): Help → About with version and environment`
