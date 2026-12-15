"""MCP edit smoke test for the verify command's LLM TEST section."""

import contextlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ....mcp_workspace import FileAccess, get_file_access, validate_access_rules
from ....utils.text_io import write_repo_text
from ....utils.verify_render import Row

# POSIX spelling on all platforms: used in the LLM prompt and the access check
_SMOKE_TEST_FILE = ".scratch/mcp_coder_verify.md"


def _smoke_test_skip_reason(project_dir: Path) -> str | None:
    """Tell why mcp-workspace would refuse to edit the smoke-test file.

    Honours ``.mcp-file-access``.

    Args:
        project_dir: Path to the project directory.

    Returns:
        The skip text, or None when the file is writable for MCP.
    """
    if validate_access_rules(project_dir):
        return "skipped: invalid .mcp-file-access (see FILE ACCESS)"
    access = get_file_access(_SMOKE_TEST_FILE, project_dir)
    if access == FileAccess.HIDDEN:
        return f"skipped: {_SMOKE_TEST_FILE} not exposed (gitignored, no rule)"
    if access == FileAccess.READ_ONLY:
        return f"skipped: {_SMOKE_TEST_FILE} has a read-only rule"
    return None


def _run_mcp_edit_smoke_test(
    project_dir: Path,
    provider: str,
    mcp_config: str,
    symbols: dict[str, str],
    env_vars: dict[str, str] | None = None,
    settings_file: str | None = None,
    *,
    prompt_llm: Callable[..., Any],
) -> Row:
    """Run MCP edit smoke test.

    Args:
        project_dir: Path to the project directory.
        provider: The active LLM provider name.
        mcp_config: Path to the MCP config file.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        env_vars: Environment variables passed to the LLM subprocess so
            ``${MCP_CODER_*}`` placeholders in ``.mcp.json`` resolve.
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        prompt_llm: Sends the edit prompt.

    Returns:
        The smoke-test row.
    """
    label = "MCP edit smoke test"
    scratch_dir = project_dir / ".scratch"
    test_file = project_dir / _SMOKE_TEST_FILE
    created_scratch = not scratch_dir.exists()
    try:
        # mcp-workspace refuses paths it can't write, so the edit could never succeed
        skip_reason = _smoke_test_skip_reason(project_dir)
        if skip_reason is not None:
            return Row(label, symbols["warning"], skip_reason)
        scratch_dir.mkdir(exist_ok=True)
        write_repo_text(test_file, "A\n\nC\n")
        prompt_llm(
            f"Edit the file {_SMOKE_TEST_FILE} to insert a line 'B' between 'A' and 'C'",
            provider=provider,
            timeout=60,
            mcp_config=mcp_config,
            settings_file=settings_file,
            project_dir=project_dir,
            env_vars=env_vars,
        )
        content = test_file.read_text(encoding="utf-8")
        pos_a, pos_b, pos_c = content.find("A"), content.find("B"), content.find("C")
        if pos_a < pos_b < pos_c:
            return Row(label, symbols["success"], "edit verified")
        return Row(
            label,
            symbols["warning"],
            "edit not verified (B not found between A and C)",
        )
    except Exception as exc:  # pylint: disable=broad-except
        return Row(label, symbols["warning"], f"edit not verified ({exc})")
    finally:
        test_file.unlink(missing_ok=True)
        if created_scratch:
            # rmdir fails on a non-empty directory, which keeps other files
            with contextlib.suppress(OSError):
                scratch_dir.rmdir()
