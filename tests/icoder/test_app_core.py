"""Tests for AppCore — central input routing."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

import mcp_coder.llm.storage.session_storage as session_storage
from mcp_coder.icoder.core.app_core import AppCore
from mcp_coder.icoder.core.command_history import CommandHistory
from mcp_coder.icoder.core.event_log import EventLog
from mcp_coder.icoder.core.types import (
    ClearOutput,
    OutputText,
    Quit,
    ResetSession,
    SendToLLM,
)
from mcp_coder.icoder.env_setup import RuntimeInfo
from mcp_coder.icoder.services.llm_service import FakeLLMService
from mcp_coder.utils.mcp_verification import MCPServerInfo
from tests.icoder.conftest import FAKE_RUNTIME_INFO


def _output_text(response: object) -> str:
    """Join the text of all OutputText actions in a response."""
    actions = getattr(response, "actions", ())
    return "\n".join(a.text for a in actions if isinstance(a, OutputText))


def test_handle_help(app_core: AppCore) -> None:
    """Test /help returns an OutputText action with help text."""
    response = app_core.handle_input("/help")
    assert "/help" in _output_text(response)
    assert not any(isinstance(a, SendToLLM) for a in response.actions)


def test_help_includes_keyboard_shortcuts(app_core: AppCore) -> None:
    """Test /help output contains keyboard shortcuts section."""
    response = app_core.handle_input("/help")
    text = _output_text(response)
    assert "Keyboard shortcuts:" in text
    assert "Insert newline" in text


def test_help_mentions_f2(app_core: AppCore) -> None:
    """Test /help output mentions the F2 detail-view shortcut."""
    response = app_core.handle_input("/help")
    text = _output_text(response)
    assert "F2" in text


def test_app_core_default_tool_display_is_compressed(app_core: AppCore) -> None:
    """AppCore.tool_display defaults to 'compressed'."""
    assert app_core.tool_display == "compressed"


def test_app_core_set_tool_display_changes_value(app_core: AppCore) -> None:
    """set_tool_display updates the tool_display property."""
    app_core.set_tool_display("oneline")
    assert app_core.tool_display == "oneline"


def test_app_core_init_with_tool_display_oneline_sets_field(
    fake_llm: FakeLLMService, event_log: EventLog
) -> None:
    """Constructing AppCore with tool_display='oneline' sets the field."""
    core = AppCore(llm_service=fake_llm, event_log=event_log, tool_display="oneline")
    assert core.tool_display == "oneline"


def test_app_core_set_tool_display_emits_event(
    app_core: AppCore, event_log: EventLog
) -> None:
    """set_tool_display emits a display_mode_changed event with the new tier."""
    app_core.set_tool_display("oneline")
    matching = [e for e in event_log.entries if e.event == "display_mode_changed"]
    assert len(matching) == 1
    assert matching[0].data.get("to") == "oneline"


def test_handle_unknown_command(app_core: AppCore) -> None:
    """Test /unknown returns error."""
    response = app_core.handle_input("/unknown")
    assert "Unknown command" in _output_text(response)


def test_handle_free_text(app_core: AppCore) -> None:
    """Test free text returns a SendToLLM action with the input text."""
    response = app_core.handle_input("hello world")
    assert response.actions == (SendToLLM(text="hello world"),)


def test_handle_clear(app_core: AppCore) -> None:
    """Test /clear returns ClearOutput and ResetSession actions."""
    response = app_core.handle_input("/clear")
    assert response.actions == (ClearOutput(), ResetSession())


def test_handle_quit(app_core: AppCore) -> None:
    """Test /quit returns a Quit action."""
    response = app_core.handle_input("/quit")
    assert response.actions == (Quit(),)


def test_handle_empty_input(app_core: AppCore) -> None:
    """Test empty input returns empty Response."""
    response = app_core.handle_input("")
    assert response.actions == ()


def test_handle_whitespace_input(app_core: AppCore) -> None:
    """Test whitespace-only input returns empty Response."""
    response = app_core.handle_input("   ")
    assert response.actions == ()


def test_stream_llm(app_core: AppCore) -> None:
    """Test stream_llm yields events from LLM service."""
    events = list(app_core.stream_llm("hello"))
    assert any(e["type"] == "text_delta" for e in events)
    assert events[-1]["type"] == "done"


def test_event_log_command(app_core: AppCore, event_log: EventLog) -> None:
    """Test event log records input_received for commands."""
    app_core.handle_input("/help")
    events = event_log.entries
    assert any(e.event == "input_received" for e in events)
    assert any(e.event == "command_matched" for e in events)


def test_event_log_free_text(app_core: AppCore, event_log: EventLog) -> None:
    """Test event log records input_received for free text."""
    app_core.handle_input("hello")
    events = event_log.entries
    assert any(e.event == "input_received" for e in events)


def test_event_log_llm_stream(app_core: AppCore, event_log: EventLog) -> None:
    """Test event log records llm_request events during streaming."""
    list(app_core.stream_llm("hello"))
    events = event_log.entries
    assert any(e.event == "llm_request_start" for e in events)
    assert any(e.event == "llm_request_end" for e in events)


def test_empty_input_no_events(app_core: AppCore, event_log: EventLog) -> None:
    """Test empty input does not emit events."""
    app_core.handle_input("")
    assert len(event_log.entries) == 0


def test_session_id(app_core: AppCore) -> None:
    """Test session_id delegates to LLM service."""
    assert app_core.session_id is None


def test_multiple_inputs(app_core: AppCore, event_log: EventLog) -> None:
    """Test state consistency across multiple inputs."""
    app_core.handle_input("/help")
    app_core.handle_input("question")
    list(app_core.stream_llm("question"))
    assert len(event_log.entries) >= 4
    app_core.handle_input("/clear")
    # /clear rotates the log → in-memory entries are reset and a fresh
    # session_start event is emitted into the new file.
    assert [e.event for e in event_log.entries] == ["session_start"]


def test_runtime_info_none_by_default(app_core: AppCore) -> None:
    """Verify runtime_info is None when not provided."""
    assert app_core.runtime_info is None


def test_runtime_info_injected(fake_llm: FakeLLMService, event_log: EventLog) -> None:
    """Create AppCore with a RuntimeInfo instance, verify property returns it."""
    info = RuntimeInfo(
        mcp_coder_version="1.0.0",
        mcp_coder_utils_version="1.0.0",
        python_version="3.12.0",
        claude_code_version="1.2.3",
        tool_env_path="/tool",
        project_venv_path="/proj/.venv",
        project_dir="/proj",
        env_vars={"MCP_CODER_VENV_PATH": "/tool/bin"},
        mcp_servers=[
            MCPServerInfo(name="srv", path=Path("/fake/srv"), version="1.0"),
        ],
    )
    core = AppCore(llm_service=fake_llm, event_log=event_log, runtime_info=info)
    assert core.runtime_info is info
    assert core.runtime_info.mcp_coder_version == "1.0.0"


def test_command_history_survives_clear(app_core: AppCore) -> None:
    """command_history persists across /clear — entries are not lost."""
    app_core.command_history.add("first")
    app_core.command_history.add("second")
    app_core.handle_input("/clear")
    # History should still recall entries added before /clear
    assert app_core.command_history.up("") == "second"
    assert app_core.command_history.up("second") == "first"


def test_command_history_property(app_core: AppCore) -> None:
    """AppCore exposes a CommandHistory instance."""
    assert isinstance(app_core.command_history, CommandHistory)


def test_clear_resets_session(
    event_log: EventLog,
) -> None:
    """Test /clear resets the LLM session (session_id becomes None)."""
    fake_llm = FakeLLMService(
        responses=[
            [
                {"type": "text_delta", "text": "hello"},
                {"type": "done", "session_id": "sess-123"},
            ]
        ]
    )
    core = AppCore(llm_service=fake_llm, event_log=event_log)
    # Stream to populate session_id
    list(core.stream_llm("hi"))
    assert fake_llm.session_id == "sess-123"

    # /clear should reset session
    core.handle_input("/clear")
    assert fake_llm.session_id is None


def test_clear_does_not_emit_session_reset_event(
    app_core: AppCore, event_log: EventLog
) -> None:
    """Test /clear no longer emits a session_reset event (rotation replaces it)."""
    app_core.handle_input("/clear")
    assert not any(e.event == "session_reset" for e in event_log.entries)


def test_clear_rotates_event_log(fake_llm: FakeLLMService, tmp_path: Path) -> None:
    """/clear rotates the event log, producing a new JSONL file."""
    with EventLog(logs_dir=tmp_path) as log:
        core = AppCore(llm_service=fake_llm, event_log=log)
        initial_path = log.current_path
        core.handle_input("/clear")
        assert log.current_path != initial_path
        jsonl_files = sorted(tmp_path.glob("icoder_*.jsonl"))
        assert len(jsonl_files) == 2


def test_emit_after_clear_writes_to_new_file(
    fake_llm: FakeLLMService, tmp_path: Path
) -> None:
    """After /clear, new emits land in the rotated file, not the previous one."""
    with EventLog(logs_dir=tmp_path) as log:
        core = AppCore(llm_service=fake_llm, event_log=log)
        old_path = log.current_path
        core.handle_input("/clear")
        new_path = log.current_path
        core.handle_input("x")

    old_content = old_path.read_text(encoding="utf-8")
    new_content = new_path.read_text(encoding="utf-8")
    assert '"text": "x"' in new_content
    assert '"text": "x"' not in old_content


def test_non_reset_command_does_not_rotate(
    app_core: AppCore, event_log: EventLog
) -> None:
    """/help (non-reset) leaves current_path unchanged."""
    initial_path = event_log.current_path
    app_core.handle_input("/help")
    assert event_log.current_path == initial_path


def test_clear_still_invokes_reset_session(
    event_log: EventLog,
) -> None:
    """Test /clear still calls llm_service.reset_session() on the service."""
    fake_llm = FakeLLMService(
        responses=[
            [
                {"type": "text_delta", "text": "hello"},
                {"type": "done", "session_id": "sess-xyz"},
            ]
        ]
    )
    core = AppCore(llm_service=fake_llm, event_log=event_log)
    list(core.stream_llm("hi"))
    assert fake_llm.session_id == "sess-xyz"

    core.handle_input("/clear")
    assert fake_llm.session_id is None


def test_stream_llm_stores_response(
    fake_llm: FakeLLMService,
    event_log: EventLog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """stream_llm() auto-stores response via store_session into the project dir."""
    stored_calls: list[tuple[object, str, dict[str, object]]] = []

    def fake_store(response_data: object, prompt: str, **kwargs: object) -> str:
        stored_calls.append((response_data, prompt, kwargs))
        return "/fake/path.json"

    monkeypatch.setattr(
        "mcp_coder.icoder.core.app_core.store_session",
        fake_store,
    )
    core = AppCore(
        llm_service=fake_llm, event_log=event_log, runtime_info=FAKE_RUNTIME_INFO
    )
    events = list(core.stream_llm("hello"))
    assert len(events) > 0
    assert len(stored_calls) == 1
    response_data, prompt, kwargs = stored_calls[0]
    assert prompt == "hello"
    assert isinstance(response_data, dict)
    assert response_data["provider"] == "claude"
    assert kwargs["project_dir"] == FAKE_RUNTIME_INFO.project_dir


def test_stream_llm_passes_log_file_path_to_store_session(
    fake_llm: FakeLLMService,
    event_log: EventLog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """stream_llm() passes the current event-log path to store_session."""
    captured_kwargs: dict[str, object] = {}

    def fake_store(response_data: object, prompt: str, **kwargs: object) -> str:
        captured_kwargs.update(kwargs)
        return "/fake/path.json"

    monkeypatch.setattr(
        "mcp_coder.icoder.core.app_core.store_session",
        fake_store,
    )
    core = AppCore(
        llm_service=fake_llm, event_log=event_log, runtime_info=FAKE_RUNTIME_INFO
    )
    list(core.stream_llm("hello"))
    assert captured_kwargs.get("log_file_path") == str(event_log.current_path)
    assert captured_kwargs["project_dir"] == FAKE_RUNTIME_INFO.project_dir


def test_stream_llm_without_runtime_info_does_not_store(
    app_core: AppCore,
    event_log: EventLog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No runtime_info -> no project dir to store into; the turn still ends."""
    stored_calls: list[object] = []

    def fake_store(*args: object, **kwargs: object) -> str:
        stored_calls.append(args)
        return "/fake/path.json"

    monkeypatch.setattr(
        "mcp_coder.icoder.core.app_core.store_session",
        fake_store,
    )
    list(app_core.stream_llm("hello"))
    assert stored_calls == []
    assert any(e.event == "llm_request_end" for e in event_log.entries)


def test_stream_llm_stores_into_project_dir_not_cwd(
    fake_llm: FakeLLMService,
    event_log: EventLog,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real store writes under runtime_info.project_dir, whatever the cwd."""
    monkeypatch.setattr(
        "mcp_coder.icoder.core.app_core.store_session",
        session_storage.store_session,
    )
    proj = tmp_path / "proj"
    proj.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    core = AppCore(
        llm_service=fake_llm,
        event_log=event_log,
        runtime_info=replace(FAKE_RUNTIME_INFO, project_dir=str(proj)),
    )

    list(core.stream_llm("hello"))

    stored = list((proj / ".mcp-coder" / "responses").iterdir())
    assert len(stored) == 1
    data = json.loads(stored[0].read_text(encoding="utf-8"))
    assert data["metadata"]["working_directory"] == str(proj)
    assert data["response_data"]["provider"] == "claude"
    assert list(elsewhere.iterdir()) == []


def test_prompt_color_default(app_core: AppCore) -> None:
    """Default prompt color is the grey default."""
    assert app_core.prompt_color == "#666666"


def test_set_prompt_color_and_get(app_core: AppCore) -> None:
    """set_prompt_color updates the prompt_color property."""
    assert app_core.set_prompt_color("red") is None
    assert app_core.prompt_color == "#ef4444"


def test_set_prompt_color_invalid_preserves_current(app_core: AppCore) -> None:
    """Invalid color keeps the previous value."""
    app_core.set_prompt_color("red")
    error = app_core.set_prompt_color("notacolor")
    assert error is not None
    assert app_core.prompt_color == "#ef4444"


def test_user_typed_skill_dispatches_and_invokes(app_core: AppCore) -> None:
    """A user-typed /skill routed via handle_input dispatches and invokes it."""
    from mcp_coder.icoder.skills import ClaudeSkill, register_skill_commands

    skill = ClaudeSkill(
        name="issue_update",
        description="Update an issue",
        prompt_template="Update issue $ARGUMENTS",
    )
    register_skill_commands(app_core.registry, [skill], "langchain")

    response = app_core.handle_input("/issue_update 5")

    assert response.actions == (
        SendToLLM(text="Update issue 5", skill_name="issue_update"),
    )


def test_handle_input_returns_send_to_llm_with_override(app_core: AppCore) -> None:
    """A command's SendToLLM(text=...) override is preserved through dispatch."""
    from mcp_coder.icoder.core.types import Command, Response

    app_core.registry.add_command(
        Command(
            name="/skill_test",
            description="test skill",
            handler=lambda args: Response(actions=(SendToLLM(text="override"),)),
        )
    )
    response = app_core.handle_input("/skill_test")
    assert response.actions == (SendToLLM(text="override"),)


def test_handle_input_resolves_empty_send_to_llm_to_input(app_core: AppCore) -> None:
    """A command's SendToLLM(text="") resolves to the original user input."""
    from mcp_coder.icoder.core.types import Command, Response

    app_core.registry.add_command(
        Command(
            name="/passthrough",
            description="passthrough skill",
            handler=lambda args: Response(actions=(SendToLLM(text=""),)),
        )
    )
    response = app_core.handle_input("/passthrough foo bar")
    assert response.actions == (SendToLLM(text="/passthrough foo bar"),)


def test_handle_input_preserves_skill_name_across_reconstruction(
    app_core: AppCore,
) -> None:
    """SendToLLM.skill_name survives handle_input's reconstruction.

    A skill command that yields ``SendToLLM(text="", skill_name=...)`` must
    keep ``skill_name`` intact while ``text`` resolves to the original user
    input.
    """
    from mcp_coder.icoder.core.types import Command, Response

    app_core.registry.add_command(
        Command(
            name="/tooled",
            description="tooled skill",
            handler=lambda args: Response(
                actions=(SendToLLM(text="", skill_name="tooled"),)
            ),
        )
    )
    response = app_core.handle_input("/tooled do it")
    assert response.actions == (SendToLLM(text="/tooled do it", skill_name="tooled"),)


def test_stream_events_logged(event_log: EventLog) -> None:
    """stream_llm() logs stream events (except raw_line) to the event log."""
    fake_llm = FakeLLMService(
        responses=[
            [
                {"type": "text_delta", "text": "hello"},
                {"type": "tool_use_start", "name": "read_file"},
                {"type": "tool_result", "output": "content"},
                {"type": "done", "usage": {"input_tokens": 10, "output_tokens": 5}},
            ]
        ]
    )
    core = AppCore(llm_service=fake_llm, event_log=event_log)
    list(core.stream_llm("hello"))

    stream_entries = [e for e in event_log.entries if e.event == "stream_event"]
    logged_types = [e.data.get("type") for e in stream_entries]
    assert "text_delta" in logged_types
    assert "tool_use_start" in logged_types
    assert "tool_result" in logged_types
    assert "done" in logged_types


def test_raw_line_events_not_logged(event_log: EventLog) -> None:
    """raw_line events are excluded from stream_event logging."""
    fake_llm = FakeLLMService(
        responses=[
            [
                {"type": "raw_line", "line": "some raw output"},
                {"type": "text_delta", "text": "hello"},
                {"type": "done"},
            ]
        ]
    )
    core = AppCore(llm_service=fake_llm, event_log=event_log)
    list(core.stream_llm("hello"))

    stream_entries = [e for e in event_log.entries if e.event == "stream_event"]
    logged_types = [e.data.get("type") for e in stream_entries]
    assert "text_delta" in logged_types
    assert "raw_line" not in logged_types
