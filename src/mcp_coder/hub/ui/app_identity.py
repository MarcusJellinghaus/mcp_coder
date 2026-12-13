"""Windows identity of the hub process: AppUserModelID and its display name."""

from __future__ import annotations

import ctypes
import logging
import sys

if sys.platform == "win32":
    import winreg  # pylint: disable=import-error

__all__ = [
    "APP_NAME",
    "APP_USER_MODEL_ID",
    "REGISTRY_KEY",
    "register_windows_identity",
]

logger = logging.getLogger(__name__)

APP_NAME = "mcp-coder hub"
"""Application name shown by Windows (taskbar, notifications) and Qt."""

APP_USER_MODEL_ID = "mcp-coder.hub"
"""AppUserModelID that separates the hub from other Python processes."""

REGISTRY_KEY = rf"Software\Classes\AppUserModelId\{APP_USER_MODEL_ID}"
"""Key below ``HKEY_CURRENT_USER`` holding the ID's ``DisplayName``."""


def register_windows_identity() -> None:
    r"""Give the process its own AppUserModelID and register its display name.

    Windows only; elsewhere a no-op. Must run before the ``QApplication`` is
    created. Writes ``HKCU\<REGISTRY_KEY>`` with ``DisplayName`` only (no
    icon file ships with the package); the write is idempotent and never
    removed. A failure is logged once and does not stop the hub.
    """
    # Positive platform guard: code after a platform-guarded early return is
    # reported as unreachable by mypy (warn_unreachable) on other platforms.
    if sys.platform == "win32" and hasattr(ctypes, "windll"):
        try:
            result = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                APP_USER_MODEL_ID
            )
            if result != 0:
                # HRESULT: the low 32 bits, shown unsigned as Windows does.
                logger.warning(
                    "Could not set the hub's AppUserModelID: HRESULT 0x%08X",
                    result & 0xFFFFFFFF,
                )
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
                winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        except OSError as exc:
            logger.warning("Could not register the hub's Windows identity: %s", exc)
