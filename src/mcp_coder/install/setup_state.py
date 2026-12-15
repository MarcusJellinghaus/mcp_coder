"""The setup record ``.mcp-coder/setup.json`` and the check against it.

A successful ``mcp-coder setup`` writes one entry per step: a hash of the step
definition and a hash of each of its input files. ``_snapshot`` is the only
place that builds this content, so the record and a later comparison against
the project cannot drift apart. ``check_setup`` compares the project against
the record, cheapest stage first, and runs the steps' ``check`` commands last.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ..mcp_workspace_git import git_check_ignore, is_git_repository
from ..utils.executable import resolve_executable, setup_env_overlay, venv_python
from ..utils.setup_config import SetupConfig, SetupStep
from ..utils.subprocess_runner import CommandOptions, execute_subprocess

logger = logging.getLogger(__name__)

CHECK_TIMEOUT = 60  # seconds for one `check` command; not the step's timeout

# Also the gitignore probe path: a path inside the folder, because a
# "/.mcp-coder/*" rule does not match the folder itself.
RECORD_PATH = ".mcp-coder/setup.json"
IGNORE_RULE = "/.mcp-coder/*"  # the .gitignore line that covers RECORD_PATH
# Reason of a "no_record" result whose record setup cannot write.
RECORD_NOT_IGNORED = f"{RECORD_PATH} is not gitignored"
_NOT_IGNORED = "No paths are ignored."  # git_check_ignore's "none" output
_PYTHON_INPUTS = ("pyproject.toml", "uv.lock")
_ABSENT = "absent"


def step_hash(step: SetupStep, skip_overrides: bool) -> str:
    """Hash the parts of a step definition that change what setup does.

    ``name`` and ``timeout`` are left out: renaming a step or changing its
    timeout does not make an existing setup outdated.

    Args:
        step: The setup step.
        skip_overrides: The ``--skip-overrides`` flag; part of the hash of the
            ``python`` built-in only, the one step it affects.

    Returns:
        The SHA-256 hex digest of the canonical JSON of the definition.
    """
    data: dict[str, Any] = {
        "argv": list(step.argv) if step.argv is not None else None,
        "builtin": step.builtin,
        "inputs": list(step.inputs),
        "check": list(step.check) if step.check is not None else None,
    }
    if step.builtin == "python":
        data["skip_overrides"] = skip_overrides
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def step_inputs(step: SetupStep) -> tuple[str, ...]:
    """Return the input files of a step, relative to the project root.

    Args:
        step: The setup step.

    Returns:
        ``pyproject.toml`` and ``uv.lock`` for the ``python`` built-in, else
        the step's declared ``inputs``.
    """
    if step.builtin == "python":
        return _PYTHON_INPUTS
    return step.inputs


def input_hash(path: Path) -> str:
    """Hash one input file.

    Args:
        path: The file.

    Returns:
        The SHA-256 hex digest of the file's bytes, or ``"absent"`` when the
        path is not a regular file or cannot be read.
    """
    try:
        if not path.is_file():
            return _ABSENT
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return _ABSENT


def _snapshot(
    config: SetupConfig, project_dir: Path, skip_overrides: bool
) -> list[dict[str, Any]]:
    """Build the record entries for the project as it is now.

    Args:
        config: The setup configuration.
        project_dir: Project root the input paths are relative to.
        skip_overrides: The ``--skip-overrides`` flag of the setup run.

    Returns:
        One ``{"hash": ..., "inputs": {path: hash}}`` entry per step.
    """
    return [
        {
            "hash": step_hash(step, skip_overrides),
            "inputs": {
                path: input_hash(project_dir / path) for path in step_inputs(step)
            },
        }
        for step in config.steps
    ]


def _is_entry(entry: Any) -> bool:
    """Return True for a ``{"hash": str, "inputs": dict}`` record entry."""
    return (
        isinstance(entry, dict)
        and isinstance(entry.get("hash"), str)
        and isinstance(entry.get("inputs"), dict)
    )


def read_record(project_dir: Path) -> list[dict[str, Any]] | None:
    """Read the setup record.

    Args:
        project_dir: Project root.

    Returns:
        The record's step entries, or None when the record is missing,
        unreadable or not shaped like a record.
    """
    try:
        data = json.loads((project_dir / RECORD_PATH).read_text(encoding="utf-8"))
        steps = data["steps"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(steps, list) or not all(_is_entry(entry) for entry in steps):
        return None
    return steps


def _ignore_problem(project_dir: Path) -> str | None:
    """Return why setup cannot write the record, or None when it can.

    Args:
        project_dir: Project root.

    Returns:
        None when the record path is gitignored or there is no git repo;
        ``RECORD_NOT_IGNORED`` when it is not ignored; else the probe failure.
    """
    if not is_git_repository(project_dir):
        return None
    try:
        output = git_check_ignore(project_dir, pathspec=[RECORD_PATH])
    # Any probe failure (git missing, odd repo state) must only skip the
    # record, never fail a setup whose steps all passed.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return f"could not check that {RECORD_PATH} is gitignored: {exc}"
    if output.strip() == _NOT_IGNORED:
        return RECORD_NOT_IGNORED
    return None


def write_record(project_dir: Path, config: SetupConfig, skip_overrides: bool) -> None:
    """Write the setup record for the project as it is now.

    Not written, with a warning, when the record path is not gitignored, the
    gitignore probe fails, or the file cannot be written.

    Args:
        project_dir: Project root.
        config: The setup configuration that was run.
        skip_overrides: The ``--skip-overrides`` flag of the setup run.
    """
    problem = _ignore_problem(project_dir)
    if problem == RECORD_NOT_IGNORED:
        logger.warning(
            "%s; no setup record written. Add %s to .gitignore",
            problem,
            IGNORE_RULE,
        )
        return
    if problem is not None:
        logger.warning("%s; no setup record written", problem)
        return
    path = project_dir / RECORD_PATH
    record = {"steps": _snapshot(config, project_dir, skip_overrides)}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not write setup record %s: %s", path, exc)


@dataclass(frozen=True)
class SetupCheckResult:
    """Outcome of ``check_setup``."""

    status: Literal["current", "outdated", "no_record"]
    # outdated: why; no_record: why setup cannot write one (None: never ran)
    reason: str | None = None
    output: str = ""  # captured output of a failed `check`


class SetupCheckError(Exception):
    """A `check` command could not start or timed out; message is user-facing."""

    def __init__(self, message: str, *, timed_out: bool) -> None:
        """Create the error.

        Args:
            message: User-facing description, starting with the step label.
            timed_out: True when the command timed out, False when it could
                not be found or started.
        """
        super().__init__(message)
        self.timed_out = timed_out


def _run_check(
    step: SetupStep, project_dir: Path, overlay: dict[str, str]
) -> tuple[bool, str]:
    """Run a step's ``check`` command in the project directory.

    Args:
        step: The step; ``step.check`` is set.
        project_dir: Working directory, and base for a relative ``check[0]``.
        overlay: Environment entries merged over ``os.environ``; also the
            ``PATH`` used to resolve a bare ``check[0]``.

    Returns:
        Whether the command exited 0, and its stdout and stderr joined.

    Raises:
        SetupCheckError: If ``check[0]`` is not found, or the command cannot
            start or times out.
    """
    label = step.label
    check = step.check or ()
    if not check:
        raise SetupCheckError(f"{label}: no check command", timed_out=False)
    exe = resolve_executable(check[0], project_dir, path=overlay.get("PATH"))
    if exe is None:
        raise SetupCheckError(f"{label}: check {check[0]!r} not found", timed_out=False)
    result = execute_subprocess(
        [exe, *check[1:]],
        CommandOptions(
            cwd=str(project_dir),
            timeout_seconds=CHECK_TIMEOUT,
            capture_output=True,
            env=overlay or None,
        ),
    )
    if result.timed_out:
        raise SetupCheckError(
            f"{label}: check timed out after {CHECK_TIMEOUT}s", timed_out=True
        )
    if result.execution_error:
        raise SetupCheckError(
            f"{label}: check {result.execution_error}", timed_out=False
        )
    output = "\n".join(
        part.strip() for part in (result.stdout, result.stderr) if part.strip()
    )
    return result.return_code == 0, output


def check_setup(
    project_dir: Path, config: SetupConfig, *, skip_overrides: bool
) -> SetupCheckResult:
    """Compare the project against its setup record; runs no setup step.

    Stages, cheapest first; the first reason found is returned: the step
    hashes, the venv interpreter of a ``python`` step, the input file hashes,
    then each step's ``check`` command.

    Args:
        project_dir: Project root.
        config: The setup configuration, loaded by the caller.
        skip_overrides: The ``--skip-overrides`` flag the setup ran with.

    Returns:
        ``current`` (also for a config without steps), ``no_record`` (with
        a reason when setup cannot write the record, e.g.
        ``RECORD_NOT_IGNORED``), or ``outdated`` with a reason and, for a
        failed ``check``, its output.

    Raises:
        SetupCheckError: If a ``check`` command cannot start or times out.
    """  # noqa: DOC502 - SetupCheckError raised by _run_check, part of this contract
    if not config.steps:
        return SetupCheckResult("current")
    record = read_record(project_dir)
    if record is None:
        # Running setup does not help while it cannot write the record.
        return SetupCheckResult("no_record", _ignore_problem(project_dir))

    current = _snapshot(config, project_dir, skip_overrides)
    if [entry["hash"] for entry in record] != [entry["hash"] for entry in current]:
        return SetupCheckResult("outdated", "setup steps changed")
    if config.uses_python() and venv_python(project_dir / ".venv") is None:
        return SetupCheckResult("outdated", "environment missing")
    for recorded, now in zip(record, current, strict=True):
        for path, digest in now["inputs"].items():
            if recorded["inputs"].get(path) != digest:
                return SetupCheckResult("outdated", f"{path} changed")

    after_python = False
    for step in config.steps:
        after_python = after_python or step.builtin == "python"
        if step.check is None:
            continue
        ok, output = _run_check(
            step, project_dir, setup_env_overlay(project_dir, after_python)
        )
        if not ok:
            return SetupCheckResult("outdated", f"{step.label} check failed", output)
    return SetupCheckResult("current")


SetupProblem = tuple[str, str]  # (status "ok"|"warning"|"error", message)
SetupState = tuple[str, str | None, SetupProblem | None]


def _static_problems(project_dir: Path, config: SetupConfig) -> list[SetupProblem]:
    """Resolve ``argv[0]`` / ``check[0]`` and look for declared inputs.

    Steps after the ``python`` built-in are looked up venv-first. While the
    project has no venv interpreter yet, an unresolvable command there is only
    a warning: the built-in may install it. Missing declared inputs are
    warnings.

    Args:
        project_dir: Path to the project directory.
        config: The loaded setup configuration.

    Returns:
        ``(status, message)`` per problem found; no step is run.
    """
    has_venv = venv_python(project_dir / ".venv") is not None
    after_python = False
    problems: list[SetupProblem] = []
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


def _setup_state(project_dir: Path, config: SetupConfig) -> SetupState:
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


def diagnose_setup(
    project_dir: Path, config: SetupConfig
) -> tuple[list[SetupProblem], SetupState | None]:
    """Static problems and, when the config has steps, the setup state from check_setup.

    The state comes from the same check ``mcp-coder setup --check`` runs,
    ``check`` commands included.

    Args:
        project_dir: Path to the project directory.
        config: The loaded setup configuration.

    Returns:
        The static problems, and the setup state or None when the config has
        no steps.
    """
    problems = _static_problems(project_dir, config)
    state = _setup_state(project_dir, config) if config.steps else None
    return problems, state
