# Step 5 — App identity: application name, window icon, Windows AppUserModelID

## LLM prompt

Read `pr_info/steps/summary.md` (design change 5), then implement this step (`pr_info/steps/step_5.md`) only. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/ui/app_identity.py` (new)
- `src/mcp_coder/hub/ui/app.py` — call it first in `run_hub`; set the name and the window icon.
- `tests/hub/ui/test_app_identity.py` (new)
- `tests/hub/ui/test_app.py` — autouse fixture patching the identity function; name / icon assertions.

## WHAT

```python
"""Windows identity of the hub process: AppUserModelID and its display name."""

APP_NAME = "mcp-coder hub"
APP_USER_MODEL_ID = "mcp-coder.hub"
REGISTRY_KEY = rf"Software\Classes\AppUserModelId\{APP_USER_MODEL_ID}"

def register_windows_identity() -> None:
    """Give the process its own AppUserModelID and register its display name.

    Windows only; elsewhere a no-op. Must run before the ``QApplication`` is
    created. Writes ``HKCU\\<REGISTRY_KEY>`` with ``DisplayName`` only (no
    icon file ships with the package); the write is idempotent and never
    removed. A failure is logged once and does not stop the hub.
    """
```

## HOW

- `winreg` is imported at module level under a platform check, not inside the function (ruff `PLC0415` is selected for `src/` and no allowed noqa reason fits):
  `if sys.platform == "win32":` / `    import winreg` right after the other imports. Tests patch `CreateKeyEx` / `SetValueEx` by string target (see Tests).
- Inside the function, a positive guard, no early return (mypy `warn_unreachable` on Linux CI), as in `utils/tui_preparation.py`:
  `if sys.platform == "win32" and hasattr(ctypes, "windll"):` → the registry and AppUserModelID calls inside the block.
- `run_hub`:
  1. `register_windows_identity()` as its first statement (before `QApplication(...)`); referenced as a module attribute (`from .app_identity import APP_NAME, register_windows_identity` — tests patch `app_module.register_windows_identity`).
  2. After the app exists: `app.setApplicationName(APP_NAME)` (no `setApplicationDisplayName`; it then returns the name and the window title is not doubled) and `app.setWindowIcon(tray.paint_icon(Attention.NONE, 0))` (dialogs get it too).
- Docstring of `run_hub`: one sentence about the identity.

## ALGORITHM

```
# module level
if sys.platform == "win32":
    import winreg

# register_windows_identity
if sys.platform == "win32" and hasattr(ctypes, "windll"):
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
    except OSError as exc:
        logger.warning("Could not register the hub's Windows identity: %s", exc)
```

## DATA

- `QApplication.applicationName() == "mcp-coder hub"`, `applicationDisplayName()` the same; `QApplication.windowIcon()` not null.

## Tests (write first)

- `test_app_identity.py` (`pytest.mark.skipif(sys.platform != "win32")`): plain unit tests, no Qt fixtures. mypy (strict, Linux CI) checks this file even though the tests are skipped there, and it knows `ctypes.windll` and the `winreg` names only on win32. So the file never names them as attributes:
  - Patch by string target with `raising=False`, as `tests/utils/test_tui_preparation.py` does: `monkeypatch.setattr("ctypes.windll", fake_windll, raising=False)` (a `MagicMock`, whose `shell32.SetCurrentProcessExplicitAppUserModelID` records the call), `monkeypatch.setattr("mcp_coder.hub.ui.app_identity.winreg.CreateKeyEx", recorder, raising=False)` and the same for `SetValueEx`.
  - Assertions that need `winreg` constants read them through `winreg = importlib.import_module("winreg")` (a `ModuleType`, so attribute access is `Any` for mypy), or sit inside an `if sys.platform == "win32":` block. No `import winreg` and no `app_identity.winreg` / `ctypes.windll` attribute access in the test file.
  - Assert the ID, the key path `REGISTRY_KEY` under `HKEY_CURRENT_USER` and `("DisplayName", REG_SZ, "mcp-coder hub")`; a second test makes `CreateKeyEx` raise `OSError` → no exception, one warning logged.
- `test_app.py`: autouse fixture `monkeypatch.setattr(app_module, "register_windows_identity", recorder)` so no test writes HKCU or sets the test process's AppUserModelID. New test (with `run_engine`, quit via timer as the existing tests do): the recorder ran once, `QApplication.applicationName() == "mcp-coder hub"`, `not QApplication.windowIcon().isNull()`.
