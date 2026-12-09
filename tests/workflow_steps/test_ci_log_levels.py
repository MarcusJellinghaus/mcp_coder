"""Levels of the CI result lines logged by ``workflow_steps/ci.py``.

``check_and_fix_ci`` reports its CI outcome at OUTPUT so it shows in the short
run log; ``_poll_for_ci_completion`` keeps INFO by default for callers that
treat CI as detail (auto-merge).
"""

import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps import ci, ci_polling

_LOGGER = "mcp_coder.workflow_steps"


def _run(conclusion: str, run_id: int = 1, status: str = "completed") -> dict[str, Any]:
    """Build a CI status with one run."""
    return {
        "run": {
            "status": status,
            "conclusion": conclusion,
            "run_ids": [run_id],
            "commit_sha": "abc1234def",
        },
        "jobs": [],
    }


def _levels(caplog: pytest.LogCaptureFixture, prefix: str) -> list[int]:
    """Return the levels of the records whose message starts with ``prefix``."""
    return [r.levelno for r in caplog.records if r.getMessage().startswith(prefix)]


def _manager(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Skip the polling sleeps and return a CI manager mock."""
    monkeypatch.setattr("mcp_coder.workflow_steps.ci_polling.time.sleep", MagicMock())
    return MagicMock()


class TestPollForCiCompletion:
    """``_poll_for_ci_completion`` logs its result lines at ``log_level``."""

    def test_default_level_is_info(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Without ``log_level`` the ``CI_PASSED`` line stays INFO."""
        manager = _manager(monkeypatch)
        manager.get_latest_ci_status.return_value = _run("success")
        caplog.set_level(logging.DEBUG, logger=_LOGGER)

        ci_polling._poll_for_ci_completion(manager, "main")

        assert _levels(caplog, "CI_PASSED") == [logging.INFO]

    @pytest.mark.parametrize(
        ("status", "prefix"),
        [
            (_run("success"), "CI_PASSED"),
            (_run("failure"), "CI run completed with conclusion: failure"),
            ({"run": {}, "jobs": []}, "CI_NOT_CONFIGURED"),
        ],
    )
    def test_result_lines_at_output(
        self,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
        status: dict[str, Any],
        prefix: str,
    ) -> None:
        """Each result line is logged at the given level."""
        manager = _manager(monkeypatch)
        manager.get_latest_ci_status.return_value = status
        caplog.set_level(logging.DEBUG, logger=_LOGGER)

        ci_polling._poll_for_ci_completion(manager, "main", log_level=OUTPUT)

        assert _levels(caplog, prefix) == [OUTPUT]

    def test_lookup_error_at_output(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A raising lookup logs ``CI_API_ERROR`` at the given level."""
        manager = _manager(monkeypatch)
        manager.get_latest_ci_status.side_effect = RuntimeError("boom")
        caplog.set_level(logging.DEBUG, logger=_LOGGER)

        ci_polling._poll_for_ci_completion(manager, "main", log_level=OUTPUT)

        assert _levels(caplog, "CI_API_ERROR") == [OUTPUT]

    def test_heartbeat_stays_info(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The polling heartbeat is detail, not a result line."""
        manager = _manager(monkeypatch)
        manager.get_latest_ci_status.side_effect = [
            _run("", status="in_progress")
        ] * 8 + [_run("success")]
        caplog.set_level(logging.DEBUG, logger=_LOGGER)

        ci_polling._poll_for_ci_completion(manager, "main", log_level=OUTPUT)

        assert _levels(caplog, "CI polling heartbeat") == [logging.INFO]
        assert _levels(caplog, "CI_PASSED") == [OUTPUT]


def test_wait_for_new_ci_run_lookup_error_at_output(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A raising lookup while waiting for a new run logs at OUTPUT."""
    manager = _manager(monkeypatch)
    manager.get_latest_ci_status.side_effect = RuntimeError("boom")
    caplog.set_level(logging.DEBUG, logger=_LOGGER)

    ci_polling._wait_for_new_ci_run(manager, "main", {1})

    assert _levels(caplog, "CI_API_ERROR") == [OUTPUT]


class TestCheckAndFixCi:
    """``check_and_fix_ci`` reports its CI outcome at OUTPUT."""

    @pytest.fixture(name="manager")
    def fixture_manager(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        """Patch ``check_and_fix_ci``'s externals; return the CI manager mock."""
        manager = _manager(monkeypatch)
        monkeypatch.setattr(ci, "CIResultsManager", MagicMock(return_value=manager))
        monkeypatch.setattr(ci, "get_latest_commit_sha", MagicMock(return_value="SHA"))
        monkeypatch.setattr(ci, "prepare_llm_environment", MagicMock(return_value={}))
        return manager

    def test_passing_first_poll(
        self,
        manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
        tmp_path: Path,
    ) -> None:
        """A green first poll logs ``CI_PASSED`` at OUTPUT."""
        manager.get_latest_ci_status.return_value = _run("success")
        caplog.set_level(logging.DEBUG, logger=_LOGGER)

        assert ci.check_and_fix_ci(tmp_path, "feature", "claude") is True

        assert _levels(caplog, "CI_PASSED") == [OUTPUT]

    def test_one_fix_then_pass(
        self,
        manager: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
        tmp_path: Path,
    ) -> None:
        """The fix attempt line and the second poll's result are at OUTPUT."""
        manager.get_latest_ci_status.side_effect = [
            _run("failure", run_id=1),  # initial poll
            _run("success", run_id=2),  # new run detected
            _run("success", run_id=2),  # second poll
        ]
        monkeypatch.setattr(
            ci, "_run_ci_analysis_and_fix", MagicMock(return_value=(False, None))
        )
        caplog.set_level(logging.DEBUG, logger=_LOGGER)

        assert ci.check_and_fix_ci(tmp_path, "feature", "claude") is True

        assert _levels(caplog, "CI run completed with conclusion: failure") == [OUTPUT]
        assert _levels(caplog, "CI fix attempt 1/") == [OUTPUT]
        assert _levels(caplog, "CI_PASSED") == [OUTPUT]

    def test_manager_creation_error_at_output(
        self,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
        tmp_path: Path,
    ) -> None:
        """A failing ``CIResultsManager`` logs ``CI_API_ERROR`` at OUTPUT."""
        monkeypatch.setattr(
            ci, "CIResultsManager", MagicMock(side_effect=RuntimeError("no token"))
        )
        monkeypatch.setattr(ci, "get_latest_commit_sha", MagicMock(return_value="SHA"))
        caplog.set_level(logging.DEBUG, logger=_LOGGER)

        assert ci.check_and_fix_ci(tmp_path, "feature", "claude") is True

        assert _levels(caplog, "CI_API_ERROR") == [OUTPUT]
