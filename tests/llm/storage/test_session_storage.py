"""Tests for session storage functionality."""

import json
import os
import tempfile
from pathlib import Path

import pytest

from mcp_coder.llm.storage.session_storage import (
    extract_langchain_session_id,
    extract_session_id,
    langchain_history_exists,
    load_langchain_history,
    require_langchain_history,
    store_langchain_history,
    store_session,
)
from mcp_coder.llm.types import LLMResponseDict


class TestStoreSession:
    """Tests for store_session function."""

    def test_store_session_creates_file(self) -> None:
        """Test that store_session creates a JSON file."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "Hello",
                "session_id": "test-123",
                "provider": "claude",
                "raw_response": {"session_info": {"model": "claude"}},
            }

            store_path = str(tmp_path)
            file_path = store_session(response_data, "Test prompt", store_path)

            # Verify file created
            assert os.path.exists(file_path)
            assert file_path.startswith(store_path)
            assert file_path.endswith(".json")

            # Verify content
            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
                assert data["prompt"] == "Test prompt"
                assert data["response_data"]["text"] == "Hello"

    def test_store_session_with_llm_response_dict(self) -> None:
        """Test store_session with a proper LLMResponseDict."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00.000000",
                "text": "Hello from LLM",
                "session_id": "llm-session-abc",
                "provider": "claude",
                "raw_response": {"session_info": {"model": "claude-sonnet-4"}},
            }

            file_path = store_session(response_data, "Test prompt", tmp_path)

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert data["prompt"] == "Test prompt"
            assert data["response_data"] == response_data
            assert "metadata" in data

    def test_store_session_step_name_filename_format(self) -> None:
        """Test filename format when step_name is provided."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "",
                "session_id": None,
                "provider": "claude",
                "raw_response": {},
            }

            file_path = store_session(
                response_data, "prompt", tmp_path, step_name="step_1"
            )

            filename = os.path.basename(file_path)
            assert filename.endswith("_step_1.json")
            assert not filename.startswith("response_")

    def test_store_session_no_step_name_legacy_format(self) -> None:
        """Test filename format when step_name is not provided."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "",
                "session_id": None,
                "provider": "claude",
                "raw_response": {},
            }

            file_path = store_session(response_data, "prompt", tmp_path)

            filename = os.path.basename(file_path)
            assert filename.startswith("response_")
            assert filename.endswith(".json")

    def test_store_session_branch_name_in_metadata(self) -> None:
        """Test that branch_name appears in metadata when provided."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "",
                "session_id": None,
                "provider": "claude",
                "raw_response": {},
            }

            file_path = store_session(
                response_data, "prompt", tmp_path, branch_name="342-improve-logging"
            )

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert data["metadata"]["branch_name"] == "342-improve-logging"

    def test_store_session_step_name_in_metadata(self) -> None:
        """Test that step_name appears in metadata when provided."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "",
                "session_id": None,
                "provider": "claude",
                "raw_response": {},
            }

            file_path = store_session(
                response_data, "prompt", tmp_path, step_name="step_1"
            )

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert data["metadata"]["step_name"] == "step_1"

    def test_store_session_model_from_raw_response(self) -> None:
        """Test model extraction from raw_response.session_info.model (LLMResponseDict format)."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "response",
                "session_id": "abc",
                "provider": "claude",
                "raw_response": {"session_info": {"model": "claude-sonnet-4-new"}},
            }

            file_path = store_session(response_data, "prompt", tmp_path)

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert data["metadata"]["model"] == "claude-sonnet-4-new"

    def test_store_session_model_fallback_to_provider(self) -> None:
        """Test model falls back to provider field when no session_info.model."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "response",
                "session_id": "abc",
                "provider": "claude-fallback",
                "raw_response": {},
            }

            file_path = store_session(response_data, "prompt", tmp_path)

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert data["metadata"]["model"] == "claude-fallback"

    def test_store_session_no_branch_name_not_in_metadata(self) -> None:
        """Test that branch_name key is absent from metadata when not provided."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "",
                "session_id": None,
                "provider": "claude",
                "raw_response": {},
            }

            file_path = store_session(response_data, "prompt", tmp_path)

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert "branch_name" not in data["metadata"]

    def test_store_session_no_step_name_not_in_metadata(self) -> None:
        """Test that step_name key is absent from metadata when not provided."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "",
                "session_id": None,
                "provider": "claude",
                "raw_response": {},
            }

            file_path = store_session(response_data, "prompt", tmp_path)

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert "step_name" not in data["metadata"]

    def test_store_session_log_file_path_in_metadata(self) -> None:
        """Test that log_file_path appears in metadata when provided."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "",
                "session_id": None,
                "provider": "claude",
                "raw_response": {},
            }

            file_path = store_session(
                response_data, "prompt", tmp_path, log_file_path="/tmp/x.jsonl"
            )

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert data["metadata"]["log_file_path"] == "/tmp/x.jsonl"

    def test_store_session_no_log_file_path_not_in_metadata(self) -> None:
        """Test that log_file_path key is absent from metadata when not provided."""
        with tempfile.TemporaryDirectory() as tmp_path:
            response_data: LLMResponseDict = {
                "version": "1.0",
                "timestamp": "2025-10-02T14:30:00",
                "text": "",
                "session_id": None,
                "provider": "claude",
                "raw_response": {},
            }

            file_path = store_session(response_data, "prompt", tmp_path)

            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            assert "log_file_path" not in data["metadata"]


def _minimal_response() -> LLMResponseDict:
    """Return a minimal response dict for store_session tests."""
    return {
        "version": "1.0",
        "timestamp": "2025-10-02T14:30:00",
        "text": "",
        "session_id": None,
        "provider": "claude",
        "raw_response": {},
    }


class TestStoreSessionProjectDir:
    """Tests for store_session's project_dir parameter."""

    def test_project_dir_sets_folder_and_working_directory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The file lands in the project, not under the shell's folder."""
        project = tmp_path / "proj"
        project.mkdir()
        shell_dir = tmp_path / "shell"
        shell_dir.mkdir()
        monkeypatch.chdir(shell_dir)

        file_path = store_session(_minimal_response(), "prompt", project_dir=project)

        assert Path(file_path).parent == project / ".mcp-coder" / "responses"
        data = json.loads(Path(file_path).read_text(encoding="utf-8"))
        assert data["metadata"]["working_directory"] == str(project)
        assert list(shell_dir.iterdir()) == []

    def test_store_path_wins_over_project_dir(self, tmp_path: Path) -> None:
        """An explicit store_path sets the folder; project_dir the metadata."""
        project = tmp_path / "proj"
        store_dir = tmp_path / "custom"

        file_path = store_session(
            _minimal_response(),
            "prompt",
            store_path=str(store_dir),
            project_dir=project,
        )

        assert Path(file_path).parent == store_dir
        assert not (project / ".mcp-coder").exists()
        data = json.loads(Path(file_path).read_text(encoding="utf-8"))
        assert data["metadata"]["working_directory"] == str(project)

    def test_without_project_dir_working_directory_is_cwd(self, tmp_path: Path) -> None:
        """Without project_dir the metadata keeps the current directory."""
        file_path = store_session(_minimal_response(), "prompt", str(tmp_path))

        data = json.loads(Path(file_path).read_text(encoding="utf-8"))
        assert data["metadata"]["working_directory"] == os.getcwd()


class TestExtractSessionId:
    """Tests for extract_session_id function."""

    def test_extract_session_id_from_detailed_response(self) -> None:
        """Test extracting session ID from LLMResponseDict format."""
        with tempfile.TemporaryDirectory() as tmp_path:
            session_data = {
                "prompt": "Test",
                "response_data": {"session_id": "extracted-id-123"},
            }

            file_path = os.path.join(tmp_path, "test_session.json")
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(session_data, f)

            session_id = extract_session_id(str(file_path))
            assert session_id == "extracted-id-123"

    def test_extract_session_id_file_not_found(self) -> None:
        """Test graceful handling when file doesn't exist."""
        session_id = extract_session_id("/nonexistent/file.json")
        assert session_id is None

    def test_extract_session_id_invalid_json(self) -> None:
        """Test graceful handling of invalid JSON."""
        with tempfile.TemporaryDirectory() as tmp_path:
            file_path = os.path.join(tmp_path, "invalid.json")
            with open(file_path, "w", encoding="utf-8") as f:
                f.write("{ invalid json }")

            session_id = extract_session_id(str(file_path))
            assert session_id is None

    def test_extract_session_id_missing_session_info(self) -> None:
        """Test graceful handling when session_info is missing."""
        with tempfile.TemporaryDirectory() as tmp_path:
            session_data = {
                "prompt": "Test",
                "response_data": {"text": "Response without session info"},
            }

            file_path = os.path.join(tmp_path, "no_session.json")
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(session_data, f)

            session_id = extract_session_id(str(file_path))
            assert session_id is None

    def test_extract_session_id_from_llm_response_dict_format(self) -> None:
        """Test extracting session_id from LLMResponseDict format (response_data.session_id)."""
        with tempfile.TemporaryDirectory() as tmp_path:
            session_data = {
                "prompt": "Test",
                "response_data": {
                    "version": "1.0",
                    "timestamp": "2025-10-02T14:30:00",
                    "text": "response text",
                    "session_id": "llm-dict-session-xyz",
                    "provider": "claude",
                    "raw_response": {},
                },
            }

            file_path = os.path.join(tmp_path, "llm_response.json")
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(session_data, f)

            session_id = extract_session_id(str(file_path))
            assert session_id == "llm-dict-session-xyz"


class TestLangchainSessionStorage:
    """Tests for store_langchain_history / load_langchain_history."""

    def test_store_and_load_roundtrip(self, tmp_path: Path) -> None:
        """Stored messages can be loaded back unchanged."""
        messages = [
            {"role": "human", "content": "Hello"},
            {"role": "ai", "content": "Hi there"},
        ]
        session_id = "test-session-abc"
        store_langchain_history(session_id, messages, base_dir=str(tmp_path))
        loaded = load_langchain_history(session_id, base_dir=str(tmp_path))
        assert loaded == messages

    def test_load_returns_empty_list_when_no_file(self, tmp_path: Path) -> None:
        """Loading a non-existent session returns an empty list."""
        result = load_langchain_history("nonexistent-id", base_dir=str(tmp_path))
        assert result == []

    def test_store_creates_parent_directory(self, tmp_path: Path) -> None:
        """store_langchain_history creates nested directories automatically."""
        base = tmp_path / "deep" / "nested"
        store_langchain_history("sid", [], base_dir=str(base))
        assert (base / "sid.json").exists()

    def test_store_returns_file_path_string(self, tmp_path: Path) -> None:
        """store_langchain_history returns the path it wrote to."""
        path = store_langchain_history("sid", [], base_dir=str(tmp_path))
        assert path.endswith("sid.json")
        assert os.path.isfile(path)

    def test_store_overwrites_existing_session(self, tmp_path: Path) -> None:
        """A second store call replaces the previous history."""
        session_id = "overwrite-test"
        store_langchain_history(
            session_id, [{"role": "human", "content": "v1"}], base_dir=str(tmp_path)
        )
        store_langchain_history(
            session_id, [{"role": "human", "content": "v2"}], base_dir=str(tmp_path)
        )
        loaded = load_langchain_history(session_id, base_dir=str(tmp_path))
        assert loaded == [{"role": "human", "content": "v2"}]

    def test_empty_messages_list_roundtrip(self, tmp_path: Path) -> None:
        """An empty message list is stored and loaded correctly."""
        store_langchain_history("empty-sid", [], base_dir=str(tmp_path))
        assert load_langchain_history("empty-sid", base_dir=str(tmp_path)) == []

    def test_default_path_uses_home_directory(
        self, monkeypatch: object, tmp_path: Path
    ) -> None:
        """Without base_dir, files go under ~/.mcp_coder/sessions/langchain/."""
        monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))  # type: ignore[attr-defined]
        session_id = "home-test"
        store_langchain_history(session_id, [])
        expected = (
            tmp_path / ".mcp_coder" / "sessions" / "langchain" / f"{session_id}.json"
        )
        assert expected.exists()

    def test_require_history_raises_when_file_missing(self, tmp_path: Path) -> None:
        """Requiring an id with no history file names the id and expected path."""
        with pytest.raises(ValueError) as exc_info:
            require_langchain_history("ghost-id", base_dir=str(tmp_path))
        message = str(exc_info.value)
        assert "ghost-id" in message
        assert "ghost-id.json" in message

    def test_require_history_passes_when_file_exists(self, tmp_path: Path) -> None:
        """An empty history file is a valid session - the guard stays silent."""
        store_langchain_history("sid", [], base_dir=str(tmp_path))
        require_langchain_history("sid", base_dir=str(tmp_path))

    def test_history_exists_tracks_the_file_on_disk(self, tmp_path: Path) -> None:
        """The predicate is False until the history file is written."""
        assert not langchain_history_exists("sid", base_dir=str(tmp_path))
        store_langchain_history("sid", [], base_dir=str(tmp_path))
        assert langchain_history_exists("sid", base_dir=str(tmp_path))


class TestExtractLangchainSessionId:
    """Tests for extract_langchain_session_id function."""

    def test_extracts_uuid_from_path(self) -> None:
        """Test extracting session ID (UUID) from file path."""
        result = extract_langchain_session_id(
            "/home/user/.mcp_coder/sessions/langchain/abc-def-123.json"
        )
        assert result == "abc-def-123"

    def test_extracts_from_windows_path(self) -> None:
        """Test extracting session ID from Windows-style path."""
        result = extract_langchain_session_id(
            "C:\\Users\\user\\.mcp_coder\\sessions\\langchain\\my-session.json"
        )
        assert result == "my-session"

    def test_extracts_stem_only(self) -> None:
        """Test that only the filename stem is returned."""
        result = extract_langchain_session_id("/path/to/550e8400.json")
        assert result == "550e8400"

    def test_reads_id_from_stored_response(self, tmp_path: Path) -> None:
        """A stored response yields the id inside it, not the file name."""
        file_path = tmp_path / "response_2025-10-02T14-30-00.json"
        file_path.write_text(
            json.dumps(
                {
                    "prompt": "p",
                    "response_data": {"session_id": "lc-1", "provider": "langchain"},
                }
            ),
            encoding="utf-8",
        )
        assert extract_langchain_session_id(str(file_path)) == "lc-1"

    def test_stored_response_without_id_returns_none(self, tmp_path: Path) -> None:
        """A stored response with a null session id yields None."""
        file_path = tmp_path / "response_2025-10-02T14-30-00.json"
        file_path.write_text(
            json.dumps({"prompt": "p", "response_data": {"session_id": None}}),
            encoding="utf-8",
        )
        assert extract_langchain_session_id(str(file_path)) is None

    def test_history_file_returns_stem(self, tmp_path: Path) -> None:
        """A LangChain history file (JSON list) yields its file name stem."""
        file_path = tmp_path / "hist-id-42.json"
        file_path.write_text(
            json.dumps([{"role": "human", "content": "hi"}]), encoding="utf-8"
        )
        assert extract_langchain_session_id(str(file_path)) == "hist-id-42"

    def test_invalid_json_returns_stem(self, tmp_path: Path) -> None:
        """A file that is not valid JSON yields its file name stem."""
        file_path = tmp_path / "broken-id.json"
        file_path.write_text("{ invalid json }", encoding="utf-8")
        assert extract_langchain_session_id(str(file_path)) == "broken-id"

    def test_other_json_object_returns_stem(self, tmp_path: Path) -> None:
        """A JSON object without response_data yields its file name stem."""
        file_path = tmp_path / "other-id.json"
        file_path.write_text(json.dumps({"foo": "bar"}), encoding="utf-8")
        assert extract_langchain_session_id(str(file_path)) == "other-id"

    def test_missing_file_returns_stem_silently(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A missing file yields its stem and logs nothing above DEBUG."""
        file_path = tmp_path / "missing-id.json"
        with caplog.at_level("DEBUG"):
            result = extract_langchain_session_id(str(file_path))
        assert result == "missing-id"
        assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]
