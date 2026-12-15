"""Tests for the review workflow definition."""

from pathlib import Path

import pytest

from mcp_coder.workflow_utils.runtime import RunContext, WorkflowDefinition
from mcp_coder.workflows.review.config import (
    REVIEW_IMPLEMENTATION,
    REVIEW_PLAN,
    ReviewConfig,
)
from mcp_coder.workflows.review.definition import review_config, review_definition


def _run(tmp_path: Path, definition: WorkflowDefinition) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=123,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=definition,
    )


@pytest.mark.parametrize("config", [REVIEW_PLAN, REVIEW_IMPLEMENTATION])
def test_review_definition_copies_lane_fields(config: ReviewConfig) -> None:
    """The definition takes its runtime fields from the lane config."""
    definition = review_definition(config)

    assert definition.display_name == config.display_name
    assert definition.busy_label_id == config.busy_label_id
    assert definition.failure_labels == config.failure_labels
    assert "general" in definition.failure_labels
    assert definition.config is config


@pytest.mark.parametrize("config", [REVIEW_PLAN, REVIEW_IMPLEMENTATION])
def test_review_definition_leaves_success_and_end_to_the_script(
    config: ReviewConfig,
) -> None:
    """The script sets the final label and logs its own end line."""
    definition = review_definition(config)

    assert definition.success_label_id is None
    assert definition.end_line is None
    assert definition.crashed_parts is None
    assert definition.failed_parts is None
    assert definition.step_texts == {}


@pytest.mark.parametrize("config", [REVIEW_PLAN, REVIEW_IMPLEMENTATION])
def test_review_config_returns_the_lane_config(
    tmp_path: Path, config: ReviewConfig
) -> None:
    """The accessor returns the config object the definition was built from."""
    run = _run(tmp_path, review_definition(config))

    assert review_config(run) is config


def test_review_config_rejects_other_definitions(tmp_path: Path) -> None:
    """A run without a review definition is a programming error."""
    plain = WorkflowDefinition(
        display_name="Other",
        busy_label_id="busy",
        failure_labels={"general": "failed"},
        step_texts={},
    )

    with pytest.raises(TypeError):
        review_config(_run(tmp_path, plain))
