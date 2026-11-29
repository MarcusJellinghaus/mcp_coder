"""Log levels of the check-loop lines: OUTPUT for the final checks, INFO per task."""

import logging
import re
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.toolkit import ActionResult, Finding
from mcp_coder.workflows.implement.check_loop import CheckOutcome, check_and_fix
from tests.section_pattern import SECTION_PATTERN

_PROJECT = Path("/test/project")
_CL = "mcp_coder.workflows.implement.check_loop"
_OK = ActionResult(status="ok", summary="clean")
_FINDINGS = ActionResult(
    status="findings",
    summary="1 error",
    findings=[Finding(key="k", message="m")],
    fix_text="a.py:1",
)
_RESULT_LINE = re.compile(r"^(check|test)@\w+: ok \(\d+\.\d s\): clean$")


def _loaded(entry: str, *requests: str) -> MagicMock:
    loaded = MagicMock()
    loaded.config.bindings = {entry: tuple(requests)}
    return loaded


@pytest.fixture
def mocks() -> Iterator[tuple[MagicMock, MagicMock]]:
    with (
        patch(f"{_CL}.load_toolkit") as load,
        patch(f"{_CL}.run_request", return_value=_OK) as run,
        patch(f"{_CL}.get_fragment", return_value="FRAG"),
        patch(f"{_CL}._fix_turn", return_value=None),
    ):
        yield load, run


def _levels(caplog: pytest.LogCaptureFixture, pattern: re.Pattern[str]) -> list[int]:
    return [r.levelno for r in caplog.records if pattern.search(r.getMessage())]


def _output_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


class TestResultLineLevels:
    def test_final_checks_at_output_without_checks_passed(
        self, mocks: tuple[MagicMock, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        load, _ = mocks
        load.return_value = _loaded("implement_final", "check@standard", "test@quick")
        caplog.set_level(logging.INFO)

        assert check_and_fix(_PROJECT, 1, "claude") == CheckOutcome("clean")

        assert _levels(caplog, _RESULT_LINE) == [OUTPUT, OUTPUT]
        assert not any("Checks passed" in r.getMessage() for r in caplog.records)
        assert not any(SECTION_PATTERN.search(m) for m in _output_lines(caplog))

    def test_task_checks_at_info(
        self, mocks: tuple[MagicMock, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        load, _ = mocks
        load.return_value = _loaded("implement_task", "check@quick", "test@quick")
        caplog.set_level(logging.INFO)

        check_and_fix(_PROJECT, 1, "claude", entry="implement_task")

        assert _levels(caplog, _RESULT_LINE) == [logging.INFO, logging.INFO]
        assert not _output_lines(caplog)

    def test_skipped_request_in_final_at_output(
        self, mocks: tuple[MagicMock, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        load, run = mocks
        load.return_value = _loaded("implement_final", "check@quick")
        run.return_value = ActionResult(status="skipped", summary="not set up")
        caplog.set_level(logging.INFO)

        check_and_fix(_PROJECT, 1, "claude")

        assert _output_lines(caplog) == ["check@quick skipped: not set up"]


class TestChecksPassedLine:
    @pytest.mark.parametrize("entry", ["implement_final", "implement_task"])
    def test_after_fix_turn_at_output(
        self,
        mocks: tuple[MagicMock, MagicMock],
        caplog: pytest.LogCaptureFixture,
        entry: str,
    ) -> None:
        load, run = mocks
        load.return_value = _loaded(entry, "check@quick")
        run.side_effect = [_FINDINGS, _OK]
        caplog.set_level(logging.INFO)

        assert check_and_fix(_PROJECT, 1, "claude", entry=entry).status == "clean"

        assert _levels(caplog, re.compile(r"^Checks passed after 1 fix turns$")) == [
            OUTPUT
        ]


class TestEmptyBinding:
    @pytest.mark.parametrize(
        ("entry", "level"),
        [("implement_final", OUTPUT), ("implement_task", logging.INFO)],
    )
    def test_skipped_line_level(
        self,
        mocks: tuple[MagicMock, MagicMock],
        caplog: pytest.LogCaptureFixture,
        entry: str,
        level: int,
    ) -> None:
        load, run = mocks
        load.return_value = _loaded(entry)
        caplog.set_level(logging.INFO)

        assert check_and_fix(_PROJECT, 1, "claude", entry=entry).status == "clean"

        run.assert_not_called()
        pattern = re.compile(rf"^{entry} skipped: no check or test requests to run$")
        assert _levels(caplog, pattern) == [level]
