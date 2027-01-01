from typing import Any

import pytest

from mcp_coder.config.label_config import catalogue_from_config, load_label_catalogue
from mcp_coder.workflows.vscodeclaude.issues import (
    _filter_eligible_vscodeclaude_issues,
    _is_issue_eligible,
    is_status_eligible_for_session,
    status_requires_linked_branch,
)
from tests.github_factories import BLOCKER_CASES, make_issue_data
from tests.label_data import minimal_labels_config

_CATALOGUE = "mcp_coder.workflows.vscodeclaude.issues.load_label_catalogue"

_HUMAN_ACTION_EXTRA = {
    "status-04:plan-review": "plan_review",
    "status-07:code-review": "code_review",
}


def _patch_ignore_labels(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """Make ``issues.load_label_catalogue`` return a catalogue ignoring ``names``.

    Its workflow labels are the minimal ones plus the human-action labels
    ``status-04:plan-review`` and ``status-07:code-review``.
    """
    config = minimal_labels_config()
    config["workflow_labels"].extend(
        {
            "internal_id": internal_id,
            "name": name,
            "color": "aaaaaa",
            "description": name,
            "category": "human_action",
        }
        for name, internal_id in _HUMAN_ACTION_EXTRA.items()
    )
    config["ignore_labels"] = [
        {"name": name, "color": "cccccc", "description": name} for name in names
    ]
    monkeypatch.setattr(_CATALOGUE, lambda: catalogue_from_config(config))


def test_issue_your_turn_opens_no_session() -> None:
    """An issue handed back to its author (11q) opens no VS Code session."""
    assert is_status_eligible_for_session("status-11q:issue-your-turn") is False


@pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
def test_is_issue_eligible_false_for_ignore_label_or_open_native_blocker(
    extra_labels: list[str], fields: dict[str, Any], reason: str | None
) -> None:
    """An ignore label or an open native blocker makes the issue ineligible."""
    issue = make_issue_data(
        labels=["status-01:created", *extra_labels],
        assignees=["testuser"],
        **fields,
    )

    eligible = _is_issue_eligible(issue, load_label_catalogue(), "testuser")

    assert eligible is (reason is None)


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        pytest.param(["status-01:created"], True, id="one-human-action"),
        pytest.param(["status-02:awaiting-planning"], False, id="bot-pickup"),
        pytest.param(["bug"], False, id="no-status"),
        pytest.param(
            ["status-01:created", "status-04:plan-review"], False, id="two-human-action"
        ),
    ],
)
def test_is_issue_eligible_needs_exactly_one_human_action_label(
    labels: list[str], expected: bool
) -> None:
    """Only an issue with exactly one human_action label is eligible."""
    issue = make_issue_data(labels=labels, assignees=["testuser"])

    assert _is_issue_eligible(issue, load_label_catalogue(), "testuser") is expected


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        pytest.param("status-04:plan-review", True, id="requires-branch"),
        pytest.param("status-01:created", False, id="no-requires-branch"),
        pytest.param("status-03:planning", False, id="no-block"),
        pytest.param("status-99:unknown", False, id="unknown"),
    ],
)
def test_status_requires_linked_branch(status: str, expected: bool) -> None:
    """Reads ``requires_branch`` of the status's vscodeclaude block."""
    assert status_requires_linked_branch(status) is expected


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        pytest.param("status-07:code-review", True, id="commands"),
        pytest.param("status-10:pr-created", False, id="block-without-commands"),
        pytest.param("status-03:planning", False, id="no-block"),
        pytest.param("status-99:unknown", False, id="unknown"),
    ],
)
def test_is_status_eligible_for_session(status: str, expected: bool) -> None:
    """A status with vscodeclaude commands is session-eligible."""
    assert is_status_eligible_for_session(status) is expected


_AWAITING_BLOCKER = "status-01b:analysed-awaiting-blocker"


@pytest.mark.parametrize(
    ("extra_labels", "fields"),
    [
        pytest.param([], {"blocked_by_open": 1}, id="open-native-blocker"),
        pytest.param(["blocked"], {}, id="blocked-label"),
        pytest.param(["wait"], {}, id="wait-label"),
    ],
)
def test_analysed_awaiting_blocker_held_opens_no_session(
    extra_labels: list[str], fields: dict[str, Any]
) -> None:
    """A held 01b issue gets no session under the bundled config."""
    issue = make_issue_data(
        labels=[_AWAITING_BLOCKER, *extra_labels],
        assignees=["testuser"],
        **fields,
    )

    assert not _filter_eligible_vscodeclaude_issues([issue], "testuser")


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({}, id="no-blocker"),
        pytest.param({"blocked_by_open": 0, "blocked_by_total": 1}, id="closed"),
    ],
)
def test_analysed_awaiting_blocker_unheld_opens_session(
    fields: dict[str, Any],
) -> None:
    """Once nothing holds a 01b issue, it is eligible for a session."""
    issue = make_issue_data(
        labels=[_AWAITING_BLOCKER], assignees=["testuser"], **fields
    )

    eligible = _filter_eligible_vscodeclaude_issues([issue], "testuser")

    assert eligible == [issue]


def test_analysed_awaiting_blocker_session_command() -> None:
    """A 01b session starts the supervised re-analysis."""
    info = load_label_catalogue().statuses[_AWAITING_BLOCKER]

    assert info.commands == ("/issue_analyse_supervisor",)


class TestFilterEligibleVscodeclaudeIssues:
    """Test _filter_eligible_vscodeclaude_issues helper function."""

    def test_filter_eligible_issues_filters_correctly(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Filters pre-fetched issues by eligibility criteria."""
        # Pre-fetched issues list (simulating cache data)
        all_issues = [
            make_issue_data(
                title="Eligible issue",
                labels=["status-07:code-review"],
                assignees=["testuser"],
            ),
            make_issue_data(
                number=2,
                title="Wrong assignee",
                labels=["status-07:code-review"],
                assignees=["otheruser"],
            ),
            make_issue_data(
                number=3,
                title="Closed issue",
                state="closed",
                labels=["status-07:code-review"],
                assignees=["testuser"],
            ),
            make_issue_data(
                number=4,
                title="Has ignore label",
                labels=["status-07:code-review", "Overview"],
                assignees=["testuser"],
            ),
        ]

        _patch_ignore_labels(monkeypatch, "Overview")

        eligible = _filter_eligible_vscodeclaude_issues(all_issues, "testuser")

        # Should only have issue #1 (others filtered out)
        assert len(eligible) == 1
        assert eligible[0]["number"] == 1

    def test_filter_eligible_issues_ignore_label_matches_ignoring_case(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An issue labelled 'Blocked' is excluded when config has 'blocked'."""
        all_issues = [
            make_issue_data(
                labels=["status-07:code-review", "Blocked"],
                assignees=["testuser"],
            ),
            make_issue_data(
                number=2,
                labels=["status-07:code-review"],
                assignees=["testuser"],
            ),
        ]
        _patch_ignore_labels(monkeypatch, "blocked")

        eligible = _filter_eligible_vscodeclaude_issues(all_issues, "testuser")

        assert [issue["number"] for issue in eligible] == [2]

    def test_filter_eligible_issues_sorts_by_priority(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Issues are sorted by VSCODECLAUDE_PRIORITY."""
        all_issues = [
            make_issue_data(
                title="Created", labels=["status-01:created"], assignees=["user"]
            ),
            make_issue_data(
                number=2,
                title="Code review",
                labels=["status-07:code-review"],
                assignees=["user"],
            ),
        ]

        _patch_ignore_labels(monkeypatch)

        eligible = _filter_eligible_vscodeclaude_issues(all_issues, "user")

        # Code review comes before created in priority
        assert len(eligible) == 2
        assert eligible[0]["number"] == 2  # code-review first
        assert eligible[1]["number"] == 1  # created second
