"""Tests for rebase_and_push_or_reset: outcome line, level and reset."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import (
    WARN_REASONS,
    RebaseOutcome,
    RebaseReason,
    rebase_and_push_or_reset,
    rebase_outcome_line,
)

_MODULE = "mcp_coder.workflow_steps.rebase.git_only"
_HEAD = "abc1234def5678abc1234def5678abc1234def56"
_PREFIX = "Before PR creation: "
_SUFFIX = "; continuing without rebase"


@dataclass
class _Mocks:
    """The patched collaborators, attached to one parent for call order."""

    parent: MagicMock
    head: MagicMock
    attempt: MagicMock
    reset: MagicMock


@pytest.fixture(name="mocks")
def fixture_mocks() -> Iterator[_Mocks]:
    """Patch HEAD read, rebase attempt and reset; the reset succeeds."""
    parent = MagicMock()
    with (
        patch(f"{_MODULE}.get_latest_commit_sha", return_value=_HEAD) as head,
        patch(f"{_MODULE}.attempt_rebase_and_push") as attempt,
        patch(f"{_MODULE}._reset_hard", return_value=True) as reset,
    ):
        parent.attach_mock(head, "head")
        parent.attach_mock(attempt, "attempt")
        parent.attach_mock(reset, "reset")
        yield _Mocks(parent, head, attempt, reset)


def _records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == _MODULE]


def test_ok_outcome_logs_nothing_and_does_not_reset(
    mocks: _Mocks, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    outcome = RebaseOutcome("ok", "main", "abc1234")
    mocks.attempt.return_value = outcome

    with caplog.at_level(logging.DEBUG, logger=_MODULE):
        result = rebase_and_push_or_reset(tmp_path, "feature", _PREFIX)

    assert result is outcome
    assert not _records(caplog)
    mocks.reset.assert_not_called()


def test_push_failed_logs_then_resets_to_head_read_before(
    mocks: _Mocks, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    outcome = RebaseOutcome("push_failed", "main", "abc1234")
    mocks.attempt.return_value = outcome
    mocks.reset.side_effect = lambda *_: mocks.parent.logged(
        [r.getMessage() for r in _records(caplog)]
    )

    with caplog.at_level(logging.DEBUG, logger=_MODULE):
        result = rebase_and_push_or_reset(tmp_path, "feature", _PREFIX, suffix=_SUFFIX)

    assert result is outcome
    expected = rebase_outcome_line(outcome, "feature", _PREFIX) + _SUFFIX
    assert mocks.parent.mock_calls == [
        call.head(tmp_path),
        call.attempt(tmp_path),
        call.reset(tmp_path, _HEAD),
        call.logged([expected]),
    ]


def test_push_failed_without_head_does_not_reset(
    mocks: _Mocks, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    mocks.head.return_value = None
    mocks.attempt.return_value = RebaseOutcome("push_failed", "main")

    with caplog.at_level(logging.DEBUG, logger=_MODULE):
        rebase_and_push_or_reset(tmp_path, "feature", _PREFIX)

    assert len(_records(caplog)) == 1
    mocks.reset.assert_not_called()


@pytest.mark.parametrize("reason", ["conflict", "rebase_failed"])
def test_conflict_and_rebase_failed_log_at_output_without_reset(
    mocks: _Mocks,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    reason: RebaseReason,
) -> None:
    outcome = RebaseOutcome(reason, "main", "abc1234", ("a.py",))
    mocks.attempt.return_value = outcome

    with caplog.at_level(logging.DEBUG, logger=_MODULE):
        rebase_and_push_or_reset(tmp_path, "feature", _PREFIX, suffix=_SUFFIX)

    records = _records(caplog)
    assert [(r.levelno, r.getMessage()) for r in records] == [
        (OUTPUT, rebase_outcome_line(outcome, "feature", _PREFIX) + _SUFFIX)
    ]
    mocks.reset.assert_not_called()


@pytest.mark.parametrize("reason", sorted(WARN_REASONS))
@pytest.mark.parametrize(("warn", "level"), [(True, logging.WARNING), (False, OUTPUT)])
def test_warn_reason_level_follows_warn(
    mocks: _Mocks,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    reason: RebaseReason,
    warn: bool,
    level: int,
) -> None:
    outcome = RebaseOutcome(reason, "main")
    mocks.attempt.return_value = outcome

    with caplog.at_level(logging.DEBUG, logger=_MODULE):
        rebase_and_push_or_reset(tmp_path, "feature", "Auto-merge: ", warn=warn)

    assert [(r.levelno, r.getMessage()) for r in _records(caplog)] == [
        (level, rebase_outcome_line(outcome, "feature", "Auto-merge: "))
    ]


def test_message_without_branch_uses_placeholder(
    mocks: _Mocks, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    outcome = RebaseOutcome("branch_moved", "main")
    mocks.attempt.return_value = outcome

    with caplog.at_level(logging.DEBUG, logger=_MODULE):
        rebase_and_push_or_reset(tmp_path, None, _PREFIX, suffix=_SUFFIX)

    assert [r.getMessage() for r in _records(caplog)] == [
        rebase_outcome_line(outcome, None, _PREFIX) + _SUFFIX
    ]
