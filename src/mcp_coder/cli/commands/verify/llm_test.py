"""LLM TEST section of the verify command."""

import datetime
import logging
from pathlib import Path
from typing import Any, cast

from ....llm.error_summary import summarize_exception
from ....llm.providers.claude.claude_mcp_guard import (
    MCP_NEEDS_AUTH_STATUS,
    find_exposed_mcp_tools,
    find_fatal_mcp_servers,
    find_unavailable_mcp_servers,
)
from ....utils.verify_render import STATUS_SYMBOLS, Line, Row, SectionBuilder, hint_row
from .probes import VerifyProbes

logger = logging.getLogger(__name__)


def _format_tools_exposed_section(
    system_message: dict[str, Any] | None,
    symbols: dict[str, str],
) -> list[Line]:
    """Build the "Tools exposed to model" row(s).

    Reads the init event captured by the Claude provider and reports how many
    ``mcp__*`` tools were actually exposed to the model, mirroring the runtime
    guard's status classification.

    Args:
        system_message: The init ``system`` event (``raw_response["system"]``),
            or None when no init event was captured.
        symbols: Dict with 'success', 'failure', 'warning' keys.

    Returns:
        The rows. The marker mirrors the runtime guard:
          - success -> connected with >=1 tool exposed
          - warning -> a server is pending, or no init event was captured
          - failure -> a server is fatal (failed/unknown) OR
            connected-but-0-tools

        ``needs-auth`` servers (unauthenticated claude.ai account connectors)
        are excluded from the health assessment: needs-auth-only yields the
        same outcome as all-connected (subject to the 0-tools check), with
        the connectors listed on an extra labeled info line.
    """
    label = "Tools exposed to model"
    if system_message is None:
        return [Row(label, symbols["warning"], "unavailable (no init event)")]
    guard_msg = cast(Any, system_message)
    fatal = find_fatal_mcp_servers(guard_msg)
    unavailable = find_unavailable_mcp_servers(guard_msg)
    needs_auth = {k: v for k, v in unavailable.items() if v == MCP_NEEDS_AUTH_STATUS}
    pending = {
        k: v for k, v in unavailable.items() if k not in fatal and k not in needs_auth
    }
    tools = find_exposed_mcp_tools(guard_msg)
    names = [
        str(s["name"])
        for s in system_message.get("mcp_servers") or []
        if isinstance(s, dict) and s.get("name")
    ]

    marker: str
    value: str
    hint: str | None = None
    if fatal:
        marker, value = symbols["failure"], f"{len(tools)} ({fatal})"
        hint = "-> check the MCP server logs / the MCP config file"
    elif pending:
        marker, value = symbols["warning"], f"{len(tools)} (pending: {sorted(pending)})"
    elif not tools:
        marker, value = symbols["failure"], "0 tools exposed"
        hint = (
            "-> server connected but exposed 0 tools; "
            "check 'alwaysLoad' in the MCP config file"
        )
    else:
        marker, value = symbols["success"], f"{len(tools)} ({', '.join(names)})"

    lines: list[Line] = [Row(label, marker, value)]
    if hint is not None:
        lines.append(hint_row(hint))
    if needs_auth:
        note = (
            "-> unauthenticated account connector(s), "
            f"not part of health assessment: {sorted(needs_auth)}"
        )
        lines.append(hint_row(note))
    return lines


def _failure_category(exc: Exception) -> str:
    """Name a test-prompt failure; only connection errors are classified.

    Args:
        exc: The exception the test prompt raised.

    Returns:
        A short category for the ``FAILED (…)`` row.
    """
    if not isinstance(exc, (OSError, ConnectionError)):
        return summarize_exception(exc)
    try:
        from ....llm.providers.langchain._exceptions import (  # noqa: PLC0415  # provider loading
            classify_connection_error,
            format_diagnostics,
        )
    except ImportError:
        return "Connection error"
    category = classify_connection_error(exc)
    logger.debug("Connection diagnostics:\n%s", format_diagnostics(exc))
    return category


def _test_prompt_rows(
    project_dir: Path,
    active_provider: str,
    mcp_config: str | None,
    env_vars: dict[str, str],
    settings_file: str | None,
    probes: VerifyProbes,
) -> list[Line]:
    """Send the test prompt and build its rows.

    ``inject_prompts=True`` makes ``prompt_llm`` load the prompts, so the
    request carries the same merged system + project prompt a real run sends.

    Args:
        project_dir: Directory the LLM runs in.
        active_provider: The resolved LLM provider.
        mcp_config: Resolved ``.mcp.json`` path, or None.
        env_vars: MCP_CODER_* variables for the LLM environment.
        settings_file: Claude ``--settings`` file, or None.
        probes: Supplies ``prompt_llm``.

    Returns:
        The "Test prompt" row, plus the tools-exposed rows for Claude or a
        debug hint on failure.
    """
    symbols = STATUS_SYMBOLS
    rows: list[Line] = []
    try:
        response = probes.prompt_llm(
            "Reply with OK",
            provider=active_provider,
            timeout=30,
            mcp_config=mcp_config,
            settings_file=settings_file,
            env_vars=env_vars,
            project_dir=str(project_dir),
            inject_prompts=True,
        )
        rows.append(Row("Test prompt", symbols["success"], "responded OK"))
        if active_provider == "claude":
            raw_response = cast(dict[str, Any], response.get("raw_response", {}))
            system_message = raw_response.get("system")
            rows.extend(_format_tools_exposed_section(system_message, symbols))
    except Exception as exc:  # pylint: disable=broad-except
        category = _failure_category(exc)
        rows.append(Row("Test prompt", symbols["failure"], f"FAILED ({category})"))
        logger.debug("Test prompt failure details: %s", exc, exc_info=True)
        rows.append("  Run with --debug for detailed diagnostics.")
    return rows


def print_llm_test_section(
    project_dir: Path,
    active_provider: str,
    mcp_config: str | None,
    env_vars: dict[str, str],
    settings_file: str | None,
    probes: VerifyProbes,
    out: SectionBuilder,
) -> datetime.datetime:
    """Print LLM TEST: the MCP edit smoke test, then the test prompt.

    The section opens before either runs so its header streams while they
    execute.

    Args:
        project_dir: Directory the LLM runs in.
        active_provider: The resolved LLM provider.
        mcp_config: Resolved ``.mcp.json`` path; None skips the smoke test.
        env_vars: MCP_CODER_* variables for the LLM environment.
        settings_file: Claude ``--settings`` file, or None.
        probes: Supplies ``mcp_edit_smoke`` and ``prompt_llm``.
        out: Builder the section is written through.

    Returns:
        The time taken after the smoke test, before the test prompt.
    """
    out.open("LLM TEST")
    if mcp_config:
        out.add(
            probes.mcp_edit_smoke(
                project_dir,
                active_provider,
                mcp_config,
                STATUS_SYMBOLS,
                env_vars=env_vars,
                settings_file=settings_file,
            )
        )
    timestamp = datetime.datetime.now(datetime.UTC)
    out.add(
        *_test_prompt_rows(
            project_dir, active_provider, mcp_config, env_vars, settings_file, probes
        )
    )
    out.close()
    return timestamp
