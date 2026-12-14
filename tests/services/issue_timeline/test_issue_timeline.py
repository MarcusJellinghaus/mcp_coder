"""Tests for services.issue_timeline.timeline: the ``IssueTimeline`` result type."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from typing import Any

import pytest

from mcp_coder.services.issue_timeline.timeline import IssueTimeline

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)


def test_issue_timeline_github_not_found_defaults_to_false() -> None:
    timeline = IssueTimeline((), T0, None, None, None)

    assert timeline.github_not_found is False


@pytest.mark.parametrize(
    ("github_error", "jenkins_error", "comments_error", "pr_error"),
    [
        pytest.param(None, None, None, None, id="none-failed"),
        pytest.param("github down", None, None, None, id="github-failed"),
        pytest.param(None, "jenkins down", None, None, id="jenkins-failed"),
        pytest.param(None, None, "comments down", None, id="comments-failed"),
        pytest.param(None, None, None, "PR lookup failed", id="pr-failed"),
        pytest.param(
            "github down",
            "jenkins down",
            "comments down",
            "PR lookup failed",
            id="all-failed",
        ),
    ],
)
def test_issue_timeline_part_errors(
    github_error: str | None,
    jenkins_error: str | None,
    comments_error: str | None,
    pr_error: str | None,
) -> None:
    timeline = IssueTimeline(
        (), T0, github_error, jenkins_error, None, comments_error, pr_error
    )

    assert timeline.part_errors() == {
        "github": github_error,
        "jenkins": jenkins_error,
        "comments": comments_error,
        "pr": pr_error,
    }


def test_issue_timeline_part_errors_covers_every_error_field() -> None:
    error_fields = [
        field.name
        for field in dataclasses.fields(IssueTimeline)
        if field.name.endswith("_error")
    ]
    values: dict[str, Any] = {name: f"{name} failed" for name in error_fields}
    timeline = dataclasses.replace(IssueTimeline((), T0, None, None, None), **values)

    errors = timeline.part_errors()

    assert sorted(errors) == sorted(
        name.removesuffix("_error") for name in error_fields
    )
    assert {f"{key}_error": value for key, value in errors.items()} == values
