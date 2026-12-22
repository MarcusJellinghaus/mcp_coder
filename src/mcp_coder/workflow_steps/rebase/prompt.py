"""Regression-fix prompt rendering for the ``mcp-coder rebase`` workflow.

The "Rebase Regression Fix" prompt's check-tool sentence, shell ban and test
filter are filled from the loaded toolkit's ``llm_permissions`` for the
failing request only (``requests=[request]``), so a ``command`` project sees
its granted commands and a Python project its MCP check tools — no switch on
the toolkit name. The dropped-grants check of the test filter compares the
same single-request scope on both sides.
"""

import re
from collections.abc import Sequence
from pathlib import Path

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.utils.toolkit_runner import (
    bash_grants_of,
    get_fragment,
    llm_permissions,
    load_toolkit,
)

_REGRESSION_PROMPT_HEADER = "Rebase Regression Fix"
_REGRESSION_PLACEHOLDERS = re.compile(
    r"\[(check_tools|test_filter|regression_output|fix_text|shell_ban)\]"
)


def _marker_filter_text(
    project_dir: Path, request: str, permissions: Sequence[str]
) -> str:
    """Return the ``[test_filter]`` text: the toolkit's unattended test filter.

    The filter is given only when the failing ``request`` is
    ``test@unattended``. ``permissions`` are that request's permissions only.
    When the toolkit declares ``Bash(`` grants for the same request but
    ``permissions`` has none, the provider dropped them and the LLM cannot
    run the filtered commands, so no instruction is given.

    Returns:
        ``""`` when ``request`` is not ``test@unattended`` (the toolkit is
        not loaded then) or when the Bash grants were dropped; otherwise the
        toolkit's ``check_instructions.unattended`` fragment (``""`` if it
        has none).
    """
    if request != "test@unattended":
        return ""
    if not bash_grants_of(permissions) and bash_grants_of(
        llm_permissions(project_dir, "claude", requests=[request])
    ):
        return ""
    return get_fragment(load_toolkit(project_dir), "check_instructions.unattended")


def _check_tool_texts(permissions: Sequence[str]) -> tuple[str, str]:
    """Render the check-tool sentence and the shell ban from the permissions.

    Returns:
        ``(check sentence, shell ban)``; the ban is ``""`` when Bash grants
        are present, else ``"no shell commands of any kind; "``.
    """
    bash = bash_grants_of(permissions)
    mcp = [p for p in permissions if p not in bash]
    parts: list[str] = []
    if mcp:
        tools = ", ".join(f"`{p}`" for p in mcp)
        parts.append(
            f"Before editing anything, re-run the granted MCP check tools ({tools}) "
            "to get the full failure detail."
        )
    if bash:
        commands = ", ".join(f"`{g[len('Bash(') : -1]}`" for g in bash)
        parts.append(
            "Before editing anything, re-run the granted check commands, exactly "
            f"as written: {commands}."
        )
    if not parts:
        parts.append("You cannot re-run the checks; use the output below.")
    ban = "" if bash else "no shell commands of any kind; "
    return " ".join(parts), ban


def _build_regression_fix_prompt(replacements: dict[str, str]) -> str:
    """Build the regression-fix prompt by filling its placeholders.

    ``replacements`` maps placeholder names without brackets (e.g.
    ``"regression_output"``) to their text; a missing name renders as ``""``.
    One pass, so inlined check output is never substituted again.

    Returns:
        The assembled regression-fix prompt string.
    """
    template = get_prompt(str(PROMPTS_FILE_PATH), _REGRESSION_PROMPT_HEADER)
    return _REGRESSION_PLACEHOLDERS.sub(
        lambda match: replacements.get(match.group(1), ""), template
    )
