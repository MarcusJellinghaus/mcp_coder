# Step 2 — Move `DockSpec` / `UiExtension` to `hub/ui/extensions/specs.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Move the `DockSpec` and `UiExtension` dataclasses out of
> `src/mcp_coder/hub/ui/extensions/__init__.py` into a new
> `src/mcp_coder/hub/ui/extensions/specs.py`; `__init__.py` imports them back for its
> registries and `__all__`. Callers keep importing from the package. One commit.

## WHERE

- New: `src/mcp_coder/hub/ui/extensions/specs.py`
- Modify: `src/mcp_coder/hub/ui/extensions/__init__.py`

## Tests

No new test: the existing Qt tests `tests/hub/ui/test_persistence.py` and
`tests/hub/ui/test_window_chrome.py` import `DockSpec` / `UiExtension` from the
package and monkeypatch `DOCKS` / `UI_EXTENSIONS`; they must pass unchanged. They carry
the `hub_ui_integration` marker (local Qt only), so run them with that marker.
Step 3's content-rule test locks the result in.

## WHAT

`hub/ui/extensions/specs.py`:

```python
"""Specs for the Qt-side registries: dock widgets and window hooks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..base import HubEngineLike

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication, QWidget

    from ..adapter import QtSnapshotBridge
    from ..main_window import HubMainWindow


@dataclass(frozen=True)
class DockSpec: ...      # unchanged, including docstring and fields

@dataclass(frozen=True)
class UiExtension: ...   # unchanged
```

`hub/ui/extensions/__init__.py` after the step:

- keeps its docstring, `from __future__ import annotations`, `partial`, the dialog /
  `tray` / `filter_header` / `chart_dialog` imports, `from ..base import RunAction,
  UiActionHandler`, `__all__` (unchanged), and the three registries;
- adds `from .specs import DockSpec, UiExtension`;
- drops `Callable`, `dataclass`, `TYPE_CHECKING`, `HubEngineLike` and the
  `if TYPE_CHECKING:` block (they move to `specs.py`, otherwise ruff F401 fires).

## HOW

- `specs.py` needs `from __future__ import annotations`; Qt types only under
  `TYPE_CHECKING`. `HubEngineLike` stays a runtime import, as today.
- The window looks registries up at call time, so monkeypatching keeps working.

## ALGORITHM

None — code is moved unchanged.

## DATA

`DockSpec(id: str, title: str, order: int, factory: Callable[[HubMainWindow, QtSnapshotBridge], QWidget], default_visible: bool = True)`
and `UiExtension(id: str, install: Callable[[HubMainWindow, QtSnapshotBridge, QApplication, HubEngineLike], None])` — unchanged.

## Done when

- `extensions/__init__.py` contains no `class` and no `if TYPE_CHECKING:` block.
- The project's checks pass (including the architecture checks, since a module was added).
