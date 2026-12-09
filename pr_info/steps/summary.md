# Summary — #1694 Refactor: split `src/mcp_coder/hub/ui/main_window.py` (660 lines)

Part of epic #1629 (every file well below 650 lines). Pure move: no behaviour change.

Rules: `.claude/knowledge_base/refactoring_principles.md` and
`docs/processes-prompts/refactoring-guide.md`. Issue #1694 lists the extra allowed edits.

## Problem

`main_window.py` is one class, `HubMainWindow` (~590 lines). Moving top-level symbols
alone cannot get the file well below 650 lines.

## Architectural / design change

`HubMainWindow` gets two base classes in a single inheritance chain. Whole methods
move into them unchanged:

```
QMainWindow
  └─ WindowActions   (window_actions.py)  action path: row menu, inline button,
       │                                  link, double-click, footer message, UI handlers
       └─ WindowChrome  (window_chrome.py) toolbar, menu bar, Help → Legend
            └─ HubMainWindow (main_window.py) __init__, tree setup, column chooser,
                                              layout, zoom, persistence, snapshots,
                                              window API, docks, extensions
```

- **Single chain, not mixins.** `WindowChrome._on_menu_action` calls `self.run_action`,
  which only type-checks if `WindowChrome` derives from `WindowActions`.
- **The base classes hold methods only.** They have no `__init__`. `HubMainWindow.__init__`
  still creates every attribute. Each base class carries bare class-level annotations, with
  no values, for the attributes its methods read, so mypy strict passes. A bare annotation
  creates no attribute at runtime.
- **No stub methods** on the base classes. A stub would hide the real method later in the
  MRO.
- **No import cycle.** The new modules never import `main_window`. `extensions` imports
  `HubMainWindow` under `TYPE_CHECKING` only, so `window_actions → extensions` is safe at
  runtime.
- **Registry lookups stay module attributes at call time** (`actions.ACTIONS`,
  `extensions.UI_ACTIONS`, `ui_registry.*`, `view_modes.VIEW_MODES`). Tests monkeypatch
  them.
- **`_build_docks` and `_install_extensions` stay in `main_window.py`.** They pass `self`
  to callbacks typed for `HubMainWindow`; inside `WindowChrome`, mypy would report
  `arg-type`. `_build_view_entries` stays too, because it binds zoom and layout methods
  that stay.

Extra edits the issue allows, and nothing else:
- two class statements with class docstrings;
- the class-level annotations listed in each step;
- `HubMainWindow`'s base class changes, to `WindowActions` in step 1 and to
  `WindowChrome` in step 2;
- module docstrings and `__all__` in the two new modules;
- removing the `# --- action path` section comment.

The `# --- chrome` comment stays.

KISS choice: `WindowChrome` annotates only the attributes its moved methods read
(`_options`, `toolbar`, `view_mode_combo`, `toggle_actions`, `_menus`). `docks` is read
only by methods that stay in `main_window.py`, so it gets no annotation (and
`window_chrome.py` has no `QDockWidget` import).

## Files

| Action | Path | Approx. lines after |
|--------|------|---------------------|
| Create | `src/mcp_coder/hub/ui/window_actions.py` | ~175 |
| Create | `src/mcp_coder/hub/ui/window_chrome.py` | ~110 |
| Modify | `src/mcp_coder/hub/ui/main_window.py` | ~437 |

Unchanged: all tests (`tests/hub/ui/` already has `test_window_actions.py`,
`test_window_chrome.py` and `test_main_window.py`), `.importlinter`, `tach.toml`,
`vulture_whitelist.py`, `.large-files-allowlist`, docs. No patch targets name
`main_window.*`.

## Tests (TDD note)

This is a pure move, so no new tests. The existing tests build `HubMainWindow`
(`tests/hub/ui/conftest.py`) and exercise every moved method through inheritance; they
are the safety net and must stay green and unchanged after each step.

Every file in `tests/hub/ui/` carries `pytestmark = pytest.mark.hub_ui_integration`, so
the unit filter runs none of them. Run them with that marker. They need only local
PySide6 (offscreen), no external services:

```python
mcp__mcp-tools-py__run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui"])
```

## Steps

1. `step_1.md`: create `window_actions.py`; `HubMainWindow(WindowActions)`.
2. `step_2.md`: create `window_chrome.py`; `HubMainWindow(WindowChrome)`; final
   verification (file size, compact diff, test count, all checks).
