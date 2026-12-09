# Step 2 — Move toolbar, menus and Help → Legend into `WindowChrome` (`window_chrome.py`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`)
> for issue #1694. Step 1 is done (`WindowActions` exists). This is a pure move: cut whole
> methods from `HubMainWindow` in `src/mcp_coder/hub/ui/main_window.py` into a new class
> `WindowChrome(WindowActions)` in `src/mcp_coder/hub/ui/window_chrome.py`. Keep bodies,
> decorators, comments and indentation unchanged. Make only the edits listed here. Do not
> change tests. Run the checks and the final verification below; all must pass. Produce
> exactly one commit.

## Precondition

- `src/mcp_coder/hub/ui/window_actions.py` exists.
- `main_window.py` has `class HubMainWindow(WindowActions)`.
- `main_window.py` still contains `_FILTERS_PREFIX`, `_toggle_checked` and the 8 methods
  listed under WHAT.

If not: write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `src/mcp_coder/hub/ui/window_chrome.py`
- Modify `src/mcp_coder/hub/ui/main_window.py`

## WHAT

New module `window_chrome.py`, in this order:

1. Module docstring, for example:
   `"""The hub window's chrome: toolbar, menu bar and Help → Legend."""`
2. `from __future__ import annotations` and the imports (see HOW).
3. `__all__ = ["WindowChrome"]`
4. Moved unchanged from `main_window.py`, in this order:
   ```python
   _FILTERS_PREFIX = "filters."


   def _toggle_checked(engine: HubEngineLike, toggle: ui_registry.ToolbarToggle) -> bool:
       ...  # body unchanged
   ```
5. The class:
   ```python
   class WindowChrome(WindowActions):
       """Toolbar, menu bar and Help → Legend of the hub window.

       ``HubMainWindow.__init__`` sets the attributes annotated here.
       """

       _options: HubOptions
       toolbar: QToolBar
       view_mode_combo: QComboBox
       toggle_actions: dict[str, QAction]
       _menus: dict[str, QMenu]

       # methods moved unchanged, in their source order:
       # block 1 (directly after "# --- chrome" in main_window.py):
       #   _build_toolbar(self) -> None
       #   _on_view_mode_changed(self, index: int) -> None
       #   menu(self, title: str) -> QMenu
       #   _build_menus(self) -> None
       #   _on_menu_action(self, action_id: str, _checked: bool = False) -> None
       # block 2 (after _build_view_entries in main_window.py):
       #   _build_help_menu(self) -> None
       #   show_legend(self) -> None
       #   @staticmethod _on_view_entry(slot: Callable[[], None], _checked: bool = False) -> None
   ```
   `docks` gets no annotation: none of these methods reads it (see the summary's KISS
   choice).

Changes in `main_window.py`:
- Cut `_FILTERS_PREFIX` and `_toggle_checked`, together with the blank lines around
  them.
- Cut the 8 methods (block 1 and block 2).
- Keep the `# ----------------------------------------------------------------- chrome`
  comment. `_build_docks`, `_build_view_entries` and `_install_extensions` stay under it,
  in their order.
- `class HubMainWindow(WindowActions):` → `class HubMainWindow(WindowChrome):`
- `__init__` stays unchanged, including its `self._menus: dict[str, QMenu] = {}`,
  `toggle_actions` and `docks` annotations.

## HOW

Imports in `window_chrome.py`:

```python
from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QComboBox, QMenu, QMessageBox, QToolBar

from ..core import ui_registry, view_modes
from ..core.filters import Filters
from ..core.options import HubOptions
from .base import HubEngineLike, locked_by_no_launch
from .tree_model import ATTENTION_LEGEND
from .window_actions import WindowActions
```

Import changes in `main_window.py`:
- `from ..core import actions, ui_registry, view_modes` → `from ..core import actions`
- Remove `from ..core.filters import Filters`.
- `from .base import HubEngineLike, locked_by_no_launch` → `from .base import HubEngineLike`
- `from .tree_model import ATTENTION_LEGEND, HubTreeModel` → `from .tree_model import HubTreeModel`
- QtWidgets: remove `QMessageBox`. Keep `QComboBox`, `QToolBar` and `QMenu` (used in
  `__init__` / `_header_menu`) and `QDockWidget` (`__init__`, `_build_docks`).
- `from .window_actions import WindowActions` → `from .window_chrome import WindowChrome`
- Keep `partial`, `Callable` and `QKeySequence` (`_build_view_entries` and
  `_header_menu` still use them).

Rules:
- Keep `ui_registry.TOOLBAR_TOGGLES`, `ui_registry.MENU_ENTRIES`,
  `ui_registry.apply_toggle` and `view_modes.VIEW_MODES` / `view_modes.resolve_view_mode`
  as module-attribute lookups.
- Keep both `# pylint: disable-next=no-member  # inherited Qt signal` comments in
  `_build_toolbar`.
- `window_chrome.py` must not import `main_window`.
- No stub methods and no `__init__` in `WindowChrome`.
- If ruff reports an unused import (F401), delete that import, and nothing else.

## ALGORITHM

```
check precondition
create window_chrome.py: docstring, imports, __all__, _FILTERS_PREFIX, _toggle_checked
add class WindowChrome(WindowActions) with docstring + 5 annotations
cut method blocks 1 and 2 from HubMainWindow into it unchanged, in source order
switch HubMainWindow's base to WindowChrome; fix imports in main_window.py
format → mypy → ruff → pytest → final verification → commit
```

## DATA

No new data structures or return values. Signatures and behaviour are unchanged.
MRO after this step: `HubMainWindow → WindowChrome → WindowActions → QMainWindow → …`.

## Checks (all must pass)

```python
mcp__mcp-tools-py__run_format_code()
mcp__mcp-tools-py__run_mypy_check()
mcp__mcp-tools-py__run_ruff_check()
mcp__mcp-tools-py__run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui"])
```

If the pytest run reports every `tests/hub/ui` test as skipped: write one line to
`pr_info/.blocked.txt` and stop.

If mypy reports an error that only a body edit or importing `main_window` would fix:
write one line to `pr_info/.blocked.txt` and stop.

## Final verification (issue acceptance criteria)

- `mcp__mcp-workspace__check_file_size(max_lines=650)` passes. `main_window.py` (~437),
  `window_actions.py` (~175) and `window_chrome.py` (~110) are not listed.
- No test lost: `git diff main -- tests` is empty, and
  `run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui", "--collect-only", "-q"])`
  reports no collection errors.
- Compact diff: `mcp__mcp-workspace__git(command="diff", args=["main...HEAD"])` after the
  commit (or `["main"]` before it). It must show only moved blocks, import lines and the
  allowed edits from the summary.
- Full unit suite: `run_pytest_check` with the unit filter from `.claude/CLAUDE.md`.
- `run_pylint_check()`, `run_vulture_check()`, `run_lint_imports_check()` and
  `run_tach_check()`.

## Commit

Message: `refactor(hub/ui): move toolbar and menus into WindowChrome (#1694)`.
Commit with `paths=["src/mcp_coder/hub/ui/window_chrome.py", "src/mcp_coder/hub/ui/main_window.py"]`.
