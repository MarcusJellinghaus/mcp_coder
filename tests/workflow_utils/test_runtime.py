"""Tests for the workflow runtime (``RunContext``, ``log_step``, ``run_workflow*``)."""

import logging
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils import failure_handling
from mcp_coder.workflow_utils.failure_handling import CommentField, WorkflowAbort
from mcp_coder.workflow_utils.runtime import (
    CommentParts,
    RunContext,
    WorkflowDefinition,
    log_step,
    run_workflow,
    run_workflow_result,
)

PROJECT_DIR = Path("/fake/project")
RUNTIME = "mcp_coder.workflow_utils.runtime"
FAILURE_HANDLING = "mcp_coder.workflow_utils.failure_handling"


def _end_line(result: object, elapsed: float) -> str:
    return f"END result={result} elapsed={elapsed}"


def _definition(**overrides: Any) -> WorkflowDefinition:
    values: dict[str, Any] = {
        "display_name": "Test",
        "busy_label_id": "busy",
        "failure_labels": {"general": "g_failed", "prereq": "g_prereq"},
        "step_texts": {"k": "Step 1: {name}", "plain": "Step 2: done"},
        "success_label_id": lambda _project_dir: "g_done",
        "end_line": _end_line,
    }
    values.update(overrides)
    return WorkflowDefinition(**values)


def _run(definition: WorkflowDefinition | None = None, **overrides: Any) -> RunContext:
    values: dict[str, Any] = {
        "project_dir": PROJECT_DIR,
        "issue_number": 7,
        "provider": "claude",
        "mcp_config": None,
        "settings_file": None,
        "update_issue_labels": True,
        "post_issue_comments": True,
        "start_time": 1000.0,
        "definition": definition or _definition(),
    }
    values.update(overrides)
    return RunContext(**values)


def _output_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


@pytest.fixture(autouse=True)
def _stub_branch_head() -> Iterator[None]:
    """Keep the comment builder away from real git."""
    with patch(f"{FAILURE_HANDLING}._branch_head", return_value=("feat", "abc1234")):
        yield


@pytest.fixture(autouse=True)
def _stub_time() -> Iterator[MagicMock]:
    """Fix the runtime clock: 605 s after the run's start time."""
    with patch(f"{RUNTIME}.time") as mock_time:
        mock_time.time.return_value = 1605.0
        yield mock_time


@pytest.fixture
def mock_handle() -> Iterator[MagicMock]:
    """Replace the shared failure handler."""
    with patch(f"{FAILURE_HANDLING}.handle_workflow_failure") as mock:
        yield mock


@pytest.fixture
def mock_label() -> Iterator[MagicMock]:
    """Replace the final-label call; succeeds by default."""
    with patch(f"{RUNTIME}.apply_final_label", return_value=0) as mock:
        yield mock


def _raising(exc: BaseException) -> Callable[[RunContext], object]:
    def script(_run_context: RunContext) -> object:
        raise exc

    return script


class TestLogStep:
    """``log_step`` logs a formatted step text at OUTPUT."""

    def test_logs_formatted_text(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(OUTPUT, logger=RUNTIME):
            log_step(_definition(), "k", name="value")

        assert _output_messages(caplog) == ["Step 1: value"]

    def test_text_without_fields(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(OUTPUT, logger=RUNTIME):
            log_step(_definition(), "plain")

        assert _output_messages(caplog) == ["Step 2: done"]

    @pytest.mark.parametrize("value", ["{x}", "%s", "100% {name}"])
    def test_value_logged_literally(
        self, value: str, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(OUTPUT, logger=RUNTIME):
            log_step(_definition(), "k", name=value)

        assert _output_messages(caplog) == [f"Step 1: {value}"]


class TestSuccess:
    """A script that returns ends with the success label and the end line."""

    def test_label_end_line_and_rc(
        self,
        mock_label: MagicMock,
        mock_handle: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        rule = MagicMock(return_value="done_label")
        run = _run(_definition(success_label_id=rule))

        with caplog.at_level(OUTPUT, logger=RUNTIME):
            rc = run_workflow(run, lambda _r: None)

        assert rc == 0
        rule.assert_called_once_with(PROJECT_DIR)
        mock_label.assert_called_once_with(PROJECT_DIR, "busy", "done_label", 7)
        assert _output_messages(caplog) == ["END result=None elapsed=605.0"]
        mock_handle.assert_not_called()

    def test_script_receives_run_and_result_reaches_end_line(
        self, mock_label: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        run = _run()
        seen: list[RunContext] = []

        def script(run_context: RunContext) -> str:
            seen.append(run_context)
            return "R"

        with caplog.at_level(OUTPUT, logger=RUNTIME):
            rc = run_workflow(run, script)

        assert rc == 0
        assert seen == [run]
        assert _output_messages(caplog) == ["END result=R elapsed=605.0"]

    def test_no_issue_number_passes_three_args(self, mock_label: MagicMock) -> None:
        rc = run_workflow(_run(issue_number=None), lambda _r: None)

        assert rc == 0
        mock_label.assert_called_once_with(PROJECT_DIR, "busy", "g_done")

    @pytest.mark.parametrize(
        "run",
        [
            _run(update_issue_labels=False),
            _run(_definition(success_label_id=None)),
        ],
        ids=["labels_off", "no_rule"],
    )
    def test_no_label_call(
        self,
        run: RunContext,
        mock_label: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with caplog.at_level(OUTPUT, logger=RUNTIME):
            rc = run_workflow(run, lambda _r: None)

        assert rc == 0
        mock_label.assert_not_called()
        assert _output_messages(caplog) == ["END result=None elapsed=605.0"]

    def test_failed_label_returns_rc_without_end_line(
        self,
        mock_label: MagicMock,
        mock_handle: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        mock_label.return_value = 1

        with caplog.at_level(OUTPUT, logger=RUNTIME):
            rc = run_workflow(_run(), lambda _r: None)

        assert rc == 1
        assert not _output_messages(caplog)
        mock_handle.assert_not_called()

    def test_no_end_line(
        self, mock_label: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(OUTPUT, logger=RUNTIME):
            rc = run_workflow(_run(_definition(end_line=None)), lambda _r: None)

        assert rc == 0
        assert not _output_messages(caplog)

    def test_start_time_unchanged(self, mock_label: MagicMock) -> None:
        run = _run()

        run_workflow(run, lambda _r: None)

        assert run.start_time == 1000.0


class TestIntReturn:
    """An ``int`` return is the exit code; any other value is success."""

    @pytest.mark.parametrize("value", [0, 1, 3])
    def test_int_is_exit_code(
        self,
        value: int,
        mock_label: MagicMock,
        mock_handle: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with caplog.at_level(OUTPUT, logger=RUNTIME):
            rc = run_workflow(_run(), lambda _r: value)

        assert rc == value
        mock_label.assert_not_called()
        assert not _output_messages(caplog)
        mock_handle.assert_not_called()

    @pytest.mark.parametrize(
        "value", [True, False, object()], ids=["true", "false", "result_object"]
    )
    def test_non_int_is_success(
        self,
        value: object,
        mock_label: MagicMock,
        mock_handle: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with caplog.at_level(OUTPUT, logger=RUNTIME):
            rc = run_workflow(_run(), lambda _r: value)

        assert rc == 0
        mock_label.assert_called_once()
        messages = _output_messages(caplog)
        assert len(messages) == 1
        assert messages[0].startswith("END result=")
        mock_handle.assert_not_called()


class TestAbort:
    """A ``WorkflowAbort`` is reported as a "Failed" comment and label."""

    def test_reported_as_failed(
        self,
        mock_label: MagicMock,
        mock_handle: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        script = _raising(WorkflowAbort("prereq", "Stage X", "msg"))

        with caplog.at_level(OUTPUT, logger=RUNTIME):
            rc = run_workflow(_run(), script)

        assert rc == 1
        mock_handle.assert_called_once()
        failure, comment = mock_handle.call_args.args[:2]
        assert mock_handle.call_args.args[2] == PROJECT_DIR
        assert failure.category == "g_prereq"
        assert failure.stage == "Stage X"
        assert failure.message == "msg"
        assert failure.elapsed_time == 605.0
        assert comment.startswith("## ❌ Test Failed\n")
        assert "**Stage:** Stage X" in comment
        assert "**Error:** msg" in comment
        assert "**Branch:** feat @ abc1234" in comment
        assert "**Elapsed:** 10m 5s" in comment
        assert mock_handle.call_args.kwargs == {
            "from_label_id": "busy",
            "update_issue_labels": True,
            "post_issue_comments": True,
            "issue_number": 7,
        }
        mock_label.assert_not_called()
        assert not _output_messages(caplog)

    def test_flags_and_issue_number_passed_through(
        self, mock_handle: MagicMock
    ) -> None:
        run = _run(
            update_issue_labels=False, post_issue_comments=False, issue_number=None
        )

        run_workflow(run, _raising(WorkflowAbort("prereq", "S", "m")))

        assert mock_handle.call_args.kwargs == {
            "from_label_id": "busy",
            "update_issue_labels": False,
            "post_issue_comments": False,
            "issue_number": None,
        }

    def test_unknown_reason_maps_to_general(self, mock_handle: MagicMock) -> None:
        rc = run_workflow(_run(), _raising(WorkflowAbort("auth", "S", "m")))

        assert rc == 1
        assert mock_handle.call_args.args[0].category == "g_failed"

    def test_failed_parts_in_comment(self, mock_handle: MagicMock) -> None:
        parts: CommentParts = ([("Reason", "because")], "Extra section")
        failed_parts = MagicMock(return_value=parts)
        run = _run(_definition(failed_parts=failed_parts))

        run_workflow(run, _raising(WorkflowAbort("prereq", "S", "m")))

        failed_parts.assert_called_once_with(run, "prereq")
        comment = mock_handle.call_args.args[1]
        assert "**Reason:** because" in comment
        assert comment.endswith("\n\nExtra section")

    @pytest.mark.parametrize("next_step", ["Fix the config, then rerun", None])
    def test_next_step_in_comment_and_banner(
        self, next_step: str | None, caplog: pytest.LogCaptureFixture
    ) -> None:
        run = _run(update_issue_labels=False, post_issue_comments=False)
        abort = WorkflowAbort("prereq", "S", "m", next_step=next_step)

        with (
            patch(
                f"{FAILURE_HANDLING}.handle_workflow_failure",
                wraps=failure_handling.handle_workflow_failure,
            ) as spy,
            caplog.at_level(logging.ERROR, logger=FAILURE_HANDLING),
        ):
            rc = run_workflow(run, _raising(abort))

        assert rc == 1
        comment = spy.call_args.args[1]
        banner = [
            r.getMessage()
            for r in caplog.records
            if r.name == FAILURE_HANDLING and r.levelno == logging.ERROR
        ]
        expected_banner = [
            "=" * 60,
            "WORKFLOW FAILED",
            "Category: g_prereq",
            "Stage: S",
            "Error: m",
            "=" * 60,
        ]
        if next_step is None:
            assert "Next step" not in comment
            assert banner == expected_banner
        else:
            assert f"**Next step:** {next_step}" in comment
            expected_banner.insert(5, f"Next step: {next_step}")
            assert banner == expected_banner

    @pytest.mark.parametrize(
        ("parts", "abort_fields", "expected"),
        [
            ([("Stage", "P")], (), {"Stage": "P", "Error": "m"}),
            ([("Stage", "P")], (("Stage", "A"),), {"Stage": "A"}),
            ([("Error", None)], (), {"Error": None, "Stage": "S"}),
            ([("Stage", "P")], (("Stage", None),), {"Stage": None}),
            ([], (("Next step", "X"),), {"Next step": "X"}),
        ],
        ids=[
            "failed_parts_beats_base",
            "abort_fields_beat_both",
            "none_in_failed_parts_removes",
            "none_in_abort_fields_removes",
            "comment_only_next_step",
        ],
    )
    def test_merge_layers(
        self,
        parts: list[CommentField],
        abort_fields: tuple[CommentField, ...],
        expected: dict[str, str | None],
        mock_handle: MagicMock,
    ) -> None:
        failed_parts = MagicMock(return_value=(parts, None))
        run = _run(_definition(failed_parts=failed_parts))
        abort = WorkflowAbort("prereq", "S", "m", fields=abort_fields)

        run_workflow(run, _raising(abort))

        failure, comment = mock_handle.call_args.args[:2]
        for label, value in expected.items():
            if value is None:
                assert f"**{label}:**" not in comment
            else:
                assert comment.count(f"**{label}:**") == 1
                assert f"**{label}:** {value}" in comment
        assert failure.stage == "S"
        assert failure.message == "m"
        assert failure.next_step is None

    def test_no_fields_gives_todays_field_list(self, mock_handle: MagicMock) -> None:
        with patch(
            f"{FAILURE_HANDLING}.build_failure_comment",
            wraps=failure_handling.build_failure_comment,
        ) as spy:
            run_workflow(_run(), _raising(WorkflowAbort("prereq", "S", "m")))

        assert spy.call_args.kwargs["fields"] == [
            ("Stage", "S"),
            ("Error", "m"),
            ("Next step", None),
        ]


class TestCrash:
    """Any other exception takes the ``run_guarded`` crash net."""

    def test_crash_comment(self, mock_handle: MagicMock) -> None:
        rc = run_workflow(_run(), _raising(RuntimeError("boom")))

        assert rc == 1
        mock_handle.assert_called_once()
        failure, comment = mock_handle.call_args.args[:2]
        assert failure.category == "g_failed"
        assert comment.startswith("## ❌ Test Crashed")

    def test_crashed_parts_included(self, mock_handle: MagicMock) -> None:
        parts: CommentParts = ([("Progress", "2/3")], "Crash section")
        crashed_parts = MagicMock(return_value=parts)
        run = _run(_definition(crashed_parts=crashed_parts))

        rc = run_workflow(run, _raising(RuntimeError("boom")))

        assert rc == 1
        crashed_parts.assert_called_once_with(run)
        comment = mock_handle.call_args.args[1]
        assert "**Progress:** 2/3" in comment
        assert comment.endswith("\n\nCrash section")

    def test_system_exit_reraised(self, mock_handle: MagicMock) -> None:
        with pytest.raises(SystemExit):
            run_workflow(_run(), _raising(SystemExit(1)))

        mock_handle.assert_called_once()

    def test_crash_label_id_used_for_crash(self, mock_handle: MagicMock) -> None:
        run = _run(_definition(crash_label_id="c_crash"))

        rc = run_workflow(run, _raising(RuntimeError("boom")))

        assert rc == 1
        assert mock_handle.call_args.args[0].category == "c_crash"

    def test_crash_label_id_defaults_to_general(self, mock_handle: MagicMock) -> None:
        assert _definition().crash_label_id is None

        run_workflow(_run(), _raising(RuntimeError("boom")))

        assert mock_handle.call_args.args[0].category == "g_failed"

    @pytest.mark.parametrize(
        ("reason", "category"),
        [("prereq", "g_prereq"), ("auth", "g_failed")],
        ids=["mapped_reason", "unknown_reason"],
    )
    def test_abort_ignores_crash_label_id(
        self, reason: str, category: str, mock_handle: MagicMock
    ) -> None:
        run = _run(_definition(crash_label_id="c_crash"))

        run_workflow(run, _raising(WorkflowAbort(reason, "S", "m")))

        assert mock_handle.call_args.args[0].category == category


class TestAbortReportGuard:
    """``abort_report_guard`` decides whether an abort is reported."""

    def test_guard_false_only_logs(
        self, mock_handle: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        guard = MagicMock(return_value=False)
        run = _run(_definition(abort_report_guard=guard))

        with caplog.at_level(logging.ERROR, logger=RUNTIME):
            rc = run_workflow(run, _raising(WorkflowAbort("prereq", "Stage X", "m")))

        assert rc == 1
        guard.assert_called_once_with(run)
        mock_handle.assert_not_called()
        messages = [r.getMessage() for r in caplog.records if r.name == RUNTIME]
        assert any("Stage X" in m and "#7" in m for m in messages)

    def test_guard_true_reports(self, mock_handle: MagicMock) -> None:
        guard = MagicMock(return_value=True)
        run = _run(_definition(abort_report_guard=guard))

        rc = run_workflow(run, _raising(WorkflowAbort("prereq", "S", "m")))

        assert rc == 1
        guard.assert_called_once_with(run)
        mock_handle.assert_called_once()
        failure, comment = mock_handle.call_args.args[:2]
        assert failure.category == "g_prereq"
        assert "**Stage:** S" in comment

    def test_guard_defaults_to_none(self) -> None:
        assert _definition().abort_report_guard is None

    def test_crash_not_guarded(self, mock_handle: MagicMock) -> None:
        guard = MagicMock(return_value=False)
        run = _run(_definition(abort_report_guard=guard))

        rc = run_workflow(run, _raising(RuntimeError("boom")))

        assert rc == 1
        guard.assert_not_called()
        mock_handle.assert_called_once()
        assert mock_handle.call_args.args[1].startswith("## ❌ Test Crashed")


class TestRunWorkflowResult:
    """``run_workflow_result`` returns the exit code and the script's result."""

    def test_result_object(self, mock_label: MagicMock) -> None:
        result = object()

        assert run_workflow_result(_run(), lambda _r: result) == (0, result)

    def test_int_return(self, mock_label: MagicMock) -> None:
        assert run_workflow_result(_run(), lambda _r: 3) == (3, 3)
        mock_label.assert_not_called()

    def test_failed_label_keeps_result(self, mock_label: MagicMock) -> None:
        mock_label.return_value = 1

        assert run_workflow_result(_run(), lambda _r: "R") == (1, "R")

    @pytest.mark.parametrize(
        "exc",
        [WorkflowAbort("prereq", "S", "m"), RuntimeError("boom")],
        ids=["abort", "crash"],
    )
    def test_no_result_when_script_did_not_return(
        self, exc: BaseException, mock_handle: MagicMock
    ) -> None:
        assert run_workflow_result(_run(), _raising(exc)) == (1, None)

    def test_run_workflow_returns_only_int(self, mock_label: MagicMock) -> None:
        rc = run_workflow(_run(), lambda _r: "R")

        assert rc == 0
        assert isinstance(rc, int)


def test_run_context_is_frozen() -> None:
    run = _run()

    with pytest.raises(AttributeError):
        run.start_time = 0.0  # type: ignore[misc]

    assert replace(run, issue_number=3).issue_number == 3


def test_run_context_auto_merge_defaults_false() -> None:
    assert _run().auto_merge is False
    assert _run(auto_merge=True).auto_merge is True
