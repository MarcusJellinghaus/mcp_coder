"""Test factory for IssueData.

One place that builds issue dicts for tests, so upstream field additions
need no test changes: the base dict comes from create_empty_issue_data().
"""

from typing import Any, cast

import pytest

from mcp_coder.mcp_workspace_github import IssueData, create_empty_issue_data
from mcp_coder.workflow_utils.issue_helpers import BLOCKED_BY_DEPENDENCY

# Each tuple: (extra_labels, fields, reason). Sites add extra_labels to their own
# base labels, pass fields as make_issue_data overrides and configure "blocked" as
# an ignore label; reason is what ignore_reason returns (None = not ignored).
BLOCKER_CASES = [
    pytest.param(["blocked"], {}, "blocked", id="label-only"),
    pytest.param([], {"blocked_by_open": 2}, BLOCKED_BY_DEPENDENCY, id="native-only"),
    pytest.param(["blocked"], {"blocked_by_open": 1}, "blocked", id="both"),
    pytest.param([], {"blocked_by_open": 0, "blocked_by_total": 1}, None, id="neither"),
    pytest.param([], {}, None, id="field-missing"),
    pytest.param([], {"blocked_by_open": None}, None, id="none"),
    pytest.param([], {"blocked_by_open": 0}, None, id="zero"),
]


def make_issue_data(**overrides: Any) -> IssueData:
    """Build a full IssueData for tests; overrides replace defaults."""
    unknown = overrides.keys() - IssueData.__annotations__.keys()
    if unknown:
        raise TypeError(f"Unknown IssueData keys: {sorted(unknown)}")
    merged: dict[str, Any] = {
        **create_empty_issue_data(),
        "number": 1,
        "state": "open",
        **overrides,
    }
    if "title" not in overrides:
        merged["title"] = f"Issue {merged['number']}"
    if "url" not in overrides:
        merged["url"] = f"https://github.com/owner/repo/issues/{merged['number']}"
    return cast(IssueData, merged)
