"""Unit tests for the per-request rebase check loop (``check_loop.py``).

``_run_check``, ``get_latest_commit_sha``, ``_is_clean`` and ``_reset_hard`` are
patched on the ``check_loop`` module. A small fake tracks where HEAD is, so a
``_run_check`` call is answered from the baseline queue while HEAD sits at
``"presha"`` and from the verification queue otherwise.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from mcp_coder.workflow_steps.rebase import check_loop
from mcp_coder.workflow_steps.rebase.check_loop import (
    _MAX_FIX_ATTEMPTS,
    LoopResult,
    verify_and_fix,
)
from mcp_coder.workflow_steps.rebase.checks import CheckRunError

_MOD = "mcp_coder.workflow_steps.rebase.check_loop"
_CHECK = "check@standard"
_TEST = "test@quick"
_REQUESTS = [_CHECK, _TEST]
_PROJECT = Path("/project")

Result = tuple[set[str], str] | Exception


@dataclass
class _Fake:
    """Patched git and check layer for one ``verify_and_fix`` call."""

    verify: dict[str, list[Result]] = field(default_factory=dict)
    base: dict[str, list[Result]] = field(default_factory=dict)
    head: str = "rebased"
    runs: list[tuple[str, str]] = field(default_factory=list)
    run_check: MagicMock = field(default_factory=MagicMock)
    reset_hard: MagicMock = field(default_factory=MagicMock)
    head_sha: MagicMock = field(default_factory=MagicMock)
    is_clean: MagicMock = field(default_factory=MagicMock)

    def _check(self, project_dir: Path, request: str) -> tuple[set[str], str]:
        phase = "base" if self.head == "presha" else "verify"
        self.runs.append((request, phase))
        queue = (self.base if phase == "base" else self.verify).get(request, [])
        result: Result = queue.pop(0) if queue else (set(), "")
        if isinstance(result, Exception):
            raise result
        return result

    def _reset(self, project_dir: Path, sha: str) -> bool:
        self.head = sha
        return True


@pytest.fixture
def fake() -> Iterator[_Fake]:
    """Patch the check layer and git helpers of ``check_loop``."""
    state = _Fake()
    state.run_check.side_effect = state._check
    state.reset_hard.side_effect = state._reset
    state.head_sha.return_value = "rebased"
    state.is_clean.return_value = True
    with (
        patch(f"{_MOD}._run_check", state.run_check),
        patch(f"{_MOD}._reset_hard", state.reset_hard),
        patch(f"{_MOD}.get_latest_commit_sha", state.head_sha),
        patch(f"{_MOD}._is_clean", state.is_clean),
    ):
        yield state


def _run(
    fix_turn: MagicMock | None = None, requests: list[str] | None = None
) -> tuple[LoopResult, MagicMock]:
    """Run ``verify_and_fix`` with the default requests and a mock fix turn.

    Returns:
        ``(result, fix_turn_mock)``.
    """
    turn = fix_turn or MagicMock()
    result = verify_and_fix(
        _PROJECT,
        "presha",
        _REQUESTS if requests is None else requests,
        turn,
        logging.INFO,
    )
    return result, turn


def test_all_clean_runs_each_request_once(fake: _Fake) -> None:
    result, turn = _run()
    assert fake.runs == [(_CHECK, "verify"), (_TEST, "verify")]
    assert result.stop is None
    assert result.regressions_found == 0
    fake.reset_hard.assert_not_called()
    fake.head_sha.assert_not_called()
    turn.assert_not_called()


def test_empty_requests_does_nothing(fake: _Fake) -> None:
    result, turn = _run(requests=[])
    assert result == LoopResult(None, 0, 0.0, None)
    fake.run_check.assert_not_called()
    turn.assert_not_called()


def test_check_findings_fix_before_test_runs(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]
    order: list[str] = []
    turn = MagicMock(side_effect=lambda *args: order.append(f"fix:{len(fake.runs)}"))
    result, _ = _run(turn)
    assert fake.runs == [
        (_CHECK, "verify"),
        (_CHECK, "base"),
        (_CHECK, "verify"),
        (_TEST, "verify"),
    ]
    # The fix turn ran after the baseline, before the restart at check.
    assert order == ["fix:2"]
    assert result.stop is None
    assert result.regressions_found == 1


def test_pre_existing_findings_do_not_block(
    fake: _Fake, caplog: pytest.LogCaptureFixture
) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]
    fake.base[_CHECK] = [({"check: a"}, "fix-b")]
    caplog.set_level(logging.DEBUG, logger=_MOD)
    result, turn = _run()
    turn.assert_not_called()
    assert fake.runs == [(_CHECK, "verify"), (_CHECK, "base"), (_TEST, "verify")]
    assert result.stop is None
    assert result.regressions_found == 0
    assert (
        "1 pre-existing failure(s) in the check@standard baseline "
        "— these will not block the rebase"
    ) in caplog.text
    assert "Running baseline checks for check@standard..." in caplog.text


def test_baseline_round_trip_resets_to_presha_then_rebased(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]
    fake.base[_CHECK] = [({"check: a"}, "")]
    _run()
    assert fake.reset_hard.call_args_list == [
        call(_PROJECT, "presha"),
        call(_PROJECT, "rebased"),
    ]


def test_baseline_runs_at_most_once_per_request(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v"), ({"check: a", "check: b"}, "")]
    result, turn = _run()
    assert fake.runs.count((_CHECK, "base")) == 1
    assert fake.reset_hard.call_count == 2
    assert turn.call_count == 2
    assert result.stop is None
    assert result.regressions_found == 2


@pytest.mark.parametrize(
    ("head", "clean", "expected"),
    [
        (None, True, "could not read HEAD before the check@standard baseline"),
        ("rebased", False, "working tree not clean before the check@standard baseline"),
    ],
)
def test_baseline_guard_stops_before_reset(
    fake: _Fake, head: str | None, clean: bool, expected: str
) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]
    fake.head_sha.return_value = head
    fake.is_clean.return_value = clean
    result, turn = _run()
    assert result.stop == expected
    fake.reset_hard.assert_not_called()
    assert fake.runs == [(_CHECK, "verify")]
    turn.assert_not_called()


def test_first_reset_failure_stops(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]
    fake.reset_hard.side_effect = None
    fake.reset_hard.return_value = False
    result, turn = _run()
    assert result.stop == (
        "could not reset to the pre-rebase commit for the check@standard baseline"
    )
    assert fake.runs == [(_CHECK, "verify")]
    turn.assert_not_called()


def test_second_reset_failure_stops(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]

    def reset(project_dir: Path, sha: str) -> bool:
        fake.head = sha
        return sha == "presha"

    fake.reset_hard.side_effect = reset
    result, turn = _run()
    assert result.stop == (
        "could not return to the rebased commit after the check@standard baseline"
    )
    turn.assert_not_called()


def test_baseline_check_run_error_stops_without_reset_forward(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]
    fake.base[_CHECK] = [CheckRunError("toolkit: boom")]
    result, turn = _run()
    assert result.stop == "Baseline checks failed to run: toolkit: boom"
    assert result.check_problem == "could_not_run"
    assert fake.reset_hard.call_args_list == [call(_PROJECT, "presha")]
    assert fake.head == "presha"
    turn.assert_not_called()


def test_clean_run_has_no_check_problem(fake: _Fake) -> None:
    result, _ = _run()
    assert result == LoopResult(None, 0, result.checks_seconds, None)


def test_fixed_regression_has_no_check_problem(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]
    result, _ = _run()
    assert result.stop is None
    assert result.check_problem is None


@pytest.mark.parametrize(
    ("head", "clean", "reset_ok"),
    [(None, True, True), ("rebased", False, True), ("rebased", True, False)],
)
def test_baseline_git_stops_have_no_check_problem(
    fake: _Fake, head: str | None, clean: bool, reset_ok: bool
) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]
    fake.head_sha.return_value = head
    fake.is_clean.return_value = clean
    if not reset_ok:
        fake.reset_hard.side_effect = None
        fake.reset_hard.return_value = False
    result, _ = _run()
    assert result.stop is not None
    assert result.check_problem is None


def test_return_reset_failure_has_no_check_problem(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v")]

    def reset(project_dir: Path, sha: str) -> bool:
        fake.head = sha
        return sha == "presha"

    fake.reset_hard.side_effect = reset
    result, _ = _run()
    assert result.stop is not None
    assert result.check_problem is None


def test_verification_check_run_error_propagates(fake: _Fake) -> None:
    fake.verify[_TEST] = [CheckRunError("test@quick: broken")]
    with pytest.raises(CheckRunError, match="broken"):
        _run()


def test_stall_guard_stops_after_one_fix_turn(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "fix-v"), ({"check: a"}, "fix-v")]
    result, turn = _run()
    assert turn.call_count == 1
    assert result.stop == "1 unfixed regression(s)"
    assert result.regressions_found == 1
    assert result.check_problem == "still_failing"


def test_attempt_cap_stops_after_max_fix_turns(fake: _Fake) -> None:
    fake.verify[_CHECK] = [
        ({"check: a"}, ""),
        ({"check: b"}, ""),
        ({"check: c", "check: d"}, ""),
    ]
    result, turn = _run()
    assert turn.call_count == _MAX_FIX_ATTEMPTS
    assert result.stop == "2 unfixed regression(s)"
    assert result.regressions_found == 4
    assert result.check_problem == "still_failing"
    assert (_TEST, "verify") not in fake.runs


def test_attempt_cap_is_per_request(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, ""), ({"check: b"}, "")]
    fake.verify[_TEST] = [({"test: x"}, ""), ({"test: y"}, "")]
    result, turn = _run()
    assert [c.args[0] for c in turn.call_args_list] == [_CHECK, _CHECK, _TEST, _TEST]
    assert result.stop is None
    assert result.regressions_found == 4


def test_returning_finding_gets_its_remaining_attempt(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, ""), (set(), ""), ({"check: a"}, "")]
    fake.verify[_TEST] = [({"test: x"}, "")]
    result, turn = _run()
    assert [c.args[0] for c in turn.call_args_list] == [_CHECK, _TEST, _CHECK]
    assert result.stop is None
    assert result.regressions_found == 2


def test_fix_turn_gets_request_sorted_keys_and_verification_fix_text(
    fake: _Fake,
) -> None:
    fake.verify[_CHECK] = [({"check: b", "check: a", "check: z"}, "fix-v")]
    fake.base[_CHECK] = [({"check: z"}, "fix-b")]
    _, turn = _run()
    turn.assert_called_once_with(_CHECK, "check: a\ncheck: b", "fix-v")


def test_regressions_found_counts_distinct_keys_across_requests(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, ""), ({"check: a", "check: b"}, "")]
    fake.verify[_TEST] = [({"test: x"}, "")]
    result, _ = _run()
    assert result.stop is None
    assert result.regressions_found == 3


def test_fix_line_names_the_request(
    fake: _Fake, caplog: pytest.LogCaptureFixture
) -> None:
    fake.verify[_TEST] = [({"test: x", "test: y"}, "")]
    caplog.set_level(logging.DEBUG, logger=_MOD)
    _run()
    assert "Fixing 2 regression(s) in test@quick (attempt 1/2)..." in caplog.text


def test_checks_seconds_include_baseline_and_failed_runs(fake: _Fake) -> None:
    fake.verify[_CHECK] = [({"check: a"}, "")]
    fake.base[_CHECK] = [CheckRunError("boom")]
    clock = MagicMock()
    clock.monotonic.side_effect = [0.0, 1.0, 10.0, 12.0]
    with patch.object(check_loop, "time", clock):
        result, _ = _run()
    assert result.stop is not None
    assert result.checks_seconds == 3.0
