"""OUTPUT-level outcome lines of the fix-conflict workflow."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.fix_conflict.core import run_fix_conflict_workflow
from tests.section_pattern import SECTION_PATTERN

_MODULE = "mcp_coder.workflows.fix_conflict.core"
_LABELS = "mcp_coder.workflow_utils.label_transitions"
_PROJECT_DIR = Path("/fake/project")
_ISSUE = 123
_BRANCH = f"{_ISSUE}-fix-something"


def _output(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


def _label_name(label_id: str) -> str:
    lookups = build_label_lookups(load_labels_config(get_labels_config_path()))
    name: str = lookups["id_to_name"][label_id]
    return name


@contextmanager
def _run_patches(state: str) -> Iterator[None]:
    """Rebase ok, ``state`` after the poll, real final label with GitHub mocked."""
    issue_manager_cls = MagicMock()
    issue_manager_cls.return_value.transition_issue_label.return_value = True
    with (
        patch(f"{_MODULE}.get_current_branch_name", return_value=_BRANCH),
        patch(
            f"{_MODULE}.rebase_with_llm_fallback",
            return_value=RebaseOutcome("ok", "main", "abc1234"),
        ),
        patch(f"{_MODULE}._poll_mergeable_state", return_value=state),
        patch(f"{_LABELS}.IssueManager", issue_manager_cls),
        patch(f"{_LABELS}.IssueBranchManager"),
        patch(f"{_LABELS}.get_current_branch_name", return_value=_BRANCH),
        patch(f"{_LABELS}.is_branch_linked_to_issue", return_value=True),
    ):
        yield


def _label_line() -> str:
    return (
        f"Successfully updated issue #{_ISSUE} label: "
        f"{_label_name('fixing_merge_conflict')} → {_label_name('pr_created')}"
    )


def test_clean_state_logs_rebase_result_and_label(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Rebase ok, state clean → rebase result and label line, no start line."""
    caplog.set_level(OUTPUT)
    with _run_patches("clean"):
        assert run_fix_conflict_workflow(_PROJECT_DIR, "claude") == 0

    lines = _output(caplog)
    assert lines == ["Rebase result: ok", _label_line()]
    assert not [m for m in lines if SECTION_PATTERN.search(m)]


def test_fix_conflict_output_line_set(caplog: pytest.LogCaptureFixture) -> None:
    """Rebase ok, state still unknown → exactly this OUTPUT line set."""
    caplog.set_level(OUTPUT)
    with _run_patches("unknown"):
        rc = run_fix_conflict_workflow(_PROJECT_DIR, "claude", auto_merge=False)

    assert rc == 0
    lines = _output(caplog)
    assert lines == [
        "Rebase result: ok",
        "mergeable_state still unknown after poll cap but rebase succeeded "
        "- returning to status-10",
        _label_line(),
    ]
    assert not [m for m in lines if SECTION_PATTERN.search(m)]
