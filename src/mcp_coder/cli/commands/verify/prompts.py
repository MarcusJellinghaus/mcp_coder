"""PROMPTS section of the verify command."""

from pathlib import Path

from ....prompts.prompt_loader import (
    get_project_prompt_path,
    is_claude_md,
    is_prompt_configured_but_missing,
    load_prompts,
)
from ....utils.verify_render import STATUS_SYMBOLS, Line, Row, SectionBuilder
from ...utils import is_outside_project_dir
from .probes import VerifyProbes
from .project_keys import key_warning_rows


def _prompt_source(configured: str | None, default_label: str) -> str:
    """Format a prompt source for display.

    Args:
        configured: Configured prompt path, or None if not set.
        default_label: Label shown in parentheses when ``configured`` is None.

    Returns:
        The configured path, or the default_label in parentheses.
    """
    return configured if configured else f"({default_label})"


def _context_rows(context_hits: list[Path], project_dir: Path) -> list[Line]:
    """Build the "Project instructions" rows; reporting only, never a failure.

    Args:
        context_hits: The CLAUDE.md files Claude loads from *project_dir*.
        project_dir: The directory verify runs Claude in.

    Returns:
        One row per file, or a single "none found" row.
    """
    symbols = STATUS_SYMBOLS
    if not context_hits:
        # A project may legitimately have none - state the fact, do not warn.
        return [Row("Project instructions", symbols["success"], "none found")]
    # Per-row annotation, not a verdict: an ancestor file is outside
    # project_dir by definition. The run-time report warns only when no
    # file at all lies inside it.
    rows: list[Line] = []
    for index, hit in enumerate(context_hits):
        outside = is_outside_project_dir(hit, project_dir)
        rows.append(
            Row(
                # Continuation rows carry an empty label; the renderer pads
                # it so the value column stays aligned.
                "Project instructions" if index == 0 else "",
                symbols["warning"] if outside else symbols["success"],
                f"{hit} (outside project directory)" if outside else str(hit),
            )
        )
    return rows


def print_prompts_section(
    project_dir: Path,
    active_provider: str,
    probes: VerifyProbes,
    out: SectionBuilder,
) -> None:
    """Print the PROMPTS section.

    Args:
        project_dir: Project whose prompt configuration is shown.
        active_provider: The resolved LLM provider.
        probes: Supplies ``find_context_claude_md``.
        out: Builder the section is written through.
    """
    symbols = STATUS_SYMBOLS
    sys_prompt, proj_prompt, prompt_config = load_prompts(project_dir)
    prompt_lines: list[Line] = []
    # Lengths come from the content load_prompts already resolved — no re-read.
    # A configured path that did not resolve is an error, not an [OK] row
    # showing a path the run never actually used.
    for label, configured, content in (
        ("System prompt", prompt_config.system_prompt, sys_prompt),
        ("Project prompt", prompt_config.project_prompt, proj_prompt),
    ):
        if is_prompt_configured_but_missing(configured, project_dir):
            marker, value = (
                symbols["failure"],
                (
                    f"{configured} — configured but not found; "
                    "shipped default used instead"
                ),
            )
        else:
            source_label = _prompt_source(configured, "shipped default")
            marker, value = symbols["success"], f"{source_label} ({len(content)} chars)"
        prompt_lines.append(Row(label, marker, value))
    mode = prompt_config.claude_system_prompt_mode
    prompt_lines.append(Row("Claude mode", symbols["success"], mode))
    # Reporting only - the rows below must never carry the failure marker.
    # Walk from project_dir: that is where verify runs Claude, at both of its
    # LLM call sites.
    prompt_lines.append(Row("Claude cwd", symbols["success"], str(project_dir)))
    prompt_lines.extend(
        _context_rows(probes.find_context_claude_md(project_dir), project_dir)
    )
    if active_provider == "claude" and prompt_config.project_prompt:
        prompt_path = get_project_prompt_path(project_dir)
        if is_claude_md(prompt_path, str(project_dir)):
            prompt_lines.append(
                Row(
                    "Redundancy",
                    symbols["warning"],
                    "project prompt is CLAUDE.md (will skip for Claude)",
                )
            )
    prompt_lines.extend(key_warning_rows(project_dir, "PROMPTS", symbols))
    out.section("PROMPTS", prompt_lines)
