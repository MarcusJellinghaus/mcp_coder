"""Conflict scan and conflict-resolution prompt for the ``mcp-coder rebase`` workflow."""

from pathlib import Path

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.mcp_workspace_git import read_conflict_stage
from mcp_coder.prompt_manager import get_prompt


def _has_conflict_markers(project_dir: Path, file: str) -> bool:
    """Return True if ``file`` still contains git conflict marker lines.

    Only the seven-char ``<<<<<<< `` / ``>>>>>>> `` line prefixes count — a
    bare ``=======`` appears in legitimate text (e.g. markdown underlines).
    A missing file is marker-free (legitimately deleted during resolution).
    """
    path = project_dir / file
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    return any(line.startswith(("<<<<<<< ", ">>>>>>> ")) for line in text.splitlines())


def _show_stage(project_dir: Path, stage: int, file: str) -> str | None:
    """Return the content of ``:<stage>:<file>``, or ``None`` when absent.

    Stages: 1 = common ancestor (merge base), 2 = ours (the base branch being
    rebased onto), 3 = theirs (the feature commits being replayed). A missing
    side (e.g. delete/modify), a binary blob or a read failure yields ``None``.
    """
    result = read_conflict_stage(project_dir, stage, file)
    return result["content"] if result["success"] else None


_CONFLICT_PROMPT_HEADER = "Rebase Conflict Resolution"

_ABSENT_SIDE_NOTE = "(absent — file does not exist on this side)"

# Stage labels mirror the wording of the "Rebase Conflict Resolution" prompt.
_STAGE_LABELS: tuple[tuple[int, str], ...] = (
    (1, "common ancestor (merge base)"),
    (2, "ours (base branch)"),
    (3, "theirs (feature branch)"),
)


def _build_conflict_prompt(project_dir: Path, files: list[str]) -> str:
    """Build the conflict-resolution prompt with three-stage content inlined.

    Each conflicted file contributes a block: its path, then the common
    ancestor (merge base) / ours / theirs contents in fenced blocks. A side
    absent from the index (delete/modify conflict) renders an absence note
    instead of content.

    Returns:
        The assembled conflict-resolution prompt string.
    """
    blocks: list[str] = []
    for file in files:
        parts = [f"### `{file}`"]
        for stage, label in _STAGE_LABELS:
            content = _show_stage(project_dir, stage, file)
            if content is None:
                parts.append(f"**{label}:** {_ABSENT_SIDE_NOTE}")
            else:
                parts.append(f"**{label}:**\n```\n{content}\n```")
        blocks.append("\n\n".join(parts))
    template = get_prompt(str(PROMPTS_FILE_PATH), _CONFLICT_PROMPT_HEADER)
    return template.replace("[conflict_context]", "\n\n".join(blocks))
