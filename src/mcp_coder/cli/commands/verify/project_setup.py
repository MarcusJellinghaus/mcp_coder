"""Setup and Claude settings rows of the verify command's PROJECT section.

Loads ``[tool.mcp-coder.setup]`` strictly and renders the diagnosis of
``install.setup_state.diagnose_setup``: the static problems of the steps and
the setup state, the same check ``mcp-coder setup --check`` runs.

The Claude settings rows report guarded variables overridden in the ``env``
block of a Claude settings file, and settings files that cannot be read.
"""

from collections.abc import Callable
from pathlib import Path

from ....install.setup_state import SetupProblem, SetupState
from ....llm.claude_settings import EnvOverride
from ....utils.setup_config import SetupConfig, load_setup_config
from ....utils.verify_render import Row, SectionBuilder, hint_row

# Problem status mapped to the symbols-dict key it prints with
_STATUS_SYMBOL: dict[str, str] = {
    "ok": "success",
    "warning": "warning",
    "error": "failure",
}


def setup_rows(
    project_dir: Path,
    symbols: dict[str, str],
    out: SectionBuilder,
    *,
    indent: int = 4,
    diagnose: Callable[
        [Path, SetupConfig], tuple[list[SetupProblem], SetupState | None]
    ],
) -> bool:
    """Add the Setup row and one sub-row per problem found.

    Args:
        project_dir: Path to the project directory.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        out: Builder the rows are added to.
        indent: Number of leading spaces of the Setup row.
        diagnose: Returns ``(problems, setup_state)`` for the config, as
            ``install.setup_state.diagnose_setup`` does.

    Returns:
        False if the config is invalid or any added row is an error.
    """
    try:
        config = load_setup_config(project_dir)
    except ValueError as exc:
        out.add(Row("Setup", symbols["failure"], str(exc), indent))
        return False

    problems, setup_state = diagnose(project_dir, config)
    statuses = {status for status, _ in problems}
    if setup_state is None:
        summary = "nothing to do"
    else:
        summary = (
            "default: python built-in"
            if config.source is None
            else f"{len(config.steps)} step(s) from {config.source}"
        )
        state_status, state, problem = setup_state
        if state is not None:
            summary += f"; {state}"
            statuses.add(state_status)
        # A check[0] not found is already a static problem with the same text
        elif problem is not None and problem[1] not in {m for _, m in problems}:
            problems.append(problem)
            statuses.add(state_status)

    worst = next((s for s in ("error", "warning") if s in statuses), "ok")
    out.add(Row("Setup", symbols[_STATUS_SYMBOL[worst]], summary, indent))
    for status, message in problems:
        out.add(Row("", symbols[_STATUS_SYMBOL[status]], message, indent + 2))
    return "error" not in statuses


def claude_settings_rows(
    errors: list[EnvOverride],
    warnings: list[str],
    symbols: dict[str, str],
    out: SectionBuilder,
    *,
    indent: int = 4,
) -> bool:
    """Add one [ERR] row + hint per override and one [WARN] row per unreadable file.

    Adds nothing when the scan found nothing.

    Args:
        errors: Guarded keys found in Claude settings ``env`` blocks.
        warnings: One-line messages about unreadable or malformed files.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        out: Builder the rows are added to.
        indent: Number of leading spaces of the rows.

    Returns:
        False if any override was found.
    """
    for override in errors:
        out.add(
            Row(
                "Claude settings",
                symbols["failure"],
                f"{override.file}: env.{override.key} overrides the launcher's value",
                indent,
            )
        )
        out.add(hint_row(f"-> remove key {override.key} from {override.file}"))
    for warning in warnings:
        out.add(Row("Claude settings", symbols["warning"], warning, indent))
    return not errors
