"""Session launch operations for VSCodeClaude workflow."""

import logging
import platform
import shutil
from pathlib import Path
from typing import cast

from ...config.toml_utils import TomlReadError
from ...mcp_workspace_git import get_current_branch_name
from ...mcp_workspace_github import (
    BodyTrust,
    BranchLookupCache,
    IssueBranchManager,
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
)
from ...utils.pyproject_config import (
    get_github_install_config,
    get_install_extras,
    get_post_install_checks,
)
from ...utils.setup_config import load_setup_config
from ...utils.subprocess_runner import launch_process
from ...utils.user_config import get_cache_refresh_minutes
from ...workflow_utils.issue_helpers import get_issue_status, lookup_branch
from ...workflow_utils.issue_trust import evaluate_body_trust
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import (
    get_github_username,
    get_repo_full_name,
    get_repo_short_name,
    load_repo_vscodeclaude_config,
)
from .helpers import (
    build_session,
    get_repo_short_name_from_full,
)
from .issues import (
    _filter_eligible_vscodeclaude_issues,
    is_status_eligible_for_session,
    status_requires_linked_branch,
)
from .sessions import (
    add_session,
    get_session_for_issue,
)
from .types import (
    DEFAULT_PROMPT_TIMEOUT,
    LaunchOutcome,
    RepoVSCodeClaudeConfig,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    record_outcome,
)
from .workspace import (
    _remove_readonly,
    create_startup_script,
    create_status_file,
    create_vscode_task,
    create_working_folder,
    create_workspace_file,
    get_status_file_path,
    get_working_folder_path,
    run_setup_commands,
    setup_git_repo,
    update_gitignore,
    validate_mcp_json,
    validate_setup_commands,
)

logger = logging.getLogger(__name__)

_SETUP_COMMAND_KEYS: dict[str, tuple[str, ...]] = {
    "Windows": ("setup_commands_windows",),
    "Linux": ("setup_commands_linux",),
    "Darwin": ("setup_commands_macos", "setup_commands_linux"),
}

__all__ = [
    "launch_vscode",
    "prepare_and_launch_session",
    "process_eligible_issues",
    "regenerate_session_files",
    "validate_target_repo",
]


def validate_target_repo(folder_path: Path) -> None:
    """Validate the launch-time contract of a target repo.

    Only the MCP config row is fatal. The Python rows describe policy the
    target repo is expected to declare for itself, and only apply when the
    resolved ``[tool.mcp-coder.setup]`` steps include the ``python`` built-in.
    Each missing one is logged as a warning and the launch continues. A setup
    table or ``pyproject.toml`` that cannot be read is warned about as exactly
    that, rather than as absent policy.

    Args:
        folder_path: Working folder holding the checked-out target repo.

    Raises:
        FileNotFoundError: If the platform's MCP config file is missing.
    """  # noqa: DOC502 - raised by validate_mcp_json, part of the contract
    validate_mcp_json(folder_path)

    try:
        uses_python = load_setup_config(folder_path).uses_python()
    except TomlReadError as exc:
        logger.warning(
            "%s cannot be read; `mcp-coder setup` will abort on the same file:\n%s",
            exc.path,
            exc,
        )
        return
    except ValueError as exc:
        logger.warning(
            "%s: invalid [tool.mcp-coder.setup]; `mcp-coder setup` will fail on it:\n%s",
            folder_path,
            exc,
        )
        return
    if uses_python:
        _warn_python_policy(folder_path)


def _warn_python_policy(folder_path: Path) -> None:
    """Warn about missing or unreadable Python policy of a target repo.

    Args:
        folder_path: Working folder holding the checked-out target repo.
    """
    pyproject = folder_path / "pyproject.toml"

    try:
        declared_extras = get_install_extras(folder_path, strict=True)
        github_config = get_github_install_config(folder_path)
        get_post_install_checks(folder_path, strict=True)
    except ValueError as exc:
        # An unreadable file is not "no policy declared". `mcp-coder install`
        # reads the same pyproject.toml strictly and aborts on it, so name the
        # error here instead of reporting both rows below as absent.
        logger.warning(
            "%s cannot be read as target-repo policy; `mcp-coder install` will "
            "abort on the same file:\n%s",
            pyproject,
            exc,
        )
    else:
        if declared_extras is None:
            logger.warning(
                "%s declares no [tool.mcp-coder.install] extras; falling back to 'dev'",
                pyproject,
            )
        if not github_config.packages and not github_config.packages_no_deps:
            logger.warning(
                "%s declares no [tool.mcp-coder.install-from-github] packages; "
                "no sibling pinning, so published PyPI versions win",
                pyproject,
            )

    venv = folder_path / ".venv"
    if venv.exists() and not (venv / "pyvenv.cfg").exists():
        logger.warning("%s has no pyvenv.cfg; the venv is empty or broken", venv)

    second_venv = folder_path / "venv"
    if second_venv.exists():
        logger.warning(
            "%s exists; the installer and the session only use %s",
            second_venv,
            venv,
        )


def launch_vscode(
    workspace_file: Path,
    session_working_dir: Path | None = None,
) -> int:
    """Launch VSCode with workspace file and its status file.

    Args:
        workspace_file: Path to .code-workspace file
        session_working_dir: Session folder whose status file is opened next to
            the workspace. When None, only the workspace is opened.

    Returns:
        VSCode process PID

    Uses launch_process for non-blocking launch.
    On Windows, uses shell=True to find code.cmd in PATH.
    MCP environment variables are now set directly in the startup script.
    """
    is_windows = platform.system() == "Windows"

    paths = [workspace_file]
    if session_working_dir is not None:
        # Opening the status file at launch - rather than from a folderOpen task -
        # means `code` only runs when a window is being created anyway; on reload
        # VS Code restores the tab itself. See issue #1008.
        paths.append(get_status_file_path(session_working_dir))

    if is_windows:
        # On Windows, 'code' is a .cmd file which requires shell=True. A list argv
        # would not help: Python routes .cmd files through cmd.exe anyway and
        # does not escape cmd metacharacters.
        quoted = " ".join(f'"{path}"' for path in paths)
        # The paths are built by mcp-coder (workspace file, session status file),
        # except a hub repo session's ``local_path`` (open_local_clone), which
        # comes from the user's own config.toml: cmd expands any %VAR% in it.
        return launch_process(f"code {quoted}", shell=True)  # noqa: S604
    else:
        return launch_process(["code", *(str(path) for path in paths)])


def _is_untrusted_body(issue_manager: IssueManager, issue: IssueData) -> bool:
    """Look up body trust for issue; anything but TRUSTED counts as untrusted.

    Returns:
        True if the session must run in review-only mode.

    Raises:
        GitHubRateLimitError: If the lookup hit a GitHub rate limit.
    """  # noqa: DOC502 - raised inside evaluate_body_trust
    result = evaluate_body_trust(issue_manager, issue)
    untrusted = result.status is not BodyTrust.TRUSTED
    if untrusted:
        logger.info(
            "Issue #%d: untrusted body (%s) — review-only session",
            issue["number"],
            result.reason,
        )
    return untrusted


def _prepare_checkout(
    folder_path: Path,
    repo_url: str,
    branch_name: str | None,
    repo_vscodeclaude_config: RepoVSCodeClaudeConfig,
) -> None:
    """Clone or update the checkout, validate it, run setup commands, update .gitignore.

    The steps are looked up through this module's globals, so tests patch
    ``session_launch.<name>``.

    Args:
        folder_path: Working folder for the checkout.
        repo_url: Repository URL to clone.
        branch_name: Branch to checkout (None = main).
        repo_vscodeclaude_config: Per-repo setup commands.
    """
    setup_git_repo(folder_path, repo_url, branch_name)

    # Validate the target-repo contract (.mcp.json is fatal, the rest warn)
    validate_target_repo(folder_path)

    # Run setup commands if configured
    candidate_keys = _SETUP_COMMAND_KEYS.get(platform.system(), ())
    setup_commands: list[str] = []
    for key in candidate_keys:
        value = cast(list[str] | None, repo_vscodeclaude_config.get(key))
        if value:
            setup_commands = value
            break

    if setup_commands:
        validate_setup_commands(setup_commands)
        run_setup_commands(folder_path, setup_commands)

    update_gitignore(folder_path)


def prepare_and_launch_session(
    issue: IssueData,
    repo_config: dict[str, str],
    vscodeclaude_config: VSCodeClaudeConfig,
    repo_vscodeclaude_config: RepoVSCodeClaudeConfig,
    branch_name: str | None,
    issue_manager: IssueManager,
    is_intervention: bool = False,
    skip_github_install: bool = False,
) -> VSCodeClaudeSession:
    """Full session preparation and launch.

    Args:
        issue: GitHub issue data
        repo_config: Repository config (repo_url, etc.)
        vscodeclaude_config: VSCodeClaude config (workspace_base, etc.)
        repo_vscodeclaude_config: Per-repo setup commands
        branch_name: Branch to checkout (None = main)
        issue_manager: Manager for the issue's repo, used for the body-trust lookup
        is_intervention: If True, intervention mode
        skip_github_install: If True, skip installing packages from GitHub

    Returns:
        Created session data

    Steps:
    0. Look up body trust (an untrusted body gets a review-only session)
    1. Create working folder
    2. Setup git repo
    3. Validate the target-repo contract
    4. Run setup commands (if configured) - validates commands first
    5. Update .gitignore
    6. Create workspace file
    7. Create startup script
    8. Create VSCode task
    9. Create status file
    10. Launch VSCode
    11. Create and save session

    On failure after folder creation: cleans up working folder.
    """
    workspace_base = vscodeclaude_config["workspace_base"]
    repo_url = repo_config.get("repo_url", "")
    repo_short_name = get_repo_short_name(repo_config)
    repo_full_name = get_repo_full_name(repo_config)
    issue_number = issue["number"]
    issue_url = issue.get("url", "")
    status = get_issue_status(issue)

    # Trust before any side effect: a rate limit here leaves no folder behind
    untrusted = _is_untrusted_body(issue_manager, issue)
    display_title = "" if untrusted else issue["title"]

    # Build folder path
    folder_path = get_working_folder_path(workspace_base, repo_short_name, issue_number)
    folder_str = str(folder_path)

    # Create working folder
    create_working_folder(folder_path)

    try:
        _prepare_checkout(folder_path, repo_url, branch_name, repo_vscodeclaude_config)

        # Create workspace file
        folder_name = folder_path.name
        workspace_file = create_workspace_file(
            workspace_base=workspace_base,
            folder_name=folder_name,
            issue_number=issue_number,
            issue_title=display_title,
            status=status,
            repo_name=repo_short_name,
        )

        # Create startup script with session folder path for MCP environment variables
        script_path = create_startup_script(
            folder_path=folder_path,
            issue_number=issue_number,
            issue_title=display_title,
            status=status,
            repo_name=repo_short_name,
            issue_url=issue_url,
            is_intervention=is_intervention,
            timeout=DEFAULT_PROMPT_TIMEOUT,
            session_folder_path=folder_path,
            skip_github_install=skip_github_install,
            untrusted_body=untrusted,
        )

        # Create VSCode task
        create_vscode_task(folder_path, script_path)

        # Create status file
        create_status_file(
            folder_path=folder_path,
            issue_number=issue_number,
            issue_title=display_title,
            status=status,
            repo_full_name=repo_full_name,
            branch_name=branch_name or "main",
            issue_url=issue_url,
            is_intervention=is_intervention,
            untrusted_body=untrusted,
        )

        # Launch VSCode (MCP environment variables are set by session_setup):
        # MCP_CODER_PROJECT_DIR points to the session's working directory,
        # MCP_CODER_VENV_DIR to the mcp-coder (tool) venv
        pid = launch_vscode(workspace_file, folder_path)

        # Build and save session
        session = build_session(
            folder=folder_str,
            repo=repo_full_name,
            issue_number=issue_number,
            status=status,
            vscode_pid=pid,
            is_intervention=is_intervention,
        )
        add_session(session)

        logger.info(
            "Started session for issue #%d in %s",
            issue_number,
            folder_str,
        )

        return session

    except Exception:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        # Cleanup working folder on failure
        if folder_path.exists():
            try:
                shutil.rmtree(folder_path, onerror=_remove_readonly)  # pylint: disable=deprecated-argument  # onexc requires Python 3.12+
            except Exception as cleanup_error:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
                logger.warning(
                    "Failed to cleanup folder %s: %s",
                    folder_path,
                    cleanup_error,
                )
        raise


def process_eligible_issues(
    repo_name: str,
    repo_config: dict[str, str],
    vscodeclaude_config: VSCodeClaudeConfig,
    max_sessions: int,
    current_count: int,
    all_cached_issues: list[IssueData] | None = None,
    skip_github_install: bool = False,
    log_level: int | None = None,
    outcomes: list[LaunchOutcome] | None = None,
) -> list[VSCodeClaudeSession]:
    """Process eligible issues for a repository.

    Args:
        repo_name: Repository config name used to load per-repo VSCodeClaude config.
        repo_config: Repository config dict containing at minimum ``repo_url``.
        vscodeclaude_config: Global VSCodeClaude config (workspace_base, max_sessions, etc.).
        max_sessions: Maximum number of concurrent sessions allowed across all repos.
        current_count: Running count of active+restarted+newly-launched sessions across
            all repos in this command run. Tracked by the caller so capacity decisions
            are consistent across the per-repo loop.
        all_cached_issues: Pre-fetched list of all issues for the repo. When provided,
            ``get_all_cached_issues`` is not called, avoiding a duplicate-protection
            cache miss. Defaults to ``None``, in which case issues are fetched from
            cache as before (backward-compatible).
        skip_github_install: If True, skip installing packages from GitHub.
        log_level: Level of the "has no linked branch" log line; ``None``
            logs it at ERROR.
        outcomes: Optional caller-owned sink; gets one ``started`` outcome per
            launched session and one repo-level ``skipped`` outcome when
            capacity stops eligible issues from starting.

    Returns:
        List of sessions that were started during this call.

    The function:
    - Skips immediately if max sessions are reached.
    - Fetches issues from cache only when ``all_cached_issues`` is not supplied.
    - Filters eligible issues, skips those with existing sessions or missing branches.
    - Starts new sessions up to the remaining available slot count.
    """
    if current_count >= max_sessions:
        logger.debug(
            "Already at max sessions (%d/%d), skipping",
            current_count,
            max_sessions,
        )
        if outcomes is not None:
            record_outcome(
                outcomes,
                get_repo_full_name(repo_config),
                None,
                "skipped",
                f"at capacity ({current_count}/{max_sessions})",
            )
        return []

    # Get GitHub username
    github_username = get_github_username()

    # Get repo full name for session lookup
    repo_full_name = get_repo_full_name(repo_config)

    # Create managers using direct imports
    # Build repo_url from repo_full_name for proper instantiation
    repo_url = f"https://github.com/{repo_full_name}"
    logger.debug(
        "process_eligible_issues: processing repo %s (url: %s)",
        repo_full_name,
        repo_url,
    )
    issue_manager = IssueManager(repo_url=repo_url)

    # Get all cached issues and filter for vscodeclaude eligibility
    if all_cached_issues is None:
        logger.debug(
            "process_eligible_issues: no pre-fetched issues provided, fetching from cache"
        )
        all_cached_issues = get_all_cached_issues(
            RepoIdentifier.from_full_name(repo_full_name),
            issue_manager=issue_manager,
            force_refresh=False,
            cache_refresh_minutes=get_cache_refresh_minutes(),
        )
    eligible_issues = _filter_eligible_vscodeclaude_issues(
        all_cached_issues, github_username
    )

    # Filter to statuses that are eligible for sessions (config-driven)
    actionable_issues: list[IssueData] = [
        issue
        for issue in eligible_issues
        if is_status_eligible_for_session(get_issue_status(issue))
    ]

    # Filter out issues that already have sessions
    issues_to_start: list[IssueData] = []
    for issue in actionable_issues:
        existing = get_session_for_issue(
            repo_full_name,
            issue["number"],
            workspace_base=vscodeclaude_config["workspace_base"],
        )
        if existing is None:
            issues_to_start.append(issue)

    # Load repo-specific config
    repo_vscodeclaude_config = load_repo_vscodeclaude_config(repo_name)

    # Start new sessions up to max
    started_sessions: list[VSCodeClaudeSession] = []
    available_slots = max_sessions - current_count
    if len(issues_to_start) > available_slots:
        record_outcome(
            outcomes,
            repo_full_name,
            None,
            "skipped",
            f"at capacity: {len(issues_to_start) - available_slots} "
            "eligible issue(s) not started",
        )

    branch_cache = BranchLookupCache.load(IssueBranchManager(repo_url=repo_url))
    try:
        for issue in issues_to_start[:available_slots]:
            try:
                # Get issue status
                status = get_issue_status(issue)

                # Get linked branch
                branch_name = lookup_branch(branch_cache, issue)

                # Check if status requires linked branch
                if status_requires_linked_branch(status) and branch_name is None:
                    logger.log(
                        logging.ERROR if log_level is None else log_level,
                        "Issue #%d at %s has no linked branch - skipping",
                        issue["number"],
                        status,
                    )
                    continue

                # Prepare and launch session
                session = prepare_and_launch_session(
                    issue=issue,
                    repo_config=repo_config,
                    vscodeclaude_config=vscodeclaude_config,
                    repo_vscodeclaude_config=repo_vscodeclaude_config,
                    branch_name=branch_name,
                    issue_manager=issue_manager,
                    is_intervention=False,
                    skip_github_install=skip_github_install,
                )
                started_sessions.append(session)
                record_outcome(
                    outcomes, repo_full_name, issue["number"], "started", status
                )

            except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
                raise_if_rate_limited(e)
                logger.error(
                    "Failed to start session for issue #%d: %s",
                    issue["number"],
                    str(e),
                )
    finally:
        branch_cache.save()

    return started_sessions


def regenerate_session_files(
    session: VSCodeClaudeSession,
    issue: IssueData,
) -> Path:
    """Regenerate all session files with fresh issue data.

    Args:
        session: Current session data
        issue: Fresh issue data from GitHub API

    Returns:
        Path to the startup script

    Regenerates:
    - Startup script (.bat/.sh) with current issue title/URL
    - VSCode task (.vscode/tasks.json)
    - Status file (.vscodeclaude_status.txt)
    - Workspace file (.code-workspace)

    Body trust is looked up afresh on every call, before the first write, so a
    rate limit leaves the existing files untouched.
    """
    issue_manager = IssueManager(repo_url=f"https://github.com/{session['repo']}")
    untrusted = _is_untrusted_body(issue_manager, issue)
    display_title = "" if untrusted else issue["title"]

    folder_path = Path(session["folder"])
    repo_full_name = session["repo"]
    repo_short_name = get_repo_short_name_from_full(repo_full_name)
    issue_number = issue["number"]
    issue_url = issue.get("url", "")
    status = get_issue_status(issue)
    is_intervention = session.get("is_intervention", False)

    # Detached HEAD or any failure yields None -> explicit "main" fallback.
    branch_name = get_current_branch_name(folder_path) or "main"

    # Regenerate startup script with session folder path for MCP environment variables
    script_path = create_startup_script(
        folder_path=folder_path,
        issue_number=issue_number,
        issue_title=display_title,
        status=status,
        repo_name=repo_short_name,
        issue_url=issue_url,
        is_intervention=is_intervention,
        timeout=DEFAULT_PROMPT_TIMEOUT,
        session_folder_path=folder_path,
        untrusted_body=untrusted,
    )

    # Regenerate VSCode task
    create_vscode_task(folder_path, script_path)

    # Regenerate status file
    create_status_file(
        folder_path=folder_path,
        issue_number=issue_number,
        issue_title=display_title,
        status=status,
        repo_full_name=repo_full_name,
        branch_name=branch_name,
        issue_url=issue_url,
        is_intervention=is_intervention,
        untrusted_body=untrusted,
    )

    # Regenerate workspace file
    workspace_base = folder_path.parent
    folder_name = folder_path.name
    create_workspace_file(
        workspace_base=str(workspace_base),
        folder_name=folder_name,
        issue_number=issue_number,
        issue_title=display_title,
        status=status,
        repo_name=repo_short_name,
    )

    logger.debug(
        "Regenerated session files for issue #%d",
        issue_number,
    )

    return script_path
