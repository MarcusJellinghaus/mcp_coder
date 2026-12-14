"""Streaming implementation for Claude Code CLI.

This module provides the streaming variant of the Claude Code CLI interface,
yielding StreamEvents as each NDJSON line arrives from the subprocess.

Extracted from claude_code_cli.py to keep file sizes manageable.
"""

import logging
import os
from collections.abc import Iterator, Sequence
from pathlib import Path

from ....utils.subprocess_runner import CommandOptions, CommandResult
from ....utils.subprocess_streaming import stream_subprocess
from ...claude_settings import raise_if_overridden
from ...types import StreamEvent
from .claude_cli_failure import build_cli_failure
from .claude_code_cli import (
    _find_claude_executable,
    build_cli_command,
    format_stream_json_input,
)
from .claude_code_cli_log_paths import get_stream_log_path
from .claude_mcp_guard import (
    MCP_NEEDS_AUTH_STATUS,
    McpServersUnavailableError,
    StreamMessage,
    find_fatal_mcp_servers,
    find_unavailable_mcp_servers,
    load_mcp_server_names,
    parse_stream_json_line,
)

logger = logging.getLogger(__name__)

__all__ = [
    "ask_claude_code_cli_stream",
]


def _map_stream_message_to_event(msg: StreamMessage) -> Iterator[StreamEvent]:
    """Map a parsed StreamMessage to zero or more StreamEvents.

    Args:
        msg: Parsed NDJSON message from Claude CLI.

    Yields:
        StreamEvent dicts derived from the message content blocks.
    """
    msg_type = msg.get("type", "")

    if msg_type == "assistant":
        message_data = msg.get("message", {})
        content_blocks = message_data.get("content", [])
        # API-error assistant blocks repeat the final result text, which the
        # post-loop error event already reports; streaming it would print twice.
        is_api_error = bool(msg.get("is_api_error_message"))
        for block in content_blocks:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            if block_type == "text":
                if is_api_error:
                    continue
                yield {"type": "text_delta", "text": block.get("text", "")}
            elif block_type == "tool_use":
                yield {
                    "type": "tool_use_start",
                    "name": block.get("name", ""),
                    "args": block.get("input", {}),
                }
            elif block_type == "tool_result":
                yield {
                    "type": "tool_result",
                    "name": block.get("name", ""),
                    "output": block.get("content", ""),
                    "is_error": block.get("is_error", False),
                }
    elif msg_type == "result":
        yield {
            "type": "done",
            "session_id": msg.get("session_id"),
            "usage": msg.get("usage", {}),
            "cost_usd": msg.get("total_cost_usd"),
            # Carry the final result text so the assembler can reproduce the
            # blocking-path fallback (used only when no assistant text is seen).
            "result": msg.get("result"),
        }


def ask_claude_code_cli_stream(  # noqa: C901  # complexity baseline, #1844 section C
    question: str,
    session_id: str | None = None,
    timeout: int = 30,
    env_vars: dict[str, str] | None = None,
    cwd: str | None = None,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    logs_dir: str | None = None,
    branch_name: str | None = None,
    append_system_prompt: str | None = None,
    system_prompt_replace: str | None = None,
    bash_grants: Sequence[str] | None = None,
) -> Iterator[StreamEvent]:
    """Stream Claude CLI responses as events.

    Same parameters as ask_claude_code_cli(). Instead of returning a single
    LLMResponseDict, yields StreamEvent dicts as each NDJSON line arrives
    from the Claude CLI subprocess.

    The ``settings_file`` parameter, when provided, is forwarded via ``--settings``
    to override matching keys in cwd-discovered Claude settings for the session.

    ``bash_grants``: exact ``Bash(...)`` grants; enables the Bash tool only when
    non-empty.

    Yields:
        StreamEvent dicts: text_delta, tool_use_start, tool_result, done, error,
        raw_line, system (the init message payload). At most one error event is
        yielded, after the stream ends: ``inactivity_timeout`` when the process
        timed out, otherwise (on a non-zero exit or ``is_error`` on the final
        ``result`` message) one built by ``build_cli_failure`` with ``reason``
        ``auth`` | ``result_error`` (exit 0) | ``nonzero_exit``, plus
        ``return_code`` and ``message``. Assistant text blocks flagged
        ``is_api_error_message`` yield no text_delta.

    Raises:
        ValueError: If the question is empty/whitespace, timeout is not
            positive, or ``mcp_config`` is set but missing/unreadable/malformed
            (raised before the subprocess launches).
        McpServersUnavailableError: If the init event reports a configured MCP
            server that did not reach ``connected`` status; aborted before any
            assistant content is yielded. With ``mcp_config`` set, only servers
            listed in that file's ``mcpServers`` can trigger this abort; other
            servers (e.g. account-level connectors) are logged and ignored.
        ClaudeSettingsEnvError: If a Claude settings file read for ``cwd``
            (managed, ``settings_file``, project or user) sets a guarded
            launcher variable in its ``env`` block; raised on the first
            ``next()``, before the subprocess launches.

    The "done" event includes session_id and usage data from the result message.
    The "raw_line" event wraps each raw NDJSON line for json-raw mode consumers.
    """  # noqa: DOC502 - ClaudeSettingsEnvError raised by raise_if_overridden
    if not question or not question.strip():
        raise ValueError("Question cannot be empty or whitespace only")
    if timeout <= 0:
        raise ValueError("Timeout must be a positive number")

    # Positive list for the MCP guard: with an explicit mcp_config, only the
    # servers it lists may abort the session. Parsed before the subprocess
    # launches so an operator error (bad path/JSON) surfaces up front, not
    # mid-stream. None means "no config supplied": guard every listed server.
    configured_servers: set[str] | None = (
        load_mcp_server_names(mcp_config, cwd) if mcp_config else None
    )

    # Claude applies settings ``env`` blocks over the inherited environment, so
    # a guarded key there would point MCP tools at the wrong environment.
    for warning in raise_if_overridden(
        Path(cwd or os.getcwd()),
        settings_file=settings_file,
        env={**os.environ, **(env_vars or {})},
    ):
        logger.warning(warning)

    claude_cmd = _find_claude_executable()
    command = build_cli_command(
        session_id,
        claude_cmd,
        mcp_config,
        use_stream_json=True,
        append_system_prompt=append_system_prompt,
        system_prompt_replace=system_prompt_replace,
        settings_file=settings_file,
        bash_grants=bash_grants,
    )
    stream_file = get_stream_log_path(logs_dir, cwd, branch_name)
    # Announce the stream log path up front so consumers (e.g. the drain-wrapper)
    # can capture it before any subprocess output arrives.
    yield {"type": "stream_file", "path": str(stream_file)}
    input_data = format_stream_json_input(question)
    options = CommandOptions(
        input_data=input_data,
        env=env_vars,
        cwd=cwd,
        env_remove=["CLAUDECODE"],  # Allow nested Claude CLI invocations
    )

    stream = stream_subprocess(command, options, inactivity_timeout_seconds=timeout)
    try:
        log_fh = open(stream_file, "w", encoding="utf-8")  # noqa: SIM115
    except OSError:
        logger.warning(
            "Cannot open stream log %s; continuing without file logging", stream_file
        )
        log_fh = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    saw_system_init = False
    result_msg: StreamMessage | None = None
    with log_fh as log:
        for line in stream:
            log.write(line + "\n")
            log.flush()
            yield {"type": "raw_line", "line": line}
            msg = parse_stream_json_line(line)
            if not msg:
                continue
            if msg.get("type") == "result":
                result_msg = msg
            if msg.get("type") == "system":
                # Surface the init/system message to the assembler so the
                # blocking path can repopulate raw_response["system"] (parity
                # with main). Keep only the init event: later `system` heartbeats
                # (e.g. thinking_tokens) carry no mcp_servers/tools and must not
                # overwrite it, matching _parse_stream_lines. (#998, #1004)
                if msg.get("subtype") == "init" or not saw_system_init:
                    saw_system_init = True
                    yield {"type": "system", "data": dict(msg)}
                # MCP availability guard (matches the blocking path). Abort only
                # on fatal (terminal, non-pending) servers so the model never
                # runs blind on hallucinated tools. Pending servers self-heal
                # within the session via the ToolSearch wait-bridge, so they are
                # tolerated and only logged.
                fatal_servers = find_fatal_mcp_servers(msg)
                if configured_servers is not None:
                    # Scope fatality to the supplied --mcp-config: servers the
                    # operator did not configure (e.g. injected account-level
                    # connectors) must never abort the session.
                    ignored = {
                        name: status
                        for name, status in fatal_servers.items()
                        if name not in configured_servers
                    }
                    fatal_servers = {
                        name: status
                        for name, status in fatal_servers.items()
                        if name in configured_servers
                    }
                    if ignored:
                        logger.info(
                            "Ignoring non-configured MCP server(s) outside "
                            "--mcp-config: %s",
                            ignored,
                        )
                if fatal_servers:
                    detail = ", ".join(
                        f"{name}={status}" for name, status in fatal_servers.items()
                    )
                    mcp_error_msg = (
                        f"MCP servers not available: {detail}. The session started "
                        f"without its configured tools; aborting before the model "
                        f"runs blind. Stream log: {stream_file}"
                    )
                    logger.error(mcp_error_msg)
                    raise McpServersUnavailableError(
                        mcp_error_msg, unavailable_servers=fatal_servers
                    )

                # Fatal servers already aborted above, so any remaining
                # non-connected servers are pending or needs-auth. Log the two
                # groups separately: pending servers self-heal, needs-auth
                # connectors are optional account-level connectors and must not
                # be described as starting.
                non_connected = find_unavailable_mcp_servers(msg)
                pending_servers = {
                    name: status
                    for name, status in non_connected.items()
                    if status != MCP_NEEDS_AUTH_STATUS
                }
                needs_auth_servers = {
                    name: status
                    for name, status in non_connected.items()
                    if status == MCP_NEEDS_AUTH_STATUS
                }
                if pending_servers:
                    logger.info(
                        "MCP server(s) still starting; ToolSearch will wait: %s",
                        pending_servers,
                    )
                if needs_auth_servers:
                    logger.info(
                        "Unauthenticated account connector(s) (not part of "
                        "configured-server health): %s",
                        needs_auth_servers,
                    )
            yield from _map_stream_message_to_event(msg)

    cmd_result: CommandResult = stream.result
    if cmd_result.timed_out:
        yield {
            "type": "error",
            "reason": "inactivity_timeout",
            "timeout": timeout,
            "message": (
                f"LLM inactivity timeout (claude): no output for {timeout}s. "
                "Process terminated. You can retry, or use --timeout to increase the limit."
            ),
        }
    else:
        is_error = bool(result_msg and result_msg.get("is_error"))
        if cmd_result.return_code != 0 or is_error:
            error_msg, reason = build_cli_failure(
                result_msg.get("result") if result_msg else None,
                is_error,
                result_msg.get("subtype") if result_msg else None,
                cmd_result.stderr or "",
                cmd_result.return_code,
            )
            yield {
                "type": "error",
                "reason": reason,
                "return_code": cmd_result.return_code,
                "message": error_msg,
            }
