"""Pure, run-time helpers for the vscodeclaude session launcher.

This module is executed via ``python -m
mcp_coder.workflows.vscodeclaude.session_setup <CWD>`` by the thin launcher.
The pure building blocks (env dict, argv builders, banner) carry no
``subprocess`` calls, so they are directly unit-testable without mocking. The
orchestration layer (``orchestrate``/``run_first_step``/``run_session``/``main``)
wires those builders into the actual run flow; its only impure part is the
module-level ``subprocess.run``, mocked at a single point in tests.
"""

import os
import subprocess
import sys
import traceback
from pathlib import Path

from ...llm.claude_settings import MCP_TIMEOUT_MS, scan_claude_settings_env
from ...llm.providers.claude.claude_mcp_guard import load_mcp_server_names
from ...utils.executable import venv_python
from ...utils.user_config import get_config_values
from .templates import (
    BANNER_TEMPLATE,
    INTERVENTION_WARNING,
    REPO_BANNER_TEMPLATE,
    UNTRUSTED_BANNER_TEMPLATE,
    UNTRUSTED_REVIEW_PROMPT,
)
from .types import SessionSpec, read_session_spec


def _venv_bin_dir(venv_root: Path) -> Path:
    """Return the venv's executables directory (``Scripts`` win / ``bin`` posix).

    Runtime platform detection lives here alone, so both-platform tests only
    need to monkeypatch ``sys.platform`` at this single point.

    Args:
        venv_root: Root directory of a virtual environment (holds ``pyvenv.cfg``).

    Returns:
        The platform-specific executables subdirectory.
    """
    return venv_root / ("Scripts" if sys.platform == "win32" else "bin")


def _mcp_coder_exe(spec: SessionSpec) -> Path:
    """Return the absolute path to the coordinator's ``mcp-coder`` executable.

    Absolute (not PATH-resolved) to sidestep the Windows ``CreateProcess``
    PATH-lookup gotcha.

    Args:
        spec: The session spec carrying ``mcp_coder_install_path``.

    Returns:
        Absolute path to ``mcp-coder(.exe)`` inside the coordinator venv.
    """
    exe = "mcp-coder.exe" if sys.platform == "win32" else "mcp-coder"
    return _venv_bin_dir(Path(spec.mcp_coder_install_path) / ".venv") / exe


def build_subprocess_env(
    spec: SessionSpec, cwd: Path, *, with_project_venv: bool = True
) -> dict[str, str]:
    """Build the environment for the session's subprocesses.

    Starts from a full copy of the current environment (preserving
    ``USERPROFILE``/``SystemRoot``/``TEMP`` etc. required for ``.mcp.json``
    interpolation), then overlays the MCP vars, a PATH prepend (coordinator
    venv bin first), and the pinned ``MCP_TIMEOUT`` / ``UV_GIT_SHALLOW``
    values. ``MCP_CODER_VENV_DIR`` names the coordinator (tool) venv.

    An inherited ``VIRTUAL_ENV`` is always dropped. ``VIRTUAL_ENV`` and the
    project venv bin on PATH are set only when ``with_project_venv`` is true
    and ``<cwd>/.venv`` has an interpreter. The setup call passes
    ``with_project_venv=False``.

    Args:
        spec: The session spec carrying ``mcp_coder_install_path``.
        cwd: The session/project directory (launcher's ``%CD%`` / ``$PWD``).
        with_project_venv: Overlay the project venv when it exists.

    Returns:
        A full environment dict with the session overlay applied.
    """
    env = os.environ.copy()
    tool_venv = Path(spec.mcp_coder_install_path) / ".venv"
    coder_bin = _venv_bin_dir(tool_venv)

    env["MCP_CODER_VENV_PATH"] = str(coder_bin)
    env["MCP_CODER_PROJECT_DIR"] = str(cwd)
    env["MCP_CODER_VENV_DIR"] = str(tool_venv)
    env["MCP_TIMEOUT"] = MCP_TIMEOUT_MS
    env["UV_GIT_SHALLOW"] = "0"
    env.pop("VIRTUAL_ENV", None)

    prefix = [coder_bin]
    project_venv = cwd / ".venv"
    if with_project_venv and venv_python(project_venv) is not None:
        env["VIRTUAL_ENV"] = str(project_venv)
        prefix.append(_venv_bin_dir(project_venv))
    env["PATH"] = os.pathsep.join([*map(str, prefix), env.get("PATH", "")])
    return env


def build_install_argv(spec: SessionSpec, cwd: Path) -> list[str]:
    """Build the argv that sets up the project via ``mcp-coder setup``.

    The steps are the target project's business — ``setup`` reads them from
    its ``[tool.mcp-coder.setup]`` table. Appends ``--skip-overrides`` iff
    ``spec.skip_github_install`` is set.

    Args:
        spec: The session spec carrying ``mcp_coder_install_path`` and
            ``skip_github_install``.
        cwd: The session/project directory.

    Returns:
        The argv list to invoke ``setup`` with the coordinator's
        ``mcp-coder`` executable.
    """
    argv = [
        str(_mcp_coder_exe(spec)),
        "setup",
        "--project-dir",
        str(cwd),
        "--refresh",
    ]
    if spec.skip_github_install:
        argv.append("--skip-overrides")
    return argv


# Commands whose skill takes the issue number as an explicit target. The session
# checks the checked-out branch, so no number is appended to these.
_COMMANDS_WITHOUT_ISSUE: frozenset[str] = frozenset({"/check_branch_status"})


def _first_prompt(command: str, issue_number: int | None) -> str:
    """Return the first prompt of a session.

    Args:
        command: The command text of the first step.
        issue_number: The session's issue number.

    Returns:
        ``"<cmd> <issue>"``, or the bare command for commands in
        ``_COMMANDS_WITHOUT_ISSUE``.
    """
    if command in _COMMANDS_WITHOUT_ISSUE:
        return command
    return f"{command} {issue_number}"


def build_step_argv(
    spec: SessionSpec,
    command: str,
    *,
    session_id: str | None,
    issue_number: int | None,
) -> list[str]:
    """Build the ``mcp-coder prompt`` argv for one automated step.

    A ``session_id`` of ``None`` means the first step: it captures the session
    ID (``--output-format session-id``) and prompts with ``"<cmd> <issue>"``,
    or the bare ``<cmd>`` for commands in ``_COMMANDS_WITHOUT_ISSUE``.
    A non-``None`` ``session_id`` resumes an existing session and prompts with
    the bare ``<cmd>``.

    Args:
        spec: The session spec (absolute exe, ``mcp_config``, ``timeout``).
        command: The command text for this step.
        session_id: Existing session ID to resume, or ``None`` for the first step.
        issue_number: The issue number appended to the first-step prompt, except
            for commands in ``_COMMANDS_WITHOUT_ISSUE``.

    Returns:
        The argv list for ``mcp-coder prompt``.
    """
    prompt = _first_prompt(command, issue_number) if session_id is None else command
    argv = [str(_mcp_coder_exe(spec)), "prompt", prompt, "--llm-method", "claude"]
    if session_id is None:
        argv += ["--output-format", "session-id"]
    else:
        argv += ["--session-id", session_id]
    argv += ["--mcp-config", spec.mcp_config, "--timeout", str(spec.timeout)]
    return argv


def build_claude_argv(
    spec: SessionSpec,
    *,
    prompt: str | None = None,
    session_id: str | None = None,
    extra_mcp_config: str | None = None,
) -> list[str]:
    """Build the interactive ``claude`` argv.

    ``claude`` stays PATH-resolved (global npm CLI). ``--strict-mcp-config`` is
    always present. With no ``prompt`` the call is bare (intervention). With a
    ``session_id`` the prior conversation is resumed via ``--resume``.

    One ``--mcp-config`` takes the repo file and the optional extra file, and
    ``--strict-mcp-config`` ends that path list, so it must stay between the
    paths and ``--resume`` / the prompt. The extra file is dropped for an
    untrusted issue body here, not in the caller, because the intervention
    branch of ``orchestrate`` calls this function bare.

    Args:
        spec: The session spec carrying ``mcp_config`` and ``untrusted_body``.
        prompt: Prompt text, or ``None`` for a bare interactive launch.
        session_id: Session ID to resume, or ``None``.
        extra_mcp_config: Path of an extra MCP config file placed after the
            repo file, or ``None``. Ignored when ``spec.untrusted_body`` is set.

    Returns:
        The argv list for ``claude``.
    """
    paths = [spec.mcp_config]
    if extra_mcp_config and not spec.untrusted_body:
        paths.append(extra_mcp_config)
    argv = ["claude", "--mcp-config", *paths, "--strict-mcp-config"]
    if prompt is None:
        return argv
    if session_id:
        argv += ["--resume", session_id]
    return argv + [prompt]


def render_banner(spec: SessionSpec) -> str:
    """Render the session banner (plus intervention warning where applicable).

    A repo session without an issue gets ``REPO_BANNER_TEMPLATE`` alone.
    Otherwise reuses ``BANNER_TEMPLATE`` (``UNTRUSTED_BANNER_TEMPLATE`` for an
    untrusted issue body, which omits the title) and, for intervention specs,
    appends the ``INTERVENTION_WARNING`` block — restoring parity with the old
    ``INTERVENTION_SCRIPT_*`` templates.

    Args:
        spec: The session spec supplying the banner fields.

    Returns:
        The banner text ready to print to the UTF-8-forced terminal.
    """
    if spec.issue_number is None:
        return REPO_BANNER_TEMPLATE.format(
            emoji=spec.emoji, repo=spec.repo, issue_url=spec.issue_url
        )
    if spec.untrusted_body:
        banner = UNTRUSTED_BANNER_TEMPLATE.format(
            emoji=spec.emoji,
            issue_number=spec.issue_number,
            repo=spec.repo,
            status=spec.status,
            issue_url=spec.issue_url,
        )
    else:
        banner = BANNER_TEMPLATE.format(
            emoji=spec.emoji,
            issue_number=spec.issue_number,
            title=spec.title,
            repo=spec.repo,
            status=spec.status,
            issue_url=spec.issue_url,
        )
    if spec.is_intervention:
        banner += INTERVENTION_WARNING
    return banner


def _force_utf8_stdout() -> None:
    """Force UTF-8 encoding on ``stdout``/``stderr`` before the banner prints.

    Replaces the old ``chcp 65001`` shell dance: the banner (and intervention
    warning) contain emoji that raise ``UnicodeEncodeError`` on a cp1252
    terminal. ``reconfigure`` is available on the standard ``TextIOWrapper``
    streams; a stream that lacks it (e.g. a captured buffer) is skipped.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


def run_first_step(
    spec: SessionSpec, command: str, env: dict[str, str], cwd: Path
) -> str:
    """Run the first automated step and capture its session id.

    The first step captures stdout (``--output-format session-id``); the
    trimmed stdout is the session id threaded into every following step.

    Args:
        spec: The session spec.
        command: The command text for the first step.
        env: The shared subprocess environment.
        cwd: The session/project directory.

    Returns:
        The captured, non-empty session id.

    Raises:
        RuntimeError: If the first step produced no session id.
    """
    argv = build_step_argv(
        spec, command, session_id=None, issue_number=spec.issue_number
    )
    result = subprocess.run(
        argv,
        env=env,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    session_id = result.stdout.strip()
    if not session_id:
        stderr = (result.stderr or "").strip()
        if stderr:
            print(stderr, file=sys.stderr)
        raise RuntimeError(
            "First step returned an empty session id "
            f"(returncode={result.returncode}). stderr: {stderr[-2000:] or '<empty>'}"
        )
    return session_id


def orchestrate(
    spec: SessionSpec,
    cwd: Path,
    env: dict[str, str],
    *,
    extra_mcp_config: str | None = None,
) -> None:
    """Drive the interactive/automated ``claude`` flow for one session.

    Mirrors the flow shapes of the retired shell templates: intervention or
    repo session without an issue → bare ``claude``; 0 commands → nothing
    (venv-only); untrusted issue body →
    one interactive ``claude`` with the fixed ``UNTRUSTED_REVIEW_PROMPT`` (no
    automated steps); 1 command → one interactive ``claude`` prompted with
    ``_first_prompt``; multi → first automated step (session-id capture),
    non-fatal middle steps, then a resumed interactive ``claude``.

    Args:
        spec: The session spec.
        cwd: The session/project directory.
        env: The shared subprocess environment.
        extra_mcp_config: Path of an extra MCP config file for the interactive
            ``claude`` launches, or ``None``. Automated ``mcp-coder prompt``
            steps never get it.
    """
    if spec.is_intervention or spec.issue_number is None:
        subprocess.run(
            build_claude_argv(spec, extra_mcp_config=extra_mcp_config),
            env=env,
            cwd=str(cwd),
            check=False,
        )
        return

    cmds = spec.commands
    if not cmds:
        return

    if spec.untrusted_body:
        subprocess.run(
            build_claude_argv(
                spec,
                prompt=UNTRUSTED_REVIEW_PROMPT,
                extra_mcp_config=extra_mcp_config,
            ),
            env=env,
            cwd=str(cwd),
            check=False,
        )
        return

    if len(cmds) == 1:
        prompt = _first_prompt(cmds[0], spec.issue_number)
        subprocess.run(
            build_claude_argv(spec, prompt=prompt, extra_mcp_config=extra_mcp_config),
            env=env,
            cwd=str(cwd),
            check=False,
        )
        return

    session_id = run_first_step(spec, cmds[0], env, cwd)
    for step_number, command in enumerate(cmds[1:-1], start=2):
        result = subprocess.run(
            build_step_argv(spec, command, session_id=session_id, issue_number=None),
            env=env,
            cwd=str(cwd),
            check=False,
        )
        if result.returncode != 0:
            # Non-fatal: preserve old-template parity — warn and continue.
            print(f"WARNING: Step {step_number} encountered an error. Continuing...")
    subprocess.run(
        build_claude_argv(
            spec,
            prompt=cmds[-1],
            session_id=session_id,
            extra_mcp_config=extra_mcp_config,
        ),
        env=env,
        cwd=str(cwd),
        check=False,
    )


def _starts_claude(spec: SessionSpec) -> bool:
    """True unless an issue session has neither commands nor intervention.

    Args:
        spec: The session spec.

    Returns:
        Whether the session launches ``claude``.
    """
    return spec.issue_number is None or spec.is_intervention or bool(spec.commands)


def _extra_mcp_config(spec: SessionSpec, cwd: Path) -> str | None:
    """Return the checked extra MCP config path, or None (unset / skipped).

    Read at session start, so a reused spec always sees the current config.
    Untrusted sessions and sessions that start no Claude skip the check
    before any config read. ``~`` and environment variables are expanded;
    unknown variables stay literal. A file without servers only warns. The
    shared-name check is skipped when the repo MCP file cannot be read.

    Args:
        spec: The session spec carrying ``mcp_config`` and ``untrusted_body``.
        cwd: The session/project directory, base of the repo MCP file.

    Returns:
        The absolute, expanded path of the extra file, or ``None``.

    Raises:
        ValueError: relative path, unreadable/malformed file, broken config.toml,
            or a server name defined in both files.
    """
    if spec.untrusted_body or not _starts_claude(spec):
        return None
    key = ("vscodeclaude", "extra_mcp_config")
    raw = get_config_values([(*key, None)])[key]
    if not isinstance(raw, str):
        return None
    path = os.path.expanduser(os.path.expandvars(raw))
    if not os.path.isabs(path):
        raise ValueError(
            f"[vscodeclaude] extra_mcp_config must be an absolute path: {path}"
        )
    extra = load_mcp_server_names(path)
    if not extra:
        print(f"WARNING: {path} defines no MCP servers")
    try:
        repo = load_mcp_server_names(spec.mcp_config, str(cwd))
    except ValueError:
        return path
    shared = extra & repo
    if shared:
        raise ValueError(
            f"MCP server name(s) {sorted(shared)} defined in both "
            f"{spec.mcp_config} and {path}"
        )
    return path


def _claude_settings_ok(spec: SessionSpec, cwd: Path) -> bool:
    """Scan the Claude settings before a session that starts Claude.

    An issue session with no commands and no intervention starts no Claude
    and is not checked. A repo session without an issue starts Claude and is
    always checked. No ``--settings`` file is scanned: ``build_claude_argv``
    passes none. The own ``input()`` pause is needed because ``main`` pauses
    only on exceptions and the launcher only on a non-zero exit.

    Args:
        spec: The session spec.
        cwd: The session/project directory.

    Returns:
        False after printing the findings and pausing; True otherwise.
    """
    if not _starts_claude(spec):
        return True
    errors, warnings = scan_claude_settings_env(
        cwd, settings_file=None, env=build_subprocess_env(spec, cwd)
    )
    for warning in warnings:
        print(f"WARNING: {warning}")
    if not errors:
        return True
    for error in errors:
        print(f"ERROR: {error.message}")
    input("Claude not started (Enter to close)...")
    return False


def run_session(cwd: Path) -> None:
    """Read the spec, print the banner, check settings, set up, then orchestrate.

    Order: banner → Claude settings check (stops the session on a guarded
    ``env`` override) → extra MCP config check (stops the session on a broken
    ``[vscodeclaude] extra_mcp_config`` or ``config.toml``) →
    ``mcp-coder setup --refresh`` → orchestrate. The session env is built
    after setup, so a venv created by setup is picked up. The own ``input()``
    pause on a config error is needed because ``main`` pauses only on
    exceptions and the launcher only on a non-zero exit.

    Args:
        cwd: The session/project directory (the launcher's ``%CD%`` / ``$PWD``).
    """
    spec = read_session_spec(cwd)
    print(render_banner(spec))
    if not _claude_settings_ok(spec, cwd):
        return
    try:
        extra_mcp_config = _extra_mcp_config(spec, cwd)
    except ValueError as e:
        print(f"ERROR: {e}")
        input("Claude not started (Enter to close)...")
        return
    setup_env = build_subprocess_env(spec, cwd, with_project_venv=False)
    subprocess.run(
        build_install_argv(spec, cwd), env=setup_env, cwd=str(cwd), check=True
    )
    env = build_subprocess_env(spec, cwd)
    orchestrate(spec, cwd, env, extra_mcp_config=extra_mcp_config)


def main(argv: list[str] | None = None) -> None:
    """Entry point for ``python -m ...session_setup <CWD>``.

    Forces UTF-8 stdout first (so the banner cannot crash a cp1252 terminal),
    then runs the session. On any failure it prints the traceback, prompts the
    user, and exits 0 — it has already paused, so the launcher's ``|| pause`` /
    ``|| read`` must not double-prompt. The success path returns normally.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``); the first
            argument is the session/project directory.
    """
    _force_utf8_stdout()
    args = sys.argv[1:] if argv is None else argv
    cwd = Path(args[0]) if args else Path.cwd()
    try:
        run_session(cwd)
    except Exception:  # pylint: disable=broad-exception-caught
        traceback.print_exc()
        input("Session failed (Enter to close)...")
        sys.exit(0)


if __name__ == "__main__":
    main()
