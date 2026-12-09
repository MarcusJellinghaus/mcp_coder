# Step 1 — Move the action path into `WindowActions` (`window_actions.py`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
> for issue #1694. It is a pure move: cut whole methods from `HubMainWindow` in
> `src/mcp_coder/hub/ui/main_window.py` into a new class `WindowActions` in
> `src/mcp_coder/hub/ui/window_actions.py`. Keep each body, decorator, comment and
> indentation unchanged. Make only the edits listed here. Do not change tests. Run the
> checks below; all must pass. Produce exactly one commit.

## Precondition

`src/mcp_coder/hub/ui/main_window.py` contains `class HubMainWindow(QMainWindow)` with
all 12 methods listed under WHAT, in one contiguous block under
`# ------------------------------------------------------------ action path`.
If not: write one line to `pr_info/.blocked.txt` and stop.

Before editing, record the baseline test count:
`run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui", "--collect-only", "-q"])`.
Keep the number for step 2.

## WHERE

- Create `src/mcp_coder/hub/ui/window_actions.py`
- Modify `src/mcp_coder/hub/ui/main_window.py`

## WHAT

New module `window_actions.py`, in this order:

1. Module docstring, for example:
   `"""The hub window's action path: row menu, inline button, link and double-click,
   footer message and UI handlers."""`
2. `from __future__ import annotations` and the imports (see HOW).
3. `__all__ = ["WindowActions"]`
4. Moved unchanged from `main_window.py`:
   ```python
   _MESSAGE_TIMEOUT_MS = 10_000
   """How long a failed action's message or a refusal stays in the footer."""
   ```
5. The class:
   ```python
   class WindowActions(QMainWindow):
       """Action dispatch of the hub window: row menu, inline button, links,
       double-click and footer messages.

       ``HubMainWindow.__init__`` sets the attributes annotated here.
       """

       _engine: HubEngineLike
       _bridge: QtSnapshotBridge
       model: HubTreeModel
       tree: QTreeView
       footer: FooterBar
       _columns: tuple[ColumnSpec, ...]

       # methods moved unchanged, in their source order:
       # run_action(self, action_id: str, key: IssueKey | None = None,
       #            repo: RepoName | None = None) -> None
       # _action_done(self, action_id, key, repo, result: ActionResult) -> None
       # _show_message(self, text: str) -> None
       # _row_actions(self, row: RowView) -> list[Action]
       # _trigger(self, action: Action, row: RowView) -> None
       # row_menu(self, index: QModelIndex | QPersistentModelIndex) -> QMenu | None
       # _on_menu_entry(self, action: Action, row: RowView, _checked: bool = False) -> None
       # _on_row_menu_requested(self, pos: QPoint) -> None
       # _on_inline(self, action_id: str, key: IssueKey) -> None
       # _on_link(self, column: int, key: IssueKey) -> None
       # _first_applicable(self, row: RowView, action_ids: Sequence[str]) -> Action | None
       # _on_double_click(self, index: QModelIndex | QPersistentModelIndex) -> None
   ```

Changes in `main_window.py`:
- Cut the `_MESSAGE_TIMEOUT_MS` assignment and its docstring.
- Cut the 12 methods above (everything from `def run_action` to the end of
  `_on_double_click`), and remove the
  `# ------------------------------------------------------------ action path` comment.
- `class HubMainWindow(QMainWindow):` → `class HubMainWindow(WindowActions):`

## HOW

Imports in `window_actions.py` (relative, like the rest of the package):

```python
from collections.abc import Sequence
from concurrent.futures import Future
from functools import partial

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QPoint
from PySide6.QtWidgets import QMainWindow, QMenu, QMessageBox, QTreeView

from ..core import actions
from ..core.actions.base import Action, applicable_actions
from ..core.columns.base import ColumnSpec
from ..core.model import IssueKey, RepoName, RowView
from ..core.results import ActionResult
from . import extensions
from .adapter import QtSnapshotBridge
from .base import HubEngineLike
from .footer import FooterBar
from .tree_model import HubTreeModel
```

Import changes in `main_window.py`:
- Remove `from concurrent.futures import Future`.
- QtCore: remove `QModelIndex` and `QPersistentModelIndex`; keep `QPoint`, `Qt` and `QTimer`.
- QtWidgets: remove `QMainWindow`. Keep `QMessageBox`: `show_legend` still uses it until step 2.
- Remove `from ..core.actions.base import Action, applicable_actions`.
- `from ..core.model import ...`: remove `RepoName` and `RowView`.
- Remove `from ..core.results import ActionResult`.
- Add `from .window_actions import WindowActions`.
- Keep `from ..core import actions, ...` (`__init__` uses `actions.ACTIONS`) and
  `from . import extensions, ...` (docks and extensions use it).

Rules:
- Never `from ..core.actions import ACTIONS`; keep `actions.ACTIONS` and
  `extensions.UI_ACTIONS`.
- Keep every `# pylint: disable…` comment on the moved lines.
- `window_actions.py` must not import `main_window`.
- No stub methods and no `__init__` in `WindowActions`.
- If ruff then reports an unused import (F401) in either file, delete that import, and
  nothing else.

## ALGORITHM

```
check precondition; record baseline test count
create window_actions.py: docstring, imports, __all__, _MESSAGE_TIMEOUT_MS
add class WindowActions(QMainWindow) with docstring + 6 annotations
cut the 12 methods from HubMainWindow into it unchanged (same order, same indentation)
switch HubMainWindow's base to WindowActions; fix imports in main_window.py
format → mypy → ruff → pytest (hub_ui_integration, tests/hub/ui) → commit
```

## DATA

No new data structures or return values. Method signatures and behaviour are unchanged.
MRO after this step: `HubMainWindow → WindowActions → QMainWindow → …`.

## Checks (all must pass)

```python
mcp__mcp-tools-py__run_format_code()
mcp__mcp-tools-py__run_mypy_check()
mcp__mcp-tools-py__run_ruff_check()
mcp__mcp-tools-py__run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui"])
```

If the pytest run reports every `tests/hub/ui` test as skipped (PySide6 / `hub-test`
extra missing): write one line to `pr_info/.blocked.txt` and stop.

If mypy reports an error that only a body edit or importing `main_window` would fix:
write one line to `pr_info/.blocked.txt` and stop.

## Commit

Message: `refactor(hub/ui): move the window action path into WindowActions (#1694)`.
Commit with `paths=["src/mcp_coder/hub/ui/window_actions.py", "src/mcp_coder/hub/ui/main_window.py"]`.
