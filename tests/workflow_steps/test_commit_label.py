"""Tests for the stage label that commit_changes puts on the commit header."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.commit import FALLBACK_COMMIT_MESSAGE, commit_changes

LABEL = "Implement step 3/15"
_MODULE = "mcp_coder.workflow_steps.commit"


@pytest.fixture(name="mock_commit")
def _mock_commit() -> Iterator[MagicMock]:
    """Patch the git commit and report a dirty tree."""
    with (
        patch(f"{_MODULE}._tree_is_clean", return_value=False),
        patch(f"{_MODULE}.commit_all_changes") as mock_commit,
    ):
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }
        yield mock_commit


@pytest.fixture(name="mock_generate")
def _mock_generate() -> Iterator[MagicMock]:
    """Patch LLM commit-message generation."""
    with patch(f"{_MODULE}.generate_commit_message_with_llm") as mock_generate:
        yield mock_generate


def _write_prepared(project_dir: Path, content: str) -> None:
    pr_info = project_dir / "pr_info"
    pr_info.mkdir()
    (pr_info / ".commit_message.txt").write_text(content, encoding="utf-8")


def _committed(mock_commit: MagicMock) -> str:
    mock_commit.assert_called_once()
    message: str = mock_commit.call_args[0][0]
    return message


class TestCommitLabel:
    """The label prefixes the first line of whichever message is committed."""

    def test_prepared_message_gets_label(
        self, mock_commit: MagicMock, mock_generate: MagicMock, tmp_path: Path
    ) -> None:
        """Prepared file message: header labelled, body untouched."""
        _write_prepared(tmp_path, "feat(x): add y\n\nbody")

        assert commit_changes(tmp_path, label=LABEL) is True

        mock_generate.assert_not_called()
        assert _committed(mock_commit) == f"{LABEL}: feat(x): add y\n\nbody"

    def test_llm_message_gets_label(
        self, mock_commit: MagicMock, mock_generate: MagicMock, tmp_path: Path
    ) -> None:
        """LLM message: header labelled, body untouched."""
        mock_generate.return_value = (True, "fix: repair z\n\ndetails", None)

        assert commit_changes(tmp_path, label=LABEL) is True

        assert _committed(mock_commit) == f"{LABEL}: fix: repair z\n\ndetails"

    def test_fallback_message_gets_label(
        self, mock_commit: MagicMock, mock_generate: MagicMock, tmp_path: Path
    ) -> None:
        """LLM failure: the static fallback message is labelled."""
        mock_generate.return_value = (False, "", "boom")

        assert commit_changes(tmp_path, label=LABEL) is True

        assert _committed(mock_commit) == f"{LABEL}: {FALLBACK_COMMIT_MESSAGE}"

    def test_no_label_prepared_message_unchanged(
        self, mock_commit: MagicMock, mock_generate: MagicMock, tmp_path: Path
    ) -> None:
        """No label: the prepared message is committed as is."""
        _write_prepared(tmp_path, "feat(x): add y\n\nbody")

        assert commit_changes(tmp_path) is True

        mock_generate.assert_not_called()
        assert _committed(mock_commit) == "feat(x): add y\n\nbody"

    def test_no_label_llm_message_unchanged(
        self, mock_commit: MagicMock, mock_generate: MagicMock, tmp_path: Path
    ) -> None:
        """No label: the LLM message is committed as is."""
        mock_generate.return_value = (True, "Implement: feat: a", None)

        assert commit_changes(tmp_path) is True

        assert _committed(mock_commit) == "Implement: feat: a"

    @pytest.mark.parametrize(
        ("message", "expected_rest"),
        [
            pytest.param("Implement: feat: a", "feat: a", id="implement"),
            pytest.param(
                "implement step 2: feat: a", "feat: a", id="implement_step_lower"
            ),
            pytest.param(
                "Implement step 2/15: feat: a", "feat: a", id="implement_step_total"
            ),
            pytest.param(
                "Plan review round 2: docs: a", "docs: a", id="plan_review_round"
            ),
            pytest.param(
                "Code review 2 round 1: fix: a", "fix: a", id="code_review_run_round"
            ),
        ],
    )
    def test_copied_stage_label_is_stripped(
        self,
        mock_commit: MagicMock,
        mock_generate: MagicMock,
        tmp_path: Path,
        message: str,
        expected_rest: str,
    ) -> None:
        """A stage label the LLM copied from history is replaced, not doubled."""
        mock_generate.return_value = (True, message, None)

        assert commit_changes(tmp_path, label=LABEL) is True

        assert _committed(mock_commit) == f"{LABEL}: {expected_rest}"

    @pytest.mark.parametrize(
        "message",
        [
            pytest.param("feat(implement): a", id="scope_implement"),
            pytest.param("Implementation: a", id="implementation_word"),
        ],
    )
    def test_non_label_prefix_is_kept(
        self,
        mock_commit: MagicMock,
        mock_generate: MagicMock,
        tmp_path: Path,
        message: str,
    ) -> None:
        """Text that only resembles a stage label is not stripped."""
        mock_generate.return_value = (True, message, None)

        assert commit_changes(tmp_path, label=LABEL) is True

        assert _committed(mock_commit) == f"{LABEL}: {message}"
