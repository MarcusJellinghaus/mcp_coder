"""Hard-coded label names name real workflow labels of the right category.

``WORKFLOW_MAPPING``, ``PRIORITY_ORDER`` and ``PR_CREATED_LABEL`` spell label
names out instead of reading ``labels.json``; these tests hold them to the
shipped file.
"""

from __future__ import annotations

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.config.workflow_mapping import WORKFLOW_MAPPING
from mcp_coder.workflows.coordinator.command_templates import PRIORITY_ORDER
from mcp_coder.workflows.pr_health.checks import PR_CREATED_LABEL


def test_workflow_mapping_names_match() -> None:
    labels = load_label_catalogue()
    wrong: list[str] = []
    for label, config in WORKFLOW_MAPPING.items():
        for name, category in (
            (label, "bot_pickup"),
            (config["next_label"], "bot_busy"),
        ):
            info = labels.status(name)
            if info is None or info.category != category:
                found = None if info is None else info.category
                wrong.append(f"{name} (expected {category}, found {found})")
    assert not wrong, f"WORKFLOW_MAPPING names not matching labels.json: {wrong}"


def test_priority_order_names_match() -> None:
    labels = load_label_catalogue()
    unknown = [name for name in PRIORITY_ORDER if labels.status(name) is None]
    assert not unknown, f"PRIORITY_ORDER names unknown to labels.json: {unknown}"


def test_pr_created_label_matches() -> None:
    labels = load_label_catalogue()
    assert labels.by_id("pr_created").name == PR_CREATED_LABEL
