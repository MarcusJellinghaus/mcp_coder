"""Tests for session file finding functionality."""

import json
import logging
import os
import tempfile
from pathlib import Path

import pytest

from mcp_coder.llm.storage.session_finder import find_latest_session
from mcp_coder.llm.storage.session_storage import RESPONSES_SUBDIR
from mcp_coder.utils.log_utils import OUTPUT


def _responses_dir(project_dir: str | Path) -> str:
    """Return the responses folder of *project_dir*, creating it."""
    path = os.path.join(project_dir, RESPONSES_SUBDIR)
    os.makedirs(path, exist_ok=True)
    return path


def _write_response(
    project_dir: str | Path,
    filename: str,
    provider: str = "claude",
    session_id: str | None = "sess",
) -> str:
    """Write a stored response file with the given provider and session id."""
    file_path = os.path.join(_responses_dir(project_dir), filename)
    data = {
        "filename": filename,
        "response_data": {"provider": provider, "session_id": session_id},
    }
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return file_path


class TestFindLatestSession:
    """Tests for find_latest_session function."""

    # Test constants to avoid magic strings
    VALID_TIMESTAMPS = [
        "response_2025-09-19T14-30-20.json",
        "response_2025-09-19T14-30-22.json",
        "response_2025-09-19T14-30-25.json",
    ]

    INVALID_FILES = [
        "response_abc_2025.json",
        "other_file.json",
        "response_invalid.json",
    ]

    def _create_test_files_in_temp_dir(
        self, temp_dir: str, filenames: list[str]
    ) -> None:
        """Create stored Claude responses in the project's responses folder."""
        for filename in filenames:
            _write_response(temp_dir, filename)

    def test_find_latest_response_file_success(self) -> None:
        """Test successful discovery of latest response file with proper sorting."""
        with tempfile.TemporaryDirectory() as temp_dir:
            self._create_test_files_in_temp_dir(temp_dir, self.VALID_TIMESTAMPS)

            result = find_latest_session(temp_dir, "claude")

            expected_path = os.path.join(
                temp_dir, RESPONSES_SUBDIR, "response_2025-09-19T14-30-25.json"
            )
            assert result == expected_path
            assert os.path.exists(result)

    def test_find_latest_response_file_edge_cases(self) -> None:
        """Test edge cases: no directory, no files, mixed file types."""
        # Non-existent project directory
        result = find_latest_session("/path/that/does/not/exist", "claude")
        assert result is None

        # Project without a responses folder
        with tempfile.TemporaryDirectory() as temp_dir:
            assert find_latest_session(temp_dir, "claude") is None

        # Empty responses folder
        with tempfile.TemporaryDirectory() as temp_dir:
            _responses_dir(temp_dir)
            assert find_latest_session(temp_dir, "claude") is None

        # Responses folder with no valid response files
        with tempfile.TemporaryDirectory() as temp_dir:
            responses_dir = _responses_dir(temp_dir)
            for filename in [
                "other_file.json",
                "response_invalid.json",
                "not_a_response.txt",
                "readme.md",
            ]:
                with open(
                    os.path.join(responses_dir, filename), "w", encoding="utf-8"
                ) as f:
                    f.write("test content")

            assert find_latest_session(temp_dir, "claude") is None

    def test_find_latest_response_file_mixed_valid_invalid(self) -> None:
        """Test file discovery ignores invalid files and selects latest valid file."""
        with tempfile.TemporaryDirectory() as temp_dir:
            test_files = self.VALID_TIMESTAMPS + self.INVALID_FILES
            self._create_test_files_in_temp_dir(temp_dir, test_files)

            result = find_latest_session(temp_dir, "claude")

            expected_path = os.path.join(
                temp_dir, RESPONSES_SUBDIR, "response_2025-09-19T14-30-25.json"
            )
            assert result == expected_path

            assert os.path.exists(result)
            with open(result, encoding="utf-8") as f:
                data = json.load(f)
                assert data["filename"] == "response_2025-09-19T14-30-25.json"

    def test_find_latest_response_file_invalid_datetime_values(self) -> None:
        """Test strict validation rejects files with invalid date/time values."""
        with tempfile.TemporaryDirectory() as temp_dir:
            invalid_files = [
                "response_2025-13-45T99-99-99.json",  # Invalid month, day, hour, minute, second
                "response_2025-00-01T12-00-00.json",  # Invalid month (0)
                "response_2025-12-32T12-00-00.json",  # Invalid day (32)
                "response_2025-12-01T25-00-00.json",  # Invalid hour (25)
                "response_2025-12-01T12-61-00.json",  # Invalid minute (61)
                "response_2025-12-01T12-00-61.json",  # Invalid second (61)
            ]
            self._create_test_files_in_temp_dir(temp_dir, invalid_files)

            assert find_latest_session(temp_dir, "claude") is None

    def test_find_latest_response_file_only_invalid_files_remain(self) -> None:
        """Test behavior when valid files are removed leaving only invalid ones."""
        with tempfile.TemporaryDirectory() as temp_dir:
            valid = [
                "response_2025-09-19T14-30-22.json",
                "response_2025-09-19T14-30-25.json",
            ]
            self._create_test_files_in_temp_dir(
                temp_dir, valid + ["response_abc_2025.json", "other_file.json"]
            )

            result = find_latest_session(temp_dir, "claude")
            assert result is not None
            assert "response_2025-09-19T14-30-25.json" in result

            for filename in valid:
                os.remove(os.path.join(temp_dir, RESPONSES_SUBDIR, filename))

            assert find_latest_session(temp_dir, "claude") is None

    def test_find_latest_response_file_lexicographic_sorting(self) -> None:
        """Test that files are sorted lexicographically to find the latest timestamp."""
        with tempfile.TemporaryDirectory() as temp_dir:
            test_files = [
                "response_2025-09-20T10-00-00.json",  # Later date
                "response_2025-09-19T23-59-59.json",  # Earlier date, later time
                "response_2025-09-20T09-59-59.json",  # Later date, earlier time
                "response_2025-09-20T10-00-01.json",  # Latest overall (expected result)
            ]
            self._create_test_files_in_temp_dir(temp_dir, test_files)

            result = find_latest_session(temp_dir, "claude")

            expected_path = os.path.join(
                temp_dir, RESPONSES_SUBDIR, "response_2025-09-20T10-00-01.json"
            )
            assert result == expected_path

            with open(result, encoding="utf-8") as f:
                data = json.load(f)
                assert data["filename"] == "response_2025-09-20T10-00-01.json"

    def test_find_latest_response_file_user_feedback_message(
        self,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The selected file is reported at OUTPUT level, never on stdout."""
        with tempfile.TemporaryDirectory() as temp_dir:
            self._create_test_files_in_temp_dir(temp_dir, self.VALID_TIMESTAMPS)

            with caplog.at_level(logging.DEBUG):
                result = find_latest_session(temp_dir, "claude")

            assert result is not None
            assert "response_2025-09-19T14-30-25.json" in result

            output_messages = [
                r.getMessage() for r in caplog.records if r.levelno == OUTPUT
            ]
            assert output_messages == [
                "Continuing from previous session: response_2025-09-19T14-30-25.json"
            ]
            assert capsys.readouterr().out == ""


class TestFindLatestSessionProvider:
    """find_latest_session returns the newest file of the requested provider."""

    def test_each_provider_gets_its_own_newest_file(self, tmp_path: Path) -> None:
        """Files of other providers are passed over, even when newer."""
        _write_response(tmp_path, "response_2025-01-01T10-00-00.json", "claude")
        claude_newest = _write_response(
            tmp_path, "response_2025-01-01T10-00-01.json", "claude"
        )
        copilot_newest = _write_response(
            tmp_path, "response_2025-01-01T10-00-02.json", "copilot"
        )
        langchain_newest = _write_response(
            tmp_path, "response_2025-01-01T10-00-03.json", "langchain"
        )

        assert find_latest_session(tmp_path, "claude") == claude_newest
        assert find_latest_session(tmp_path, "copilot") == copilot_newest
        assert find_latest_session(tmp_path, "langchain") == langchain_newest

    def test_newest_file_with_null_session_id_is_returned(self, tmp_path: Path) -> None:
        """A newest file without a session id still wins over older ones."""
        _write_response(tmp_path, "response_2025-01-01T10-00-00.json", "claude")
        newest = _write_response(
            tmp_path, "response_2025-01-01T10-00-01.json", "claude", session_id=None
        )

        assert find_latest_session(tmp_path, "claude") == newest

    @pytest.mark.parametrize(
        "content",
        [
            "not json {",
            json.dumps([1, 2, 3]),
            json.dumps({"prompt": "no response_data"}),
            json.dumps({"response_data": "not a dict"}),
            json.dumps({"response_data": {"session_id": "no-provider"}}),
            json.dumps({"response_data": {"provider": 42}}),
        ],
    )
    def test_files_without_readable_provider_are_skipped(
        self, tmp_path: Path, content: str
    ) -> None:
        """Invalid JSON or a missing response_data.provider skips the file."""
        older = _write_response(tmp_path, "response_2025-01-01T10-00-00.json")
        newer = os.path.join(
            _responses_dir(tmp_path), "response_2025-01-01T10-00-01.json"
        )
        with open(newer, "w", encoding="utf-8") as f:
            f.write(content)

        assert find_latest_session(tmp_path, "claude") == older

    def test_unreadable_file_is_skipped(self, tmp_path: Path) -> None:
        """A file that cannot be opened is skipped."""
        older = _write_response(tmp_path, "response_2025-01-01T10-00-00.json")
        # A directory with a valid response name cannot be opened as a file
        os.makedirs(
            os.path.join(_responses_dir(tmp_path), "response_2025-01-01T10-00-01.json")
        )

        assert find_latest_session(tmp_path, "claude") == older

    def test_no_file_of_provider_returns_none(self, tmp_path: Path) -> None:
        """Only files of other providers → None."""
        _write_response(tmp_path, "response_2025-01-01T10-00-00.json", "langchain")
        _write_response(tmp_path, "response_2025-01-01T10-00-01.json", "copilot")

        assert find_latest_session(tmp_path, "claude") is None
