"""Setup and Claude settings rows of the verify command's PROJECT section.

Loads ``[tool.mcp-coder.setup]`` strictly and resolves every step's
``argv[0]`` and ``check[0]``. Steps after the ``python`` built-in are looked up
venv-first. While the project has no venv interpreter yet, an unresolvable
command there is only a warning: the built-in may install it. Missing declared
inputs are warnings. The row then shows the setup state from ``check_setup``,
the same check ``mcp-coder setup --check`` runs, ``check`` commands included.

The Claude settings rows report guarded variables overridden in the ``env``
block of a Claude settings file, and settings files that cannot be read.
"""

from pathlib import Path

from ...install.setup_state import SetupCheckError, check_setup
from ...llm.claude_settings import EnvOverride
from ...utils.executable import resolve_executable, setup_env_overlay, venv_python
from ...utils.setup_config import SetupConfig, load_setup_config
from ...utils.verify_render import Row, SectionBuilder, hint_row

# Problem status mapped to the symbols-dict key it prints with
_STATUS_SYMBOL: dict[str, str] = {
    "ok": "success",
    "warning": "warning",
    "error": "failure",
}


def _static_problems(project_dir: Path, config: SetupConfig) -> list[tuple[str, str]]:
    """Resolve ``argv[0]`` / ``check[0]`` and look for declared inputs.

    Args:
        project_dir: Path to the project directory.
        config: The loaded setup configuration.

    Returns:
        ``(status, message)`` per problem found; no step is run.
    """
    has_venv = venv_python(project_dir / ".venv") is not None
    after_python = False
    problems: list[tuple[str, str]] = []
    for step in config.steps:
        if step.argv is None:
            after_python = after_python or step.builtin == "python"
            continue
        path = setup_env_overlay(project_dir, after_python).get("PATH")
        status = "warning" if after_python and not has_venv else "error"
        if resolve_executable(step.argv[0], project_dir, path=path) is None:
            problems.append((status, f"{step.label}: {step.argv[0]!r} not found"))
        if step.check and (
            resolve_executable(step.check[0], project_dir, path=path) is None
        ):
            problems.append(
                (status, f"{step.label}: check {step.check[0]!r} not found")
            )
        for input_path in step.inputs:
            if not (project_dir / input_path).is_file():
                problems.append(
                    ("warning", f"{step.label}: input {input_path!r} not found")
                )
    return problems


def _setup_state(
    project_dir: Path, config: SetupConfig
) -> tuple[str, str | None, tuple[str, str] | None]:
    """Return (status, state text, problem) from check_setup.

    Args:
        project_dir: Path to the project directory.
        config: The loaded setup configuration.

    Returns:
        The status of the state (``ok`` for current, else ``warning``) and its
        text; or, when a ``check`` cannot start (error) or times out
        (warning), that status, no text and the problem row.
    """
    try:
        result = check_setup(project_dir, config, skip_overrides=False)
    except SetupCheckError as exc:
        status = "warning" if exc.timed_out else "error"
        return status, None, (status, str(exc))
    if result.status == "current":
        return "ok", "current", None
    if result.status == "outdated":
        return "warning", f"outdated: {result.reason}", None
    cause = f": {result.reason}" if result.reason else ""
    return "warning", f"no record{cause}", None


def setup_rows(
    project_dir: Path, symbols: dict[str, str], out: SectionBuilder, *, indent: int = 4
) -> bool:
    """Add the Setup row and one sub-row per problem found.

    Args:
        project_dir: Path to the project directory.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        out: Builder the rows are added to.
        indent: Number of leading spaces of the Setup row.

    Returns:
        False if the config is invalid or any added row is an error.
    """
    try:
        config = load_setup_config(project_dir)
    except ValueError as exc:
        out.add(Row("Setup", symbols["failure"], str(exc), indent))
        return False

    problems = _static_problems(project_dir, config)
    statuses = {status for status, _ in problems}
    if not config.steps:
        summary = "nothing to do"
    else:
        summary = (
            "default: python built-in"
            if config.source is None
            else f"{len(config.steps)} step(s) from {config.source}"
        )
        state_status, state, problem = _setup_state(project_dir, config)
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
