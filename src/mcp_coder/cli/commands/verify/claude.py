"""BASIC VERIFICATION section of the verify command (Claude CLI)."""

from typing import Any

from ....utils.verify_render import STATUS_SYMBOLS, SectionBuilder
from .formatting import _format_section
from .probes import VerifyProbes


def print_claude_section(
    active_provider: str, probes: VerifyProbes, out: SectionBuilder
) -> dict[str, Any] | None:
    """Print BASIC VERIFICATION, or the availability line when Claude is inactive.

    Args:
        active_provider: The resolved LLM provider.
        probes: Supplies ``verify_claude`` and ``find_claude_executable``.
        out: Builder the section is written through.

    Returns:
        The Claude result when Claude is the active provider, else None
        (an inactive provider contributes no install hints).
    """
    if active_provider == "claude":
        claude_result = probes.verify_claude()
        out.section(
            "BASIC VERIFICATION", _format_section(claude_result, STATUS_SYMBOLS)
        )
        return claude_result
    # Quick binary check only
    claude_path = probes.find_claude_executable(return_none_if_not_found=True)
    if claude_path:
        out.add(f"\n  Claude CLI: available at {claude_path} (not active)")
    return None
