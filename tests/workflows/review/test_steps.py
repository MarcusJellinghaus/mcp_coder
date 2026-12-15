"""Tests for the review step wrappers that only abort.

Each helper is patched where ``steps.py`` imports it; the abort is asserted
with ``pytest.raises(WorkflowAbort)``. The success paths through the whole
script are covered by the ``run_review_workflow`` tests.
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.review import reviewer, steps
from mcp_coder.workflows.review.config import REVIEW_IMPLEMENTATION
from mcp_coder.workflows.review.core import RoundState
from mcp_coder.workflows.review.definition import review_definition
from mcp_coder.workflows.review.handoff import round_log_message
from mcp_coder.workflows.review.verdict import Verdict

_CONFIG = REVIEW_IMPLEMENTATION
_LANE = _CONFIG.display_name


def _run(tmp_path: Path) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=7,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=review_definition(_CONFIG),
    )


def _fields(abort: WorkflowAbort) -> dict[str, str | None]:
    return dict(abort.fields)


class TestRequireFormatterConfig:
    """Formatter pre-flight: an unresolvable formatter aborts ``general``."""

    def test_error_aborts_general(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        check = MagicMock(return_value="No formatter declared: X")
        monkeypatch.setattr(steps, "check_formatter_config", check)

        with pytest.raises(WorkflowAbort) as info:
            steps.require_formatter_config(_run(tmp_path))

        check.assert_called_once_with(tmp_path, warn_legacy_key=True)
        assert info.value.reason == "general"
        fields = _fields(info.value)
        assert fields["Error"] == "No formatter declared: X"
        assert fields["Stage"] == _LANE

    def test_no_error_returns_none(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(
            steps, "check_formatter_config", MagicMock(return_value=None)
        )

        steps.require_formatter_config(_run(tmp_path))


class TestRequireNoOpenTasks:
    """Gate 1: open tracker tasks abort ``tasks``."""

    def test_open_tasks_abort_tasks(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        gate = MagicMock(return_value=("tasks", "2 open task(s)"))
        monkeypatch.setattr(steps, "check_open_tasks_gate", gate)

        with pytest.raises(WorkflowAbort) as info:
            steps.require_no_open_tasks(_run(tmp_path))

        gate.assert_called_once_with(_CONFIG, tmp_path)
        assert info.value.reason == "tasks"
        assert _fields(info.value)["Error"] == "2 open task(s)"

    def test_clean_gate_returns_none(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(
            steps, "check_open_tasks_gate", MagicMock(return_value=(None, None))
        )

        steps.require_no_open_tasks(_run(tmp_path))


class TestAbortRound:
    """``abort_round``: log the round, flush the whole tree, then raise."""

    @pytest.fixture
    def helpers(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> MagicMock:
        """Patch the round-log write and flush; record their call order."""
        parent = MagicMock()
        parent.write_round_log.return_value = tmp_path / "log.md"
        monkeypatch.setattr(steps, "write_round_log", parent.write_round_log)
        monkeypatch.setattr(steps, "_flush_round_log", parent._flush_round_log)
        return parent

    def test_logs_flushes_and_raises(self, helpers: MagicMock, tmp_path: Path) -> None:
        state = RoundState(
            run_number=2,
            base_branch="main",
            last_verdict=Verdict(decision="tasks", tasks=["t"]),
        )
        verdict = Verdict(decision="tasks", tasks=["t"])

        with pytest.raises(WorkflowAbort) as info:
            steps.abort_round(
                _run(tmp_path),
                state,
                3,
                "the report",
                verdict,
                reason="push-failed",
            )

        assert [c[0] for c in helpers.mock_calls] == [
            "write_round_log",
            "_flush_round_log",
        ]
        log_call = helpers.write_round_log.call_args
        assert log_call.args == (tmp_path, _CONFIG, 2, 3)
        assert log_call.kwargs["findings"] == "the report"
        assert log_call.kwargs["changes"] == "push-failed"
        assert log_call.kwargs["escalate_reason"] == "push-failed"
        helpers._flush_round_log.assert_called_once_with(
            tmp_path, round_log_message(_CONFIG, 2, 3)
        )
        assert info.value.reason == "push-failed"
        fields = _fields(info.value)
        assert fields["Stage"] == f"{_LANE}, round 3"
        assert fields["Verdict"] == "tasks"

    def test_log_reason_overrides_the_logged_reason(
        self, helpers: MagicMock, tmp_path: Path
    ) -> None:
        state = RoundState(run_number=1, base_branch=None)
        verdict = Verdict(decision="tasks", tasks=["t"])

        with pytest.raises(WorkflowAbort) as info:
            steps.abort_round(
                _run(tmp_path),
                state,
                1,
                "r",
                verdict,
                reason="general",
                log_reason="no-reviewer-session",
                details="Reviewer returned no session id",
            )

        log_kwargs = helpers.write_round_log.call_args.kwargs
        assert log_kwargs["changes"] == "no-reviewer-session"
        assert log_kwargs["escalate_reason"] == "no-reviewer-session"
        assert info.value.reason == "general"
        fields = _fields(info.value)
        assert fields["Error"] == "Reviewer returned no session id"
        assert fields["Verdict"] is None


class TestNoopNote:
    """``noop_note``: the note text comes from the reviewer helper."""

    def test_builds_note_from_verdict_tasks_and_outcomes(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        helper = MagicMock(return_value="the note")
        monkeypatch.setattr(reviewer, "noop_note", helper)
        verdict = Verdict(decision="tasks", tasks=["t1", "t2"])

        note = steps.noop_note(_run(tmp_path), verdict, ["not applied: x"])

        assert note == "the note"
        helper.assert_called_once_with(["t1", "t2"], ["not applied: x"])


class TestFailOpenCiFinding:
    """Rounds cap with an open CI finding: land the pending log, abort ``ci``."""

    def test_flushes_pending_log_with_push_then_aborts(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        flush = MagicMock()
        monkeypatch.setattr(steps, "_flush_round_log", flush)
        log = tmp_path / "log.md"
        state = RoundState(
            run_number=1,
            base_branch="main",
            pending_ci_note=steps.CI_NOTE,
            pending_log=(log, 5),
            last_verdict=Verdict(decision="tasks", tasks=["t"]),
        )

        with pytest.raises(WorkflowAbort) as info:
            steps.fail_open_ci_finding(_run(tmp_path), state)

        flush.assert_called_once_with(
            tmp_path, round_log_message(_CONFIG, 1, 5), only=log, push=True
        )
        assert info.value.reason == "ci"
        fields = _fields(info.value)
        assert fields["Stage"] == f"{_LANE}, round {steps.REVIEW_MAX_ROUNDS}"
        assert fields["Verdict"] == "tasks"

    def test_without_pending_log_no_flush(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        flush = MagicMock()
        monkeypatch.setattr(steps, "_flush_round_log", flush)
        state = RoundState(run_number=1, base_branch=None, pending_ci_note="x")

        with pytest.raises(WorkflowAbort) as info:
            steps.fail_open_ci_finding(_run(tmp_path), state)

        flush.assert_not_called()
        assert info.value.reason == "ci"
        assert _fields(info.value)["Stage"] == f"{_LANE}, round 5"
