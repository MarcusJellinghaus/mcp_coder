"""Label catalogue config shared by the hub tests and ``tests/hub/builders.py``.

Imports nothing from other test packages, so ``builders.py`` stays
self-contained.
"""

from __future__ import annotations

from typing import Any

CATALOGUE_CONFIG: dict[str, Any] = {
    "workflow_labels": [
        {
            "internal_id": "created",
            "name": "status-01:created",
            "color": "10b981",
            "description": "Fresh issue",
            "category": "human_action",
            "default": True,
            "vscodeclaude": {
                "emoji": "x",
                "display_name": "X",
                "stage_short": "x",
                "commands": ["/x"],
            },
        },
        {
            "internal_id": "analysed_awaiting_blocker",
            "name": "status-01b:analysed-awaiting-blocker",
            "color": "34d399",
            "description": "Analysed while blocked",
            "category": "human_action",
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
        {
            "internal_id": "plan_review",
            "name": "status-04:plan-review",
            "color": "3b82f6",
            "description": "Plan ready for review",
            "category": "human_action",
            "vscodeclaude": {
                "emoji": "x",
                "display_name": "X",
                "stage_short": "x",
                "commands": ["/x"],
            },
        },
        {
            "internal_id": "implementing_failed",
            "name": "status-06f:implementing-failed",
            "color": "b60205",
            "description": "Implementation failed",
            "category": "human_action",
            "failure": True,
            "vscodeclaude": {
                "emoji": "x",
                "display_name": "X",
                "stage_short": "x",
                "commands": ["/x"],
            },
        },
    ],
    "ignore_labels": [
        {
            "name": "Epic",
            "color": "d4c5f9",
            "description": "Epic",
            "epic": True,
            "ignore_status": True,
        },
        {
            "name": "Overview",
            "color": "d4c5f9",
            "description": "Overview",
            "epic": True,
        },
        {"name": "wait", "color": "cccccc", "description": "Waiting", "epic": False},
    ],
}
