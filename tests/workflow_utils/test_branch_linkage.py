"""Tests for is_branch_linked_to_issue."""

import logging
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import ClosingPRRef
from mcp_coder.workflow_utils.branch_linkage import is_branch_linked_to_issue

LOGGER_NAME = "mcp_coder.workflow_utils.branch_linkage"

B = "123-feature"


def _manager(return_value: object) -> MagicMock:
    manager = MagicMock()
    manager.get_linked_branch_and_closing_prs_or_none.return_value = return_value
    return manager


class TestIsBranchLinkedToIssue:
    """Tests for is_branch_linked_to_issue."""

    @pytest.mark.parametrize(
        ("lookup", "expected", "level", "text"),
        [
            pytest.param(
                ([B], []),
                True,
                logging.INFO,
                "linked branch",
                id="one-linked-is-branch",
            ),
            pytest.param(
                (["other"], []),
                False,
                logging.WARNING,
                "not linked",
                id="one-linked-other-no-pr",
            ),
            pytest.param(
                (["other"], [ClosingPRRef(42, B)]),
                True,
                logging.INFO,
                "#42",
                id="one-linked-other-branch-heads-pr",
            ),
            pytest.param(
                (["other", B], []),
                True,
                logging.INFO,
                "linked branch",
                id="many-linked-branch-among",
            ),
            pytest.param(
                (["a", "b"], [ClosingPRRef(42, B)]),
                True,
                logging.INFO,
                "#42",
                id="many-linked-branch-heads-pr",
            ),
            pytest.param(
                (["a", "b"], []),
                False,
                logging.WARNING,
                "Linked branches: ['a', 'b'], closing PRs: []",
                id="many-linked-no-match",
            ),
            pytest.param(
                ([], []),
                False,
                logging.WARNING,
                "not linked",
                id="none-linked-no-pr",
            ),
            pytest.param(
                ([], [ClosingPRRef(42, B)]),
                True,
                logging.INFO,
                "#42",
                id="none-linked-branch-heads-pr",
            ),
            pytest.param(
                ([], [ClosingPRRef(42, "other-branch")]),
                False,
                logging.WARNING,
                "not linked",
                id="none-linked-pr-other",
            ),
            pytest.param(
                None,
                None,
                logging.ERROR,
                "Could not determine linkage",
                id="lookup-failed",
            ),
        ],
    )
    def test_verdict(
        self,
        lookup: tuple[list[str], list[ClosingPRRef]] | None,
        expected: bool | None,
        level: int,
        text: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Each row of mcp-workspace#457's verdict table maps to the expected bool | None and log record."""
        manager = _manager(lookup)

        with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
            result = is_branch_linked_to_issue(manager, 123, B)

        assert result is expected
        assert any(
            r.levelno == level and text in r.getMessage() for r in caplog.records
        )
        manager.get_linked_branch_and_closing_prs_or_none.assert_called_once_with(123)
