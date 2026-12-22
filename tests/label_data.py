"""Shared label data: a minimal valid ``labels.json`` config; test packages may import it."""

from __future__ import annotations

from typing import Any


def minimal_labels_config() -> dict[str, Any]:
    """Return a fresh minimal config that passes ``validate_labels_config``.

    One label per category (``status-01:created`` is the default and has
    ``vscodeclaude.commands``), ignore label ``blocked`` and the pinned hub
    label ``pinned``. A new dict per call, so a test may change it freely.
    """
    return {
        "workflow_labels": [
            {
                "internal_id": "created",
                "name": "status-01:created",
                "color": "10b981",
                "description": "Fresh issue",
                "category": "human_action",
                "default": True,
                "vscodeclaude": {
                    "emoji": "📝",
                    "display_name": "ISSUE ANALYSIS",
                    "stage_short": "new",
                    "commands": ["/issue_analyse"],
                },
            },
            {
                "internal_id": "awaiting_planning",
                "name": "status-02:awaiting-planning",
                "color": "6ee7b7",
                "description": "Ready for the planning bot",
                "category": "bot_pickup",
            },
            {
                "internal_id": "planning",
                "name": "status-03:planning",
                "color": "a7f3d0",
                "description": "Bot plans",
                "category": "bot_busy",
            },
        ],
        "ignore_labels": [
            {"name": "blocked", "color": "d73a4a", "description": "Blocked"},
        ],
        "hub_labels": [
            {
                "name": "pinned",
                "color": "fbca04",
                "description": "Always listed",
                "pinned": True,
            },
        ],
    }
