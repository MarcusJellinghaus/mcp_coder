"""Tests for shared issue helpers."""

import logging
from typing import Any
from unittest.mock import Mock

import pytest

from mcp_coder.config.label_config import (
    LabelCatalogue,
    catalogue_from_config,
    load_label_catalogue,
)
from mcp_coder.mcp_workspace_github import (
    BranchLookup,
    BranchLookupError,
    GithubException,
    GitHubRateLimitError,
)
from mcp_coder.workflow_utils.issue_helpers import (
    BLOCKED_BY_DEPENDENCY,
    get_issue_status,
    has_open_blocker,
    ignore_reason,
    ignore_reasons,
    is_marked,
    lookup_branch,
    lookup_branch_status,
    swap_label,
)
from tests.github_factories import BLOCKER_CASES, make_issue_data
from tests.label_data import minimal_labels_config

ISSUE_HELPERS = "mcp_coder.workflow_utils.issue_helpers"


def _catalogue(*ignore_names: str) -> LabelCatalogue:
    """Return a minimal catalogue whose ignore labels are ``ignore_names``."""
    config = minimal_labels_config()
    config["ignore_labels"] = [
        {"name": name, "color": "cccccc", "description": name} for name in ignore_names
    ]
    return catalogue_from_config(config)


def test_make_issue_data_accepts_blocked_by_open() -> None:
    """The installed mcp-workspace declares IssueData.blocked_by_open."""
    issue = make_issue_data(blocked_by_open=0)
    assert issue.get("blocked_by_open") == 0


class TestBlockerHelpers:
    """Tests for has_open_blocker() and ignore_reason()."""

    @pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
    def test_ignore_reason(
        self, extra_labels: list[str], fields: dict[str, Any], reason: str | None
    ) -> None:
        issue = make_issue_data(labels=["status-01:created", *extra_labels], **fields)
        assert ignore_reason(issue, _catalogue("blocked")) == reason

    @pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
    def test_has_open_blocker(
        self, extra_labels: list[str], fields: dict[str, Any], reason: str | None
    ) -> None:
        del reason
        issue = make_issue_data(labels=["status-01:created", *extra_labels], **fields)
        expected = (fields.get("blocked_by_open") or 0) > 0
        assert has_open_blocker(issue) is expected

    @pytest.mark.parametrize(
        ("label", "ignore_labels"),
        [("Blocked", ["blocked"]), ("wait", ["Wait"])],
    )
    def test_ignore_reason_ignores_case(
        self, label: str, ignore_labels: list[str]
    ) -> None:
        issue = make_issue_data(labels=["status-01:created", label])
        assert ignore_reason(issue, _catalogue(*ignore_labels)) == label

    def test_ignore_reason_empty_labels_native_blocker(self) -> None:
        issue = make_issue_data(labels=["status-01:created"], blocked_by_open=1)
        assert ignore_reason(issue, _catalogue()) == BLOCKED_BY_DEPENDENCY

    def test_bundled_epic_label_holds_issue(self) -> None:
        """The bundled Epic ignore label holds an issue that carries it."""
        issue = make_issue_data(labels=["Epic"])
        assert ignore_reason(issue, load_label_catalogue()) == "Epic"


class TestIgnoreReasons:
    """Tests for ignore_reasons()."""

    def test_keeps_issue_order_and_spelling_blocker_last(self) -> None:
        reasons = ignore_reasons(
            ["Wait", "bug", "Overview"], True, _catalogue("overview", "wait")
        )
        assert reasons == ["Wait", "Overview", BLOCKED_BY_DEPENDENCY]

    def test_matches_case_insensitively(self) -> None:
        assert ignore_reasons(["bug", "Overview"], True, _catalogue("overview")) == [
            "Overview",
            "blocked by dependency",
        ]
        assert ignore_reasons(["overview"], False, _catalogue("OVERVIEW")) == [
            "overview"
        ]

    def test_empty_without_match_or_blocker(self) -> None:
        assert ignore_reasons(["bug"], False, _catalogue("overview")) == []
        assert ignore_reasons([], False, _catalogue()) == []

    def test_blocker_alone(self) -> None:
        assert ignore_reasons([], True, _catalogue()) == [BLOCKED_BY_DEPENDENCY]

    @pytest.mark.parametrize(
        "status",
        [
            "status-11:issue-analysis-bot",
            "status-11i:issue-analysing",
            "status-11a:issue-analysis-auto-bot",
            "status-11ai:issue-analysing-auto",
        ],
    )
    def test_analyse_statuses_exempt_from_blocker(self, status: str) -> None:
        assert ignore_reasons([status], True, _catalogue()) == []

    def test_your_turn_status_not_exempt(self) -> None:
        assert ignore_reasons(["status-11q:issue-your-turn"], True, _catalogue()) == [
            BLOCKED_BY_DEPENDENCY
        ]

    def test_ignore_label_still_counts_on_exempt_status(self) -> None:
        reasons = ignore_reasons(
            ["status-11:issue-analysis-bot", "Wait"], True, _catalogue("wait")
        )
        assert reasons == ["Wait"]

    def test_ignore_reason_none_for_blocked_analyse_issue(self) -> None:
        issue = make_issue_data(
            labels=["status-11:issue-analysis-bot"], blocked_by_open=1
        )
        assert ignore_reason(issue, _catalogue()) is None

    def test_accepts_generator_label_names(self) -> None:
        names = (name for name in ["status-11:issue-analysis-bot", "Wait"])
        assert ignore_reasons(names, True, _catalogue("wait")) == ["Wait"]
        blocked = (name for name in ["status-01:created", "Wait"])
        assert ignore_reasons(blocked, True, _catalogue("wait")) == [
            "Wait",
            BLOCKED_BY_DEPENDENCY,
        ]


class TestIssueStatus:
    """Test issue status extraction."""

    def test_get_issue_status_with_status_label(self) -> None:
        """Extracts status label from issue."""
        issue = make_issue_data(
            title="Test",
            labels=["bug", "status-07:code-review", "priority-high"],
            url="",
        )
        assert get_issue_status(issue) == "status-07:code-review"

    def test_get_issue_status_no_status_label(self) -> None:
        """Returns empty string if no status label."""
        issue = make_issue_data(
            title="Test",
            labels=["bug", "priority-high"],
            url="",
        )
        assert get_issue_status(issue) == ""


class TestSwapLabel:
    """Test the label swap on issue data."""

    @pytest.mark.parametrize(
        "labels,expected",
        [
            (["old", "bug"], ["bug", "new"]),
            (["old", "new", "bug"], ["new", "bug"]),
            (["bug"], ["bug", "new"]),
        ],
        ids=["old-replaced", "new-already-present", "old-absent"],
    )
    def test_swap_label(self, labels: list[str], expected: list[str]) -> None:
        """Removes the old label and holds the new one once."""
        issue = make_issue_data(labels=labels)
        assert swap_label(issue, "old", "new")["labels"] == expected

    def test_input_not_mutated(self) -> None:
        """Neither the input dict nor its labels list changes."""
        labels = ["old", "bug"]
        issue = make_issue_data(labels=labels)
        swapped = swap_label(issue, "old", "new")
        assert swapped is not issue
        assert issue["labels"] is labels
        assert labels == ["old", "bug"]


class TestIsMarked:
    """Test the first-line ❌ marker rule."""

    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            ("", False),
            ("## ❌ Implementation Failed\ndetails", True),
            ("❌ handoff", True),
            ("Implementation Failed\n❌ details", False),
            ("\n## ❌ Implementation Failed", False),
            ("plain comment", False),
        ],
    )
    def test_is_marked(self, body: str, expected: bool) -> None:
        """Marker counts only when it appears on the first line."""
        assert is_marked(body) is expected


class TestLookupBranch:
    """Tests for lookup_branch()."""

    def test_found_returns_branch(self) -> None:
        cache = Mock()
        cache.lookup.return_value = BranchLookup("found", "12-fix")

        assert lookup_branch(cache, make_issue_data(number=12)) == "12-fix"

    @pytest.mark.parametrize(
        "result", [BranchLookup("not_found"), BranchLookup("ambiguous")]
    )
    def test_not_found_or_ambiguous_returns_none(self, result: BranchLookup) -> None:
        cache = Mock()
        cache.lookup.return_value = result

        assert lookup_branch(cache, make_issue_data(number=12)) is None

    @pytest.mark.parametrize(
        "exc",
        [
            BranchLookupError("graphql incomplete"),
            ValueError("bad"),
            GithubException(500, {"message": "server error"}),
        ],
    )
    def test_lookup_errors_return_none_with_warning(
        self, exc: Exception, caplog: pytest.LogCaptureFixture
    ) -> None:
        cache = Mock()
        cache.lookup.side_effect = exc

        with caplog.at_level(logging.WARNING, logger=ISSUE_HELPERS):
            assert lookup_branch(cache, make_issue_data(number=12)) is None

        assert any(
            r.levelno == logging.WARNING and "#12" in r.getMessage()
            for r in caplog.records
        )

    def test_rate_limit_propagates(self) -> None:
        cache = Mock()
        cache.lookup.side_effect = GitHubRateLimitError("limited")

        with pytest.raises(GitHubRateLimitError):
            lookup_branch(cache, make_issue_data(number=12))


class TestLookupBranchStatus:
    """Tests for lookup_branch_status()."""

    @pytest.mark.parametrize(
        "result",
        [
            BranchLookup("found", "12-fix"),
            BranchLookup("not_found"),
            BranchLookup("ambiguous"),
        ],
    )
    def test_returns_lookup_unchanged(self, result: BranchLookup) -> None:
        cache = Mock()
        cache.lookup.return_value = result

        assert lookup_branch_status(cache, make_issue_data(number=12)) == result

    @pytest.mark.parametrize(
        "exc",
        [
            BranchLookupError("graphql incomplete"),
            ValueError("bad"),
            GithubException(500, {"message": "server error"}),
        ],
    )
    def test_lookup_errors_return_none_with_warning(
        self, exc: Exception, caplog: pytest.LogCaptureFixture
    ) -> None:
        cache = Mock()
        cache.lookup.side_effect = exc

        with caplog.at_level(logging.DEBUG, logger=ISSUE_HELPERS):
            assert lookup_branch_status(cache, make_issue_data(number=12)) is None

        records = [r for r in caplog.records if r.name == ISSUE_HELPERS]
        assert len(records) == 1
        assert records[0].levelno == logging.WARNING
        assert "#12" in records[0].getMessage()

    def test_log_level_debug(self, caplog: pytest.LogCaptureFixture) -> None:
        cache = Mock()
        cache.lookup.side_effect = BranchLookupError("graphql incomplete")

        with caplog.at_level(logging.DEBUG, logger=ISSUE_HELPERS):
            assert (
                lookup_branch_status(
                    cache, make_issue_data(number=12), log_level=logging.DEBUG
                )
                is None
            )

        records = [r for r in caplog.records if r.name == ISSUE_HELPERS]
        assert len(records) == 1
        assert records[0].levelno == logging.DEBUG
        assert "#12" in records[0].getMessage()
        assert not any(r.levelno == logging.WARNING for r in caplog.records)

    @pytest.mark.parametrize(
        "exc", [GitHubRateLimitError("limited"), ConnectionError("down")]
    )
    def test_other_errors_propagate(self, exc: Exception) -> None:
        cache = Mock()
        cache.lookup.side_effect = exc

        with pytest.raises(type(exc)):
            lookup_branch_status(cache, make_issue_data(number=12))
