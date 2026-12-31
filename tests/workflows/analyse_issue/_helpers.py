"""Issue data shared by the tests of the analyse-issue steps."""

from typing import Any, cast

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.mcp_workspace_github import IssueData

ISSUE_NUMBER = 42
FULL_NAME = "Owner/Repo"
SECRET = "SECRET-BODY-TEXT"

LABELS = load_label_catalogue()


def _name(label_id: str) -> str:
    return LABELS.by_id(label_id).name


def _issue(**overrides: Any) -> IssueData:
    data: dict[str, Any] = {
        "number": ISSUE_NUMBER,
        "title": "Issue title",
        "body": f"Body {SECRET}",
        "state": "open",
        "labels": [_name("created")],
        "assignees": [],
        "user": "alice",
        "created_at": None,
        "updated_at": None,
        "url": f"https://github.com/{FULL_NAME}/issues/{ISSUE_NUMBER}",
        "locked": False,
        "author_association": "OWNER",
    }
    data.update(overrides)
    return cast(IssueData, data)
