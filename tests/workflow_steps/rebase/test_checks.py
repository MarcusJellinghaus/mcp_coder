"""Unit tests for the rebase check layer over the ``rebase`` bindings.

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
    _run_all_checks,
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


def _run_with(
    tmp_path: Path, results: list[tuple[str, ActionResult]], automated: bool = False
) -> tuple[set[str], MagicMock]:
    """Run ``_run_all_checks`` with a patched toolkit returning ``results``.

    Returns:
        ``(keys, run_request_mock)``.
    """
    keys, _, mock_run = _run_full(tmp_path, results, automated)
    return keys, mock_run


def _run_full(
    tmp_path: Path, results: list[tuple[str, ActionResult]], automated: bool = False
) -> tuple[set[str], dict[str, str], MagicMock]:
    """Like ``_run_with``, also returning the fix texts.

    Both binding entries hold the requests of ``results``; ``run_request``
    returns their results in order.

    Returns:
        ``(keys, fix_texts, run_request_mock)``.
    """
    requests = [request for request, _ in results]
    loaded = MagicMock()
    loaded.config.bindings = {"rebase": requests, "rebase_automated": requests}
    with (
        patch(_LOAD, return_value=loaded),
        patch(_RUN, side_effect=[result for _, result in results]) as mock_run,
    ):
        keys, fix_texts = _run_all_checks(tmp_path, automated)
    return keys, fix_texts, mock_run


class TestRunAllChecks:
    """_run_all_checks prefixes finding keys with the action and maps errors."""

    def test_findings_become_action_prefixed_keys(self, tmp_path: Path) -> None:
        """``ok`` adds nothing; ``findings`` adds ``"<action>: <key>"`` keys."""
        keys, _ = _run_with(
            tmp_path,
            [
                ("check@standard", _findings("a.py|E1|msg")),
                ("test@standard", _findings("tests/t.py::test_x")),
                ("test@quick", ActionResult("ok", "clean")),
            ],
        )
        assert keys == {"check: a.py|E1|msg", "test: tests/t.py::test_x"}

    def test_clean_results_yield_empty_set(self, tmp_path: Path) -> None:
        """All-``ok`` results produce an empty key set."""
        keys, _ = _run_with(tmp_path, [("check@standard", ActionResult("ok", "ok"))])
        assert keys == set()

    @pytest.mark.parametrize(
        ("automated", "entry"),
        [(False, "rebase"), (True, "rebase_automated")],
    )
    def test_entry_follows_automated(
        self, tmp_path: Path, automated: bool, entry: str
    ) -> None:
        """``automated`` selects the ``rebase_automated`` binding."""
        loaded = MagicMock()
        loaded.config.bindings = {
            "rebase": ["test@standard"],
            "rebase_automated": ["test@unattended", "check@standard"],
        }
        with (
            patch(_LOAD, return_value=loaded),
            patch(_RUN, return_value=ActionResult("ok", "ok")) as mock_run,
        ):
            _run_all_checks(tmp_path, automated)
        requests = [call.args[2] for call in mock_run.call_args_list]
        assert requests == loaded.config.bindings[entry]
        assert all(call.args[1] == tmp_path for call in mock_run.call_args_list)

    def test_one_info_line_per_request(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Each request logs one INFO line with request, status and summary."""
        with caplog.at_level(logging.INFO, logger=rebase_checks.__name__):
            _run_with(
                tmp_path,
                [
                    ("test@unattended", ActionResult("ok", "5210 passed")),
                    ("check@standard", _findings("a")),
                ],
            )
        messages = [
            r.getMessage()
            for r in caplog.records
            if r.name == rebase_checks.__name__ and r.levelno == logging.INFO
        ]
        assert len(messages) == 2
        assert "test@unattended ok: 5210 passed (" in messages[0]
        assert "check@standard findings: found (" in messages[1]

    def test_multiline_summary_logged_on_one_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A multi-line summary is collapsed onto the request's line."""
        with caplog.at_level(logging.INFO, logger=rebase_checks.__name__):
            _run_with(tmp_path, [("test@standard", ActionResult("ok", "a\n  b"))])
        assert "test@standard ok: a b (" in caplog.text

    def test_error_result_raises_naming_request(self, tmp_path: Path) -> None:
        """An ``error`` result is an infrastructure failure naming the request."""
        with pytest.raises(CheckRunError, match="test@standard: pytest crashed"):
            _run_with(
                tmp_path,
                [
                    ("check@standard", ActionResult("ok", "ok")),
                    ("test@standard", ActionResult("error", "pytest crashed")),
                ],
            )

    def test_skipped_result_adds_no_keys_and_logs(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A ``skipped`` result adds no keys and is logged."""
        with caplog.at_level(logging.INFO, logger=rebase_checks.__name__):
            keys, _ = _run_with(
                tmp_path, [("test@standard", ActionResult("skipped", "no tests"))]
            )
        assert keys == set()
        assert "test@standard skipped: no tests" in caplog.text

    def test_toolkit_load_failure_raises(self, tmp_path: Path) -> None:
        """A config/registry problem from ``load_toolkit`` is a CheckRunError."""
        with patch(_LOAD, side_effect=ValueError("bad config")):
            with pytest.raises(CheckRunError, match="toolkit: bad config"):
                _run_all_checks(tmp_path)

    def test_same_key_from_two_actions_stays_distinct(self, tmp_path: Path) -> None:
        """The action prefix keeps equal finding keys from colliding."""
        keys, _ = _run_with(
            tmp_path,
            [
                ("check@standard", _findings("same")),
                ("test@standard", _findings("same")),
            ],
        )
        assert keys == {"check: same", "test: same"}


class TestFixTexts:
    """_run_all_checks returns the fix text per action with findings."""

    def test_fix_texts_joined_per_action(self, tmp_path: Path) -> None:
        """Two requests of one action join with a blank line; ok/skipped omitted."""
        _, fix_texts, _ = _run_full(
            tmp_path,
            [
                ("check@standard", _findings("a", fix_text="lint\nE1 a.py")),
                ("check@quick", _findings("b", fix_text="types\nb.py:2")),
                ("test@standard", ActionResult("ok", "clean")),
                ("format@standard", ActionResult("skipped", "nothing")),
            ],
        )
        assert fix_texts == {"check": "lint\nE1 a.py\n\ntypes\nb.py:2"}

    def test_empty_fix_text_falls_back_to_summary(self, tmp_path: Path) -> None:
        """A findings result without ``fix_text`` contributes its summary."""
        _, fix_texts, _ = _run_full(tmp_path, [("test@standard", _findings("t"))])
        assert fix_texts == {"test": "found"}

    def test_clean_run_has_no_fix_texts(self, tmp_path: Path) -> None:
        """All-``ok`` results produce no fix texts."""
        _, fix_texts, _ = _run_full(
            tmp_path, [("check@standard", ActionResult("ok", "ok"))]
        )
        assert fix_texts == {}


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
