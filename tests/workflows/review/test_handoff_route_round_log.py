"""Step 6 — handoff routing tests: ``_route_to_human`` lands the round log alone.

The ``_flush_round_log`` helper these exercise is covered on its own in
``test_handoff.py``.
"""

import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from git import Repo

from mcp_coder.mcp_workspace_git import get_full_status
from mcp_coder.workflows.review import handoff
from mcp_coder.workflows.review.config import REVIEW_PLAN


def test_route_leaves_unrelated_dirty_files_uncommitted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The handoff lands the round log alone, never the tree that reached it.

    The unresolved-rebase handoff is reached *because* the tree was dirty;
    committing all of it here would push exactly what the rebase tripwire
    refused to rebase over.
    """
    log_path = tmp_path / "pr_info" / "plan_review_log_1.md"
    stage = MagicMock(return_value=True)
    commit_paths = MagicMock(
        return_value={
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
            "error_category": None,
            "returncode": 0,
            "stderr": "",
        }
    )
    commit_all = MagicMock()
    monkeypatch.setattr(handoff, "stage_specific_files", stage)
    monkeypatch.setattr(handoff, "commit_paths", commit_paths)
    monkeypatch.setattr(handoff, "commit_all_changes", commit_all)
    monkeypatch.setattr(handoff, "push_changes", MagicMock(return_value=True))
    monkeypatch.setattr(handoff, "IssueManager", MagicMock())
    monkeypatch.setattr(handoff, "apply_final_label", MagicMock(return_value=0))

    assert (
        handoff._route_to_human(
            REVIEW_PLAN,
            tmp_path,
            issue_number=42,
            update_issue_labels=True,
            post_issue_comments=True,
            run_number=1,
            round_number=1,
            start_time=time.time(),
            category="X",
            reason="Y",
            log_path=log_path,
        )
        == 0
    )

    commit_all.assert_not_called()  # src/foo.py stays dirty
    stage.assert_called_once_with([log_path], tmp_path)
    commit_paths.assert_called_once_with(
        "Plan review round 1: add review log", [log_path], tmp_path
    )


@pytest.mark.git_integration
def test_route_lands_the_round_log_over_an_unrelated_staged_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Against a real repo: the round log lands, the staged file does not.

    The unresolved-rebase handoff is reached precisely because the tree is
    dirty, and that dirt may be *staged*. The round log must still reach the
    committed review log, and the unrelated staged entry must stay staged and
    uncommitted for ``_attempt_rebase_and_push``'s tripwire to name.
    """
    repo = Repo.init(tmp_path)
    with repo.config_writer() as config:
        config.set_value("user", "name", "Test User")
        config.set_value("user", "email", "test@example.com")
        config.set_value("commit", "gpgsign", "false")
    # LF bytes throughout: with core.autocrlf on, a CRLF working-tree file is
    # hashed differently by GitPython's staging and by the git CLI's commit,
    # which would muddy the index assertions below without testing anything.
    (tmp_path / "README.md").write_bytes(b"# Test\n")
    repo.index.add(["README.md"])
    repo.index.commit("Initial commit")

    # Someone else's work, already staged.
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "unrelated.py").write_bytes(b"x = 1\n")
    repo.index.add(["src/unrelated.py"])
    repo.index.write()

    # The round the handoff must not lose.
    log_path = tmp_path / "pr_info" / "plan_review_log_1.md"
    log_path.parent.mkdir()
    log_path.write_bytes(b"## Round 3\nEscalate reason: rebase\n")

    monkeypatch.setattr(handoff, "push_changes", MagicMock(return_value=True))
    monkeypatch.setattr(handoff, "IssueManager", MagicMock())
    monkeypatch.setattr(handoff, "apply_final_label", MagicMock(return_value=0))

    assert (
        handoff._route_to_human(
            REVIEW_PLAN,
            tmp_path,
            issue_number=42,
            update_issue_labels=True,
            post_issue_comments=True,
            run_number=1,
            round_number=1,
            start_time=time.time(),
            category="X",
            reason="Y",
            log_path=log_path,
        )
        == 0
    )

    committed = repo.git.show("HEAD:pr_info/plan_review_log_1.md")
    assert "Escalate reason: rebase" in committed
    touched = repo.git.show("--pretty=format:", "--name-only", "HEAD").split()
    assert touched == ["pr_info/plan_review_log_1.md"]
    assert get_full_status(tmp_path)["staged"] == ["src/unrelated.py"]
