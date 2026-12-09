"""Plan-lane payloads and helpers shared by the ``test_core*`` review tests.

The helpers drive :func:`run_review_workflow` against ``REVIEW_PLAN``. They differ
from the implementation-lane helpers of the same name in ``conftest.py``
(``_resp``/``_reviewer`` signatures, ``_run`` config), so a test module imports
its helpers from one of the two, never both.
"""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

from mcp_coder.workflows.review import core
from mcp_coder.workflows.review.config import REVIEW_PLAN

# --- verdict payloads -------------------------------------------------------

_DISMISS = '```json\n{"decision": "dismiss"}\n```'
_TASKS = '```json\n{"decision": "tasks", "tasks": ["Fix the bug at foo.py:1"]}\n```'
_ESCALATE = '```json\n{"decision": "escalate", "escalate_reason": "needs a human"}\n```'
_GARBAGE = "no verdict here, just prose"

_REPORT = "foo.py:1 — high — something is wrong"
_REPORT_LOW = "foo.py:1 — low — a minor nit"
_REPORT_NO_SEVERITY = "general prose about the code with no finding lines"


def _resp(text: str, session_id: str | None = "sup-1") -> dict[str, Any]:
    """Build a minimal LLMResponseDict-shaped mock response."""
    return {
        "text": text,
        "session_id": session_id,
        "version": "1.0",
        "timestamp": "2026-01-01T00:00:00",
        "provider": "claude",
        "raw_response": {},
    }


def _reviewer(text: str = _REPORT, session_id: str | None = "rev-1") -> dict[str, Any]:
    """Reviewer response (distinct session id from the supervisor)."""
    return _resp(text, session_id=session_id)


def _run(project_dir: Path, **kwargs: Any) -> int:
    """Invoke the workflow with label updates on unless overridden."""
    params: dict[str, Any] = {
        "config": REVIEW_PLAN,
        "project_dir": project_dir,
        "provider": "claude",
        "update_issue_labels": True,
        "post_issue_comments": True,
    }
    params.update(kwargs)
    return core.run_review_workflow(**params)


def _label_transition(mock: MagicMock) -> tuple[str, str]:
    """Return the (from_label_id, to_label_id) of the last final-label call."""
    _, from_id, to_id = mock.call_args.args
    return from_id, to_id
