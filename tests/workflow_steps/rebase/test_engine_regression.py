"""Fully-mocked ``run_llm_rebase`` tests: regression-fix loop and push.

Covers the post-rebase per-request check loop as the engine drives it (fix
turns, stall guard, attempt cap, LLM timeout) and the corroboration gate
before the force-push. A check-call sequence lists the verification run
first; a baseline run follows only when that request has findings.
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, call

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.workflow_steps import commit as commit_module
from mcp_coder.workflow_steps.rebase import engine as rebase_module
from mcp_coder.workflow_steps.rebase.checks import CheckRunError, FailureKey
from tests.rebase_fixtures import (
    _REGRESSION,
    _blob_info,
    _checked,
    _run,
    _start_conflict_loop,
)

_NEEDS_HUMAN = ("rebase_failed", True)
_OTHER: set[FailureKey] = {"check: src/m.py|arg-type|bad"}


def _round_trip_then_restore(tmp_path: Path) -> list[object]:
    """Reset calls of one baseline round trip followed by the restore."""
    return [
        call(tmp_path, "presha"),
        call(tmp_path, "rebased"),
        call(tmp_path, "presha"),
    ]


# --- Regression-fix loop ---


def test_regression_fixed_on_first_attempt(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A regression fixed on attempt 1 commits the fix and pushes (``ok``)."""
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked(), _checked()]

    assert _run(tmp_path).reason == "ok"
    patched.prompt.assert_called_once()
    assert patched.prompt.call_args.args[0].startswith("FIX:")
    patched.formatters.assert_called_once_with(tmp_path)
    patched.commit_all.assert_called_once_with(
        "fix: resolve regressions from rebase onto origin/main", tmp_path
    )
    patched.push.assert_called_once()


def test_automated_reaches_binding_permissions_and_fix_prompt(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``automated`` reads the ``rebase_automated`` binding and grants."""
    fix_prompt = MagicMock(return_value="FIX:")
    filter_text = MagicMock(return_value="FILTER")
    monkeypatch.setattr(rebase_module, "_build_regression_fix_prompt", fix_prompt)
    monkeypatch.setattr(rebase_module, "_marker_filter_text", filter_text)
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked(), _checked()]

    result = rebase_module.run_llm_rebase(tmp_path, provider="claude", automated=True)

    assert result.reason == "ok"
    patched.binding.assert_called_once_with(tmp_path, "rebase_automated")
    assert [c.args for c in patched.checks.call_args_list] == [
        (tmp_path, "test@quick")
    ] * 3
    assert patched.permissions.call_args_list == [
        call(tmp_path, "claude", requests=["test@quick"]),
        call(tmp_path, "claude", "rebase_automated"),
    ]
    filter_text.assert_called_once_with(tmp_path, "test@quick", [])
    assert fix_prompt.call_args.args[0]["test_filter"] == "FILTER"


def test_not_automated_uses_rebase_entry_for_grants(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """The CLI run reads the ``rebase`` binding and takes its grants from it."""
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked(), _checked()]

    assert _run(tmp_path).reason == "ok"
    patched.binding.assert_called_once_with(tmp_path, "rebase")
    assert call(tmp_path, "claude", "rebase") in patched.permissions.call_args_list


def test_no_regressions_skips_permissions(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A clean rebase never derives fix-turn permissions.

    ``llm_permissions`` logs the dropped-grants warning for non-Claude
    providers, so not calling it means no warning on a clean rebase.
    """
    result = rebase_module.run_llm_rebase(tmp_path, provider="copilot")

    assert result.reason == "ok"
    patched.permissions.assert_not_called()


def test_fix_prompt_uses_request_permissions_session_uses_entry_grants(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prompt text comes from the failing request; Bash grants from the entry."""

    def permissions(
        _pd: Path,
        _provider: str,
        _entry: str | None = None,
        *,
        requests: Sequence[str] | None = None,
    ) -> list[str]:
        if requests is not None:
            return ["mcp__tools__run_pytest_check"]
        return ["mcp__tools__run_pytest_check", "Bash(npm run lint)"]

    patched.permissions.side_effect = permissions
    fix_prompt = MagicMock(return_value="FIX:")
    monkeypatch.setattr(rebase_module, "_build_regression_fix_prompt", fix_prompt)
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked(), _checked()]

    assert _run(tmp_path).reason == "ok"

    replacements = fix_prompt.call_args.args[0]
    assert "mcp__tools__run_pytest_check" in replacements["check_tools"]
    assert "npm run lint" not in replacements["check_tools"]
    assert replacements["shell_ban"] == "no shell commands of any kind; "
    assert patched.prompt.call_args.kwargs["bash_grants"] == ["Bash(npm run lint)"]


def test_fix_turns_get_bash_grants_conflict_turns_do_not(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Only regression-fix turns carry the toolkit's ``Bash(...)`` grants."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("src/a.py")
    patched.has_markers.side_effect = [True, False]
    patched.permissions.return_value = ["mcp__tools__x", "Bash(npm run lint)"]
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked(), _checked()]

    assert _run(tmp_path).reason == "ok"

    calls = {c.kwargs["step_name"]: c.kwargs for c in patched.prompt.call_args_list}
    assert set(calls) == {"conflict_1", "conflict_1_retry", "fix_1"}
    assert calls["fix_1"]["bash_grants"] == ["Bash(npm run lint)"]
    assert calls["conflict_1"].get("bash_grants") is None
    assert calls["conflict_1_retry"].get("bash_grants") is None


def test_fix_step_names_keep_one_number_across_requests(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """``fix_<n>`` counts every fix turn of the run, whichever request failed."""
    patched.binding.return_value = ("check@standard", "test@quick")
    patched.checks.side_effect = [
        _checked(*_OTHER),  # check: verify
        _checked(),  # check: baseline
        _checked(),  # check: re-check after fix_1
        _checked(*_REGRESSION),  # test: verify
        _checked(),  # test: baseline
        _checked(),  # check: re-check after fix_2
        _checked(),  # test: re-check after fix_2
    ]

    result = _run(tmp_path)

    assert result.reason == "ok"
    names = [c.kwargs["step_name"] for c in patched.prompt.call_args_list]
    assert names == ["fix_1", "fix_2"]
    assert result.llm_stats is not None
    assert result.llm_stats.regressions_fixed == 2


def test_second_fix_prompt_uses_recheck_fix_text(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Attempt 2 inlines the output of the re-check after attempt 1."""
    fix_prompt = MagicMock(return_value="FIX:")
    monkeypatch.setattr(rebase_module, "_build_regression_fix_prompt", fix_prompt)
    patched.checks.side_effect = [
        (set(_REGRESSION), "FIRST OUTPUT"),
        _checked(),
        (set(_OTHER), "SECOND OUTPUT"),
        _checked(),
    ]

    assert _run(tmp_path).reason == "ok"

    first, second = (c.args[0] for c in fix_prompt.call_args_list)
    assert first["fix_text"] == "FIRST OUTPUT"
    assert second["fix_text"] == "SECOND OUTPUT"
    assert second["regression_output"] == "check: src/m.py|arg-type|bad"


def test_regression_fix_formats_through_run_formatters(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fix loop formats via the gated ``run_formatters``, not the wrapper."""
    monkeypatch.setattr(rebase_module, "run_formatters", commit_module.run_formatters)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.mcp-coder]\nformat_code = false\n", encoding="utf-8"
    )
    wrapper = MagicMock(return_value=[])
    monkeypatch.setattr(commit_module, "run_binding", wrapper)
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked(), _checked()]

    assert _run(tmp_path).reason == "ok"
    assert not hasattr(rebase_module, "run_format_code")
    wrapper.assert_not_called()


def test_identical_regression_text_stalls_and_resets(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Identical failure text on the re-check trips the stall guard (needs human)."""
    patched.checks.side_effect = [
        _checked(*_REGRESSION),
        _checked(),
        _checked(*_REGRESSION),
    ]

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == _NEEDS_HUMAN
    patched.prompt.assert_called_once()  # stall guard blocks attempt 2
    assert patched.reset.call_args_list == _round_trip_then_restore(tmp_path)
    patched.push.assert_not_called()


def test_regressions_after_two_attempts_reset_and_need_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Still-failing regressions after 2 attempts reset to ``pre_sha``."""
    patched.checks.side_effect = [
        _checked(*_REGRESSION),
        _checked(),
        _checked(*_OTHER),
        _checked(*_REGRESSION),
    ]

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == _NEEDS_HUMAN
    assert patched.prompt.call_count == 2
    assert patched.reset.call_args_list == _round_trip_then_restore(tmp_path)
    patched.push.assert_not_called()


def test_verification_check_run_error_resets_and_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A verification infrastructure failure resets to ``pre_sha``."""
    patched.checks.side_effect = CheckRunError("pylint: failed to run")

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == _NEEDS_HUMAN
    assert result.llm_detail is not None
    assert result.llm_detail.startswith("Verification checks failed to run")
    assert "pylint: failed to run" in result.llm_detail
    patched.reset.assert_called_once_with(tmp_path, "presha")
    patched.push.assert_not_called()


def test_binding_load_error_after_rebase_is_a_verification_error(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A toolkit config that fails to load after the rebase resets to ``pre_sha``."""
    patched.binding.side_effect = ValueError("bad toolkit config")

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == _NEEDS_HUMAN
    assert result.llm_detail is not None
    assert result.llm_detail.startswith(
        "Verification checks failed to run: toolkit: bad toolkit config"
    )
    patched.checks.assert_not_called()
    patched.reset.assert_called_once_with(tmp_path, "presha")
    patched.push.assert_not_called()


def test_llm_timeout_during_fix_resets_and_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """An LLM timeout after the rebase completed resets to ``pre_sha``."""
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked()]
    patched.prompt.side_effect = LLMTimeoutError("no output for 600s")

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == _NEEDS_HUMAN
    assert patched.reset.call_args_list == _round_trip_then_restore(tmp_path)
    patched.push.assert_not_called()


def test_llm_timeout_mid_rebase_aborts_without_reset(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """An LLM timeout at a conflict stop leaves the abort to the finally net."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("src/a.py")
    patched.prompt.side_effect = LLMTimeoutError("no output for 600s")

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == _NEEDS_HUMAN
    patched.abort.assert_called_once()
    patched.reset.assert_not_called()


# --- Corroboration gate + push ---


def test_corroboration_gate_failure_resets_and_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Git state not corroborating success resets to ``pre_sha``."""
    patched.success_shape.return_value = False

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == _NEEDS_HUMAN
    patched.reset.assert_called_once_with(tmp_path, "presha")
    patched.push.assert_not_called()


def test_push_rejected_resets_and_returns_push_failed(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A rejected force-push restores ``pre_sha`` and maps to ``push_failed``."""
    patched.push.return_value = {"success": False, "error": "stale info"}

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == ("push_failed", False)
    patched.reset.assert_called_once_with(tmp_path, "presha")


# --- RebaseOutcome: reason / needs_human / llm_detail ---


def _preflight_fails(_ns: SimpleNamespace, mp: pytest.MonkeyPatch) -> None:
    mp.setattr(rebase_module, "_preflight", lambda _pd: "dirty tree")


def _baseline_fails(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    ns.checks.side_effect = [
        _checked(*_REGRESSION),
        CheckRunError("pytest: failed to run"),
    ]


def _markers_remain(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    _start_conflict_loop(ns)
    ns.blob_info.return_value = _blob_info("src/a.py")
    ns.has_markers.return_value = True


def _binary_conflict(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    _start_conflict_loop(ns)
    ns.blob_info.return_value = _blob_info("img.png", binary=("img.png",))


def _unfixed_regressions(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    ns.checks.side_effect = [
        _checked(*_REGRESSION),
        _checked(),
        _checked(*_REGRESSION),
    ]


def _not_corroborated(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    ns.success_shape.return_value = False


def _llm_timeout(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    _start_conflict_loop(ns)
    ns.blob_info.return_value = _blob_info("src/a.py")
    ns.prompt.side_effect = LLMTimeoutError("")


def _push_rejected(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    ns.push.return_value = {"success": False, "error": "stale info"}


def _verification_fails(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    ns.checks.side_effect = CheckRunError("pylint: failed to run")


def _toolkit_load_fails(ns: SimpleNamespace, _mp: pytest.MonkeyPatch) -> None:
    ns.binding.side_effect = ValueError("bad toolkit config")


@pytest.mark.parametrize(
    ("setup", "reason", "needs_human", "detail_part", "check_problem"),
    [
        (
            _preflight_fails,
            "rebase_failed",
            False,
            "Pre-flight failed: dirty tree",
            None,
        ),
        (
            _baseline_fails,
            "rebase_failed",
            True,
            "Baseline checks failed to run",
            "could_not_run",
        ),
        (
            _verification_fails,
            "rebase_failed",
            True,
            "Verification checks failed to run",
            "could_not_run",
        ),
        (
            _toolkit_load_fails,
            "rebase_failed",
            True,
            "Verification checks failed to run: toolkit",
            "could_not_run",
        ),
        (
            _markers_remain,
            "rebase_failed",
            True,
            "conflict markers remain in src/a.py",
            None,
        ),
        (_binary_conflict, "rebase_failed", True, "binary conflict in img.png", None),
        (
            _unfixed_regressions,
            "rebase_failed",
            True,
            "1 unfixed regression(s)",
            "still_failing",
        ),
        (_not_corroborated, "rebase_failed", True, "does not corroborate", None),
        (_llm_timeout, "rebase_failed", True, "LLMTimeoutError", None),
        (_push_rejected, "push_failed", False, "force-push rejected", None),
    ],
)
def test_outcome_reason_and_detail(  # pylint: disable=too-many-arguments
    patched: SimpleNamespace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    setup: Callable[[SimpleNamespace, pytest.MonkeyPatch], None],
    reason: str,
    needs_human: bool,
    detail_part: str,
    check_problem: str | None,
) -> None:
    """Each abort path carries a non-empty detail; only push rejection is push_failed.

    Only check stops (could not run, still failing) carry a ``check_problem``.
    """
    setup(patched, monkeypatch)

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == (reason, needs_human)
    assert result.llm_detail
    assert detail_part in result.llm_detail
    assert result.check_problem == check_problem


def test_success_outcome_has_detail(patched: SimpleNamespace, tmp_path: Path) -> None:
    """A pushed rebase ends ``ok`` with a success detail."""
    result = _run(tmp_path)

    assert result.reason == "ok"
    assert result.llm_detail == "Force-pushed feature (with lease)"
    assert result.needs_human is False
    assert result.check_problem is None


def test_success_stats_count_no_regression_as_zero(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A push with no regression reports ``regressions_fixed == 0``."""
    result = _run(tmp_path)

    assert result.llm_stats is not None
    assert result.llm_stats.regressions_fixed == 0
    assert result.llm_stats.files_resolved == 0
    assert result.llm_stats.checks_seconds >= 0


def test_success_stats_count_regression_cleared_by_fix_loop(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A regression the fix loop cleared counts as one fixed regression."""
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked(), _checked()]

    result = _run(tmp_path)

    assert result.reason == "ok"
    assert result.llm_stats is not None
    assert result.llm_stats.regressions_fixed == 1


def test_unfixed_regression_exit_has_no_stats(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """An abort exit carries no stats."""
    patched.checks.side_effect = [
        _checked(*_REGRESSION),
        _checked(),
        _checked(*_REGRESSION),
    ]

    result = _run(tmp_path)

    assert (result.reason, result.needs_human) == _NEEDS_HUMAN
    assert result.llm_stats is None
