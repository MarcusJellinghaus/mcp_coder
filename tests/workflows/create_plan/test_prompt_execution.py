"""Tests for create_plan workflow prompt execution functionality."""

import logging
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.create_plan import (
    _load_prompt_or_exit,
    format_initial_prompt,
    run_planning_prompts,
    validate_output_files,
)
from tests.github_factories import make_issue_data

_PROMPTS_MODULE = "mcp_coder.workflows.create_plan.prompts"


class TestLoadPromptOrExit:
    """Test _load_prompt_or_exit function."""

    def test_load_prompt_or_exit_success(self) -> None:
        """Test _load_prompt_or_exit with successful prompt loading."""
        mock_prompt = "This is a test prompt template"

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value=mock_prompt):
            result = _load_prompt_or_exit("Test Header")

        assert result == mock_prompt

    def test_load_prompt_or_exit_file_not_found(self) -> None:
        """Test _load_prompt_or_exit when prompt file is not found."""
        with patch(
            f"{_PROMPTS_MODULE}.get_prompt",
            side_effect=FileNotFoundError("Prompt file not found"),
        ):
            with pytest.raises(SystemExit) as exc_info:
                _load_prompt_or_exit("Test Header")

            assert exc_info.value.code == 1

    def test_load_prompt_or_exit_value_error(self) -> None:
        """Test _load_prompt_or_exit when prompt header is invalid."""
        with patch(
            f"{_PROMPTS_MODULE}.get_prompt",
            side_effect=ValueError("Invalid prompt header"),
        ):
            with pytest.raises(SystemExit) as exc_info:
                _load_prompt_or_exit("Invalid Header")

            assert exc_info.value.code == 1

    def test_load_prompt_or_exit_unexpected_error(self) -> None:
        """Test _load_prompt_or_exit with unexpected error."""
        with patch(
            f"{_PROMPTS_MODULE}.get_prompt",
            side_effect=RuntimeError("Unexpected error"),
        ):
            with pytest.raises(SystemExit) as exc_info:
                _load_prompt_or_exit("Test Header")

            assert exc_info.value.code == 1


class TestFormatInitialPrompt:
    """Test format_initial_prompt function."""

    def test_format_initial_prompt(self) -> None:
        """Test format_initial_prompt with basic issue data."""
        prompt_template = "Please analyze the following issue:"
        issue_data = make_issue_data(
            number=123,
            title="Test Issue",
            body="This is a test issue body",
            labels=["bug"],
            assignees=["testuser"],
            user="author",
            created_at="2024-01-01T00:00:00",
            updated_at="2024-01-02T00:00:00",
            url="https://github.com/test/repo/issues/123",
        )

        result = format_initial_prompt(prompt_template, issue_data)

        assert "Please analyze the following issue:" in result
        assert "---" in result
        assert "## Issue to Implement:" in result
        assert "**Title:** Test Issue" in result
        assert "**Number:** #123" in result
        assert "**Description:**" in result
        assert "This is a test issue body" in result

    def test_format_initial_prompt_multiline_body(self) -> None:
        """Test format_initial_prompt with multiline issue body."""
        prompt_template = "Analyze this:"
        issue_data = make_issue_data(
            number=456,
            title="Multiline Issue",
            body="Line 1\nLine 2\nLine 3",
            user="author",
            created_at="2024-01-01T00:00:00",
            updated_at="2024-01-02T00:00:00",
            url="https://github.com/test/repo/issues/456",
        )

        result = format_initial_prompt(prompt_template, issue_data)

        assert "Line 1\nLine 2\nLine 3" in result

    def test_format_initial_prompt_empty_body(self) -> None:
        """Test format_initial_prompt with empty issue body."""
        prompt_template = "Test prompt"
        issue_data = make_issue_data(
            number=789,
            title="Empty Body Issue",
            user="author",
            created_at="2024-01-01T00:00:00",
            updated_at="2024-01-02T00:00:00",
            url="https://github.com/test/repo/issues/789",
        )

        result = format_initial_prompt(prompt_template, issue_data)

        assert "**Title:** Empty Body Issue" in result
        assert "**Number:** #789" in result
        assert "**Description:**" in result


def _make_issue_data() -> IssueData:
    """Create standard issue data for tests."""
    return make_issue_data(
        number=123,
        title="Test Issue",
        body="Test body",
        user="author",
        created_at="2024-01-01T00:00:00",
        updated_at="2024-01-02T00:00:00",
        url="https://github.com/test/repo/issues/123",
    )


class TestRunPlanningPrompts:
    """Test run_planning_prompts function."""

    def test_run_planning_prompts_success(self, tmp_path: Path) -> None:
        """Test run_planning_prompts with successful execution of all prompts."""
        issue_data = _make_issue_data()

        mock_prompts = {
            "Initial Analysis": "Prompt 1",
            "Simplification Review": "Prompt 2",
            "Implementation Plan Creation": "Prompt 3",
        }

        mock_response_1 = {"text": "Response 1", "session_id": "test-session-123"}
        mock_response_2 = {"text": "Response 2", "session_id": "test-session-123"}
        mock_response_3 = {"text": "Response 3", "session_id": "test-session-123"}

        with patch(f"{_PROMPTS_MODULE}.get_prompt") as mock_get_prompt:
            mock_get_prompt.side_effect = lambda _, header: mock_prompts[header]

            with patch(f"{_PROMPTS_MODULE}.prompt_llm") as mock_prompt_llm:
                with patch(
                    f"{_PROMPTS_MODULE}.store_session",
                    return_value="/fake/path.json",
                ):
                    mock_prompt_llm.side_effect = [
                        mock_response_1,
                        mock_response_2,
                        mock_response_3,
                    ]

                    result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result == (True, None)
        assert mock_prompt_llm.call_count == 3

        # Verify first call includes formatted prompt
        first_call_args = mock_prompt_llm.call_args_list[0]
        assert "Test Issue" in first_call_args[0][0]
        assert first_call_args[1]["session_id"] is None

        # Verify second and third calls use session_id
        second_call_args = mock_prompt_llm.call_args_list[1]
        assert second_call_args[1]["session_id"] == "test-session-123"

        third_call_args = mock_prompt_llm.call_args_list[2]
        assert third_call_args[1]["session_id"] == "test-session-123"

        assert [c.kwargs["step_name"] for c in mock_prompt_llm.call_args_list] == [
            "plan_analysis",
            "plan_simplify",
            "plan_create",
        ]

    def test_step_lines_logged_when_each_prompt_starts(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Each "Step N/7" line is logged right before its own prompt runs.

        A step line logged earlier would claim work that has not started;
        one logged later would hide which prompt is running.
        """
        issue_data = _make_issue_data()
        responses = [
            {"text": f"Response {n}", "session_id": "test-session-123"}
            for n in (1, 2, 3)
        ]
        calls: list[int] = []

        def fake_llm(*_args: object, **_kwargs: object) -> dict[str, str]:
            calls.append(len(caplog.records))
            return responses[len(calls) - 1]

        with (
            patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"),
            patch(f"{_PROMPTS_MODULE}.prompt_llm", side_effect=fake_llm),
            patch(f"{_PROMPTS_MODULE}.store_session", return_value="/fake/path.json"),
            caplog.at_level(logging.INFO),
        ):
            result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result == (True, None)
        msgs = [r.getMessage() for r in caplog.records]

        def first_index(prefix: str) -> int:
            return next(i for i, m in enumerate(msgs) if m.startswith(prefix))

        i4 = first_index("Plan creation step 4/7")
        i5 = first_index("Plan creation step 5/7")
        i6 = first_index("Plan creation step 6/7")
        assert i4 < calls[0] <= i5 < calls[1] <= i6 < calls[2]
        assert "#123" in msgs[i4]
        assert "Test Issue" in msgs[i4]
        assert not any(m.startswith("Executing prompt") for m in msgs)

    def test_run_planning_prompts_first_fails(self, tmp_path: Path) -> None:
        """Test run_planning_prompts when first prompt fails."""
        issue_data = _make_issue_data()

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                side_effect=Exception("LLM error"),
            ):
                result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_failed"
        assert result[1].stage == "Prompt 1 (general)"

    def test_run_planning_prompts_first_timeout(self, tmp_path: Path) -> None:
        """Test run_planning_prompts when first prompt times out."""
        issue_data = _make_issue_data()

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                side_effect=LLMTimeoutError("LLM request timed out after 600s"),
            ):
                result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_llm_timeout"
        assert result[1].stage == "Prompt 1 (timeout)"

    def test_run_planning_prompts_first_mcp_unavailable(self, tmp_path: Path) -> None:
        """Test run_planning_prompts routes MCP failures to planning_mcp."""
        issue_data = _make_issue_data()

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                side_effect=McpServersUnavailableError(
                    "boom", unavailable_servers={"mcp-tools-py": "failed"}
                ),
            ):
                result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_mcp"
        assert result[1].stage == "Prompt 1 (mcp_unavailable)"
        assert "mcp-tools-py" in result[1].message

    def test_run_planning_prompts_first_generic_error(self, tmp_path: Path) -> None:
        """Test run_planning_prompts routes generic errors to planning_failed."""
        issue_data = _make_issue_data()

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                side_effect=RuntimeError("boom"),
            ):
                result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_failed"
        assert result[1].stage == "Prompt 1 (general)"
        assert result[1].message == "boom"

    def test_run_planning_prompts_session_continuation(self, tmp_path: Path) -> None:
        """Test run_planning_prompts properly continues session across prompts."""
        issue_data = _make_issue_data()

        mock_session_id = "unique-session-456"
        mock_response_1 = {"text": "Response 1", "session_id": mock_session_id}
        mock_response_2 = {"text": "Response 2", "session_id": mock_session_id}
        mock_response_3 = {"text": "Response 3", "session_id": mock_session_id}

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(f"{_PROMPTS_MODULE}.prompt_llm") as mock_prompt_llm:
                with patch(
                    f"{_PROMPTS_MODULE}.store_session",
                    return_value="/fake/path.json",
                ):
                    mock_prompt_llm.side_effect = [
                        mock_response_1,
                        mock_response_2,
                        mock_response_3,
                    ]

                    result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result == (True, None)

        # Verify session_id is passed correctly
        call_args = mock_prompt_llm.call_args_list
        assert call_args[0][1]["session_id"] is None
        assert call_args[1][1]["session_id"] == mock_session_id
        assert call_args[2][1]["session_id"] == mock_session_id

    def test_run_planning_prompts_empty_response(self, tmp_path: Path) -> None:
        """Test run_planning_prompts when response is empty."""
        issue_data = _make_issue_data()

        mock_response = {"text": "", "session_id": "test-session"}

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                return_value=mock_response,
            ):
                result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_failed"
        assert result[1].stage == "Prompt 1 (empty response)"

    def test_run_planning_prompts_no_session_id(self, tmp_path: Path) -> None:
        """A response with no session_id fails at the turn that must resume it.

        Prompt 1 runs with ``session_id=None``, so a missing id is not a
        prompt 1 failure; prompts 2 and 3 are the ones that cannot continue.
        """
        issue_data = _make_issue_data()

        mock_response = {"text": "Response text"}  # Missing session_id

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                return_value=mock_response,
            ) as mock_prompt_llm:
                result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].stage == "Prompt 2 (no session to resume)"
        assert "session_id" in result[1].message
        # Prompt 1 itself succeeded - only the resuming turn is blocked.
        assert mock_prompt_llm.call_count == 1

    def test_run_planning_prompts_langchain_turn_not_recorded(
        self, tmp_path: Path
    ) -> None:
        """A langchain turn that stored no history reports session_id None.

        ``_ask_agent`` relays ``session_id=None`` when the agent turn ended
        without a terminal graph event, so nothing was persisted under the id.
        The chain must stop naming that cause rather than resume a blank
        conversation or blame prompt 1 for an answer it did produce.
        """
        issue_data = _make_issue_data()

        mock_response = {"text": "Response 1", "session_id": None}

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                return_value=mock_response,
            ) as mock_prompt_llm:
                result = run_planning_prompts(tmp_path, issue_data, "langchain")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].stage == "Prompt 2 (no session to resume)"
        assert "not recorded" in result[1].message
        assert mock_prompt_llm.call_count == 1

    def test_run_planning_prompts_invalid_llm_method(self, tmp_path: Path) -> None:
        """Test run_planning_prompts with invalid LLM method."""
        issue_data = _make_issue_data()

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                side_effect=ValueError("Unsupported provider: invalid_method"),
            ):
                result = run_planning_prompts(tmp_path, issue_data, "invalid_method")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_failed"

    def test_run_planning_prompts_second_prompt_fails(self, tmp_path: Path) -> None:
        """Test run_planning_prompts when second prompt fails."""
        issue_data = _make_issue_data()

        mock_response_1 = {"text": "Response 1", "session_id": "test-session"}

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(f"{_PROMPTS_MODULE}.prompt_llm") as mock_prompt_llm:
                with patch(
                    f"{_PROMPTS_MODULE}.store_session",
                    return_value="/fake/path.json",
                ):
                    mock_prompt_llm.side_effect = [
                        mock_response_1,
                        Exception("Second prompt failed"),
                    ]

                    result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_failed"
        assert result[1].stage == "Prompt 2 (general)"

    def test_run_planning_prompts_second_prompt_timeout(self, tmp_path: Path) -> None:
        """Test run_planning_prompts when second prompt times out."""
        issue_data = _make_issue_data()

        mock_response_1 = {"text": "Response 1", "session_id": "test-session"}

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(f"{_PROMPTS_MODULE}.prompt_llm") as mock_prompt_llm:
                with patch(
                    f"{_PROMPTS_MODULE}.store_session",
                    return_value="/fake/path.json",
                ):
                    mock_prompt_llm.side_effect = [
                        mock_response_1,
                        LLMTimeoutError("Timed out"),
                    ]

                    result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_llm_timeout"
        assert result[1].stage == "Prompt 2 (timeout)"

    def test_run_planning_prompts_third_prompt_fails(self, tmp_path: Path) -> None:
        """Test run_planning_prompts when third prompt fails."""
        issue_data = _make_issue_data()

        mock_response_1 = {"text": "Response 1", "session_id": "test-session"}
        mock_response_2 = {"text": "Response 2", "session_id": "test-session"}

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(f"{_PROMPTS_MODULE}.prompt_llm") as mock_prompt_llm:
                with patch(
                    f"{_PROMPTS_MODULE}.store_session",
                    return_value="/fake/path.json",
                ):
                    mock_prompt_llm.side_effect = [
                        mock_response_1,
                        mock_response_2,
                        Exception("Third prompt failed"),
                    ]

                    result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_failed"
        assert result[1].stage == "Prompt 3 (general)"

    def test_run_planning_prompts_third_prompt_timeout(self, tmp_path: Path) -> None:
        """Test run_planning_prompts when third prompt times out."""
        issue_data = _make_issue_data()

        mock_response_1 = {"text": "Response 1", "session_id": "test-session"}
        mock_response_2 = {"text": "Response 2", "session_id": "test-session"}

        with patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"):
            with patch(f"{_PROMPTS_MODULE}.prompt_llm") as mock_prompt_llm:
                with patch(
                    f"{_PROMPTS_MODULE}.store_session",
                    return_value="/fake/path.json",
                ):
                    mock_prompt_llm.side_effect = [
                        mock_response_1,
                        mock_response_2,
                        LLMTimeoutError("Timed out"),
                    ]

                    result = run_planning_prompts(tmp_path, issue_data, "claude")

        assert result[0] is False
        assert result[1] is not None
        assert result[1].category == "planning_llm_timeout"
        assert result[1].stage == "Prompt 3 (timeout)"


class TestValidateOutputFiles:
    """Test validate_output_files function."""

    def test_validate_output_files_both_exist(self, tmp_path: Path) -> None:
        """Test validate_output_files when both required files exist."""
        steps_dir = tmp_path / "pr_info" / "steps"
        steps_dir.mkdir(parents=True)

        summary_file = steps_dir / "summary.md"
        summary_file.write_text("Summary content")

        step_1_file = steps_dir / "step_1.md"
        step_1_file.write_text("Step 1 content")

        result = validate_output_files(tmp_path)

        assert result is True

    def test_validate_output_files_missing_summary(self, tmp_path: Path) -> None:
        """Test validate_output_files when summary.md is missing."""
        steps_dir = tmp_path / "pr_info" / "steps"
        steps_dir.mkdir(parents=True)

        step_1_file = steps_dir / "step_1.md"
        step_1_file.write_text("Step 1 content")

        result = validate_output_files(tmp_path)

        assert result is False

    def test_validate_output_files_missing_step_1(self, tmp_path: Path) -> None:
        """Test validate_output_files when step_1.md is missing."""
        steps_dir = tmp_path / "pr_info" / "steps"
        steps_dir.mkdir(parents=True)

        summary_file = steps_dir / "summary.md"
        summary_file.write_text("Summary content")

        result = validate_output_files(tmp_path)

        assert result is False

    def test_validate_output_files_both_missing(self, tmp_path: Path) -> None:
        """Test validate_output_files when both files are missing."""
        steps_dir = tmp_path / "pr_info" / "steps"
        steps_dir.mkdir(parents=True)

        result = validate_output_files(tmp_path)

        assert result is False

    def test_validate_output_files_directory_missing(self, tmp_path: Path) -> None:
        """Test validate_output_files when pr_info/steps directory doesn't exist."""
        result = validate_output_files(tmp_path)

        assert result is False
