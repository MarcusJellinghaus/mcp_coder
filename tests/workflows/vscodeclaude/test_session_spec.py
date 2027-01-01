"""Round-trip tests for SessionSpec write/read helpers."""

import json
from pathlib import Path

from mcp_coder.workflows.vscodeclaude.types import (
    SESSION_SPEC_FILENAME,
    SessionSpec,
    read_session_spec,
    write_session_spec,
)


def _make_spec(commands: list[str]) -> SessionSpec:
    return SessionSpec(
        issue_number=123,
        title="Fix the bug",
        repo="owner/repo",
        status="status-07:code-review",
        issue_url="https://github.com/owner/repo/issues/123",
        emoji="🔧",
        commands=commands,
        timeout=300,
        mcp_config=".mcp.json",
        mcp_coder_install_path="/coord",
        is_intervention=False,
    )


class TestSessionSpecRoundTrip:
    """SessionSpec survives write_session_spec -> read_session_spec unchanged."""

    def test_round_trip_multi_commands(self, tmp_path: Path) -> None:
        """A multi-command spec round-trips exactly."""
        spec = _make_spec(["mcp-coder implement", "mcp-coder commit"])
        write_session_spec(tmp_path, spec)
        assert read_session_spec(tmp_path) == spec

    def test_round_trip_empty_commands(self, tmp_path: Path) -> None:
        """A spec with no commands round-trips exactly."""
        spec = _make_spec([])
        write_session_spec(tmp_path, spec)
        loaded = read_session_spec(tmp_path)
        assert loaded == spec
        assert loaded.commands == []

    def test_round_trip_single_command(self, tmp_path: Path) -> None:
        """A single-command spec round-trips exactly."""
        spec = _make_spec(["mcp-coder implement"])
        write_session_spec(tmp_path, spec)
        assert read_session_spec(tmp_path) == spec

    def test_round_trip_intervention_flag(self, tmp_path: Path) -> None:
        """The intervention flag round-trips as True."""
        spec = SessionSpec(
            issue_number=1,
            title="Intervene",
            repo="owner/repo",
            status="status-99:blocked",
            issue_url="https://github.com/owner/repo/issues/1",
            emoji="⚠️",
            commands=[],
            timeout=600,
            mcp_config=".mcp.linux.json",
            mcp_coder_install_path="/coord",
            is_intervention=True,
        )
        write_session_spec(tmp_path, spec)
        loaded = read_session_spec(tmp_path)
        assert loaded == spec
        assert loaded.is_intervention is True

    def test_round_trip_without_issue(self, tmp_path: Path) -> None:
        """A repo session spec without an issue keeps ``issue_number=None``."""
        spec = SessionSpec(
            issue_number=None,
            title="",
            repo="coder",
            status="",
            issue_url="https://github.com/owner/coder",
            emoji="📋",
            commands=[],
            timeout=300,
            mcp_config=".mcp.json",
            mcp_coder_install_path="/coord",
            is_intervention=False,
        )
        write_session_spec(tmp_path, spec)
        loaded = read_session_spec(tmp_path)
        assert loaded == spec
        assert loaded.issue_number is None


class TestSessionSpecStaleKeys:
    """A spec JSON left behind by an older launcher still loads."""

    def test_unknown_key_is_ignored(self, tmp_path: Path) -> None:
        """A key this refactor retired does not break read_session_spec."""
        spec = _make_spec(["cmd"])
        path = write_session_spec(tmp_path, spec)
        data = json.loads(path.read_text(encoding="utf-8"))
        data["a_field_retired_by_a_later_version"] = "/coord/tools/legacy-script"
        path.write_text(json.dumps(data), encoding="utf-8")

        assert read_session_spec(tmp_path) == spec

    def test_skip_github_install_key_is_ignored(self, tmp_path: Path) -> None:
        """Session folders on disk carry ``skip_github_install``; they still load."""
        spec = _make_spec(["cmd"])
        path = write_session_spec(tmp_path, spec)
        data = json.loads(path.read_text(encoding="utf-8"))
        data["skip_github_install"] = False
        path.write_text(json.dumps(data), encoding="utf-8")

        assert read_session_spec(tmp_path) == spec


class TestSessionSpecFile:
    """The persisted file has the expected name and holds valid JSON."""

    def test_write_returns_expected_path(self, tmp_path: Path) -> None:
        """write_session_spec returns the path to the named JSON file."""
        spec = _make_spec(["cmd"])
        path = write_session_spec(tmp_path, spec)
        assert path == tmp_path / SESSION_SPEC_FILENAME
        assert path.name == ".vscodeclaude_session.json"

    def test_file_contains_valid_json(self, tmp_path: Path) -> None:
        """The written file parses as JSON with the spec's fields."""
        spec = _make_spec(["cmd"])
        path = write_session_spec(tmp_path, spec)
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["issue_number"] == 123
        assert data["commands"] == ["cmd"]
        assert data["mcp_config"] == ".mcp.json"
