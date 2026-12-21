"""Unit tests for the rebase check layer.

``load_toolkit`` and ``run_request`` are patched to return ``ActionResult``s
directly.
"""

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.toolkit import ActionResult, Finding
from mcp_coder.workflow_steps.rebase import checks as rebase_checks
from mcp_coder.workflow_steps.rebase.checks import (
    CheckRunError,
    FailureKey,
    _format_failure_keys,
    _run_check,
)

_LOAD = "mcp_coder.workflow_steps.rebase.checks.load_toolkit"
_RUN = "mcp_coder.workflow_steps.rebase.checks.run_request"


def _findings(*keys: str, fix_text: str = "") -> ActionResult:
    """Build a ``findings`` result carrying one finding per key."""
    return ActionResult(
        "findings",
        "found",
        [Finding(key=key, message=key) for key in keys],
        fix_text=fix_text,
    )


def _check_one(
    tmp_path: Path, request: str, result: ActionResult
) -> tuple[set[str], str, MagicMock, MagicMock]:
    """Run ``_run_check`` with a patched toolkit returning ``result``.

    Returns:
        ``(keys, fix_text, loaded, run_request_mock)``.
    """
    loaded = MagicMock()
    with (
        patch(_LOAD, return_value=loaded),
        patch(_RUN, return_value=result) as mock_run,
    ):
        keys, fix_text = _run_check(tmp_path, request)
    return keys, fix_text, loaded, mock_run


class TestRunCheck:
    """_run_check runs one request and reduces it to keys and a fix text."""

    def test_findings_give_prefixed_keys_and_fix_text(self, tmp_path: Path) -> None:
        """``findings`` yields ``"<action>: <key>"`` keys and the ``fix_text``."""
        keys, fix_text, _, _ = _check_one(
            tmp_path,
            "test@standard",
            _findings("tests/t.py::test_x", "tests/t.py::test_y", fix_text="fix"),
        )
        assert keys == {"test: tests/t.py::test_x", "test: tests/t.py::test_y"}
        assert fix_text == "fix"

    def test_same_finding_key_differs_per_action(self, tmp_path: Path) -> None:
        """The action prefix keeps equal finding keys of two actions apart."""
        check_keys, _, _, _ = _check_one(tmp_path, "check@standard", _findings("same"))
        test_keys, _, _, _ = _check_one(tmp_path, "test@standard", _findings("same"))
        assert check_keys == {"check: same"}
        assert test_keys == {"test: same"}

    def test_empty_fix_text_falls_back_to_summary(self, tmp_path: Path) -> None:
        """A findings result without ``fix_text`` gives its summary."""
        _, fix_text, _, _ = _check_one(tmp_path, "check@standard", _findings("a"))
        assert fix_text == "found"

    def test_ok_gives_nothing(self, tmp_path: Path) -> None:
        """An ``ok`` result gives no keys and no fix text."""
        keys, fix_text, _, _ = _check_one(
            tmp_path, "check@standard", ActionResult("ok", "clean", fix_text="x")
        )
        assert (keys, fix_text) == (set(), "")

    def test_skipped_gives_nothing_and_logs(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A ``skipped`` result gives no keys and no fix text, and is logged."""
        with caplog.at_level(logging.INFO, logger=rebase_checks.__name__):
            keys, fix_text, _, _ = _check_one(
                tmp_path, "test@standard", ActionResult("skipped", "no tests")
            )
        assert (keys, fix_text) == (set(), "")
        assert "test@standard skipped: no tests" in caplog.text

    def test_error_raises_naming_request(self, tmp_path: Path) -> None:
        """An ``error`` result is an infrastructure failure naming the request."""
        with pytest.raises(CheckRunError, match="test@standard: pytest crashed"):
            _check_one(
                tmp_path, "test@standard", ActionResult("error", "pytest crashed")
            )

    def test_toolkit_load_failure_raises(self, tmp_path: Path) -> None:
        """A config/registry problem from ``load_toolkit`` is a CheckRunError."""
        with patch(_LOAD, side_effect=ValueError("bad config")):
            with pytest.raises(CheckRunError, match="toolkit: bad config"):
                _run_check(tmp_path, "check@standard")

    def test_one_info_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The request logs one INFO line with request, status and summary."""
        with caplog.at_level(logging.INFO, logger=rebase_checks.__name__):
            _check_one(tmp_path, "test@unattended", ActionResult("ok", "5210\npassed"))
        messages = [
            r.getMessage()
            for r in caplog.records
            if r.name == rebase_checks.__name__ and r.levelno == logging.INFO
        ]
        assert len(messages) == 1
        assert "test@unattended ok: 5210 passed (" in messages[0]

    def test_run_request_called_with_loaded_toolkit(self, tmp_path: Path) -> None:
        """``run_request`` gets the loaded toolkit, the project dir and the request."""
        _, _, loaded, mock_run = _check_one(
            tmp_path, "check@standard", ActionResult("ok", "ok")
        )
        mock_run.assert_called_once_with(loaded, tmp_path, "check@standard")


class TestRegressionSemantics:
    """Documents the comparison contract: regression = verification - baseline."""

    def test_set_difference_flags_only_new_keys(self) -> None:
        """Pre-existing failures never block; only new keys are regressions."""
        baseline = {"test: tests/test_old.py::test_flaky", "check: src/m.py|W0611|x"}
        verification = {
            "test: tests/test_old.py::test_flaky",
            "check: src/m.py|arg-type|Bad argument",
        }
        assert verification - baseline == {"check: src/m.py|arg-type|Bad argument"}


class TestFormatFailureKeys:
    """Deterministic sorted rendering (doubles as the stall-guard string)."""

    def test_sorted_one_per_line(self) -> None:
        """Keys render sorted, one per line."""
        keys: set[FailureKey] = {
            "test: tests/test_a.py::test_new",
            "check: src/mod.py|W0611|Unused import os",
            "check: src/mod.py|arg-type|Bad argument",
        }
        assert _format_failure_keys(keys) == (
            "check: src/mod.py|W0611|Unused import os\n"
            "check: src/mod.py|arg-type|Bad argument\n"
            "test: tests/test_a.py::test_new"
        )

    def test_stable_across_set_ordering(self) -> None:
        """Insertion order never changes the rendered string."""
        items: list[FailureKey] = [
            "test: tests/test_b.py::test_two",
            "check: src/mod.py|arg-type|Bad argument",
            "test: tests/test_a.py::test_one",
        ]
        reordered = [items[2], items[0], items[1]]
        assert _format_failure_keys(set(items)) == _format_failure_keys(set(reordered))

    def test_empty_set_returns_empty_string(self) -> None:
        """An empty key set renders as ""."""
        assert _format_failure_keys(set()) == ""
