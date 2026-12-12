"""Step 6 — handoff failure tests (``_fail``).

``_fail`` renders the structured ``## ❌ <Lane> Failed`` comment; ``details``,
when given, replaces the reason's default Error sentence.
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflows.review import handoff
from mcp_coder.workflows.review.config import (
    REVIEW_IMPLEMENTATION,
    REVIEW_PLAN,
    ReviewConfig,
)
from mcp_coder.workflows.review.verdict import Verdict
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE

# --- _fail (details param) -------------------------------------------------


def _capture_fail_comment(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    reason: str = "general",
    config: ReviewConfig = REVIEW_PLAN,
    **kwargs: object,
) -> str:
    """Call ``_fail`` with ``handle_workflow_failure`` patched; return the body."""
    monkeypatch.delenv("BUILD_URL", raising=False)
    net = MagicMock(name="handle_workflow_failure")
    monkeypatch.setattr(handoff, "handle_workflow_failure", net)

    result = handoff._fail(
        config,
        tmp_path,
        reason,
        update_issue_labels=False,
        post_issue_comments=False,
        **kwargs,  # type: ignore[arg-type]
    )

    assert result == 1
    net.assert_called_once()
    comment_body = net.call_args.args[1]
    assert isinstance(comment_body, str)
    return comment_body


def test_fail_renders_structured_comment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """In-loop ``_fail`` renders the Failed heading and bold-label fields."""
    body = _capture_fail_comment(
        monkeypatch,
        tmp_path,
        "ci",
        REVIEW_IMPLEMENTATION,
        round_number=3,
        verdict=Verdict(decision="tasks", tasks=["x"]),
        elapsed=75.0,
    )

    assert body.splitlines() == [
        "## ❌ Implementation Review Failed",
        "**Category:** CI failed",
        "**Stage:** Implementation Review, round 3",
        "**Error:** CI is still red after the review",
        "**Branch:** feat @ abc1234",
        "**Verdict:** tasks",
        "**Elapsed:** 1m 15s",
    ]


def test_fail_details_replace_the_reason_sentence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``details`` given -> it is the Error; the reason sentence is not used."""
    body = _capture_fail_comment(
        monkeypatch, tmp_path, "tasks", round_number=2, details="open tasks remain"
    )

    lines = body.splitlines()
    assert lines[0] == "## ❌ Plan Review Failed"
    assert "**Error:** open tasks remain" in lines
    assert "**Category:** Open tasks" in lines


def test_fail_without_details_uses_the_reason_sentence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``details`` omitted (or ``None``) -> the reason's default sentence."""
    with_kw = _capture_fail_comment(monkeypatch, tmp_path, "timeout", details=None)
    without_kw = _capture_fail_comment(monkeypatch, tmp_path, "timeout")

    assert with_kw == without_kw
    assert "**Error:** An LLM call timed out" in with_kw.splitlines()


def test_fail_pre_loop_stage_is_the_lane_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``round_number=None`` (pre-loop gates) -> Stage carries no round."""
    body = _capture_fail_comment(monkeypatch, tmp_path, details="bad formatter")

    lines = body.splitlines()
    assert "**Stage:** Plan Review" in lines
    assert not any(line.startswith("**Verdict:**") for line in lines)
    assert not any(line.startswith("**Elapsed:**") for line in lines)


def test_fail_unknown_reason_falls_back_to_general(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An unknown reason key renders the ``general`` Category and sentence."""
    body = _capture_fail_comment(monkeypatch, tmp_path, "no-such-reason")

    lines = body.splitlines()
    assert "**Category:** General" in lines
    assert (
        "**Error:** The review stopped on an unrecoverable error; check the job log"
        in lines
    )


def test_fail_auth_reason_renders_auth_category(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``auth`` -> Category ``Auth``; the Error carries the login hint once."""
    body = _capture_fail_comment(
        monkeypatch, tmp_path, "auth", exc=LLMAuthError(AUTH_MESSAGE)
    )

    lines = body.splitlines()
    assert "**Category:** Auth" in lines
    error_line = next(line for line in lines if line.startswith("**Error:**"))
    assert error_line.count(AUTH_HINT) == 1
