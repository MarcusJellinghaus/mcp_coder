"""Tests for hub.core.actions.labels."""

from __future__ import annotations

from mcp_coder.hub.core.actions.labels import workflow_label_names


def test_workflow_label_names_maps_internal_ids_to_names() -> None:
    names = workflow_label_names()
    assert names["pr_created"] == "status-10:pr-created"
    assert names["merge_conflict"] == "status-71:merge-conflict"
