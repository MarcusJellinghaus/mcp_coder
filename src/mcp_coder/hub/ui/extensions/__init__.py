"""Qt-side registries the window reads as module attributes.

``UI_ACTIONS`` maps an action id to the handler that runs on the UI thread
after every run of that action (``ok`` or not). The window looks the handler
up at call time, so tests can monkeypatch the dict.
"""

from __future__ import annotations

from ..base import RunAction, UiActionHandler

__all__ = ["UI_ACTIONS", "RunAction", "UiActionHandler"]

UI_ACTIONS: dict[str, UiActionHandler] = {}
