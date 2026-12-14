"""Session orchestration for vscodeclaude: one VSCode/Claude session per issue.

Responsibility:
    Prepares, launches, restarts and cleans up VSCode sessions for issues that
    need human action. Branch rules, decision matrix, scenarios and state
    transitions: docs/coordinator-vscodeclaude.md ("Session decision rules").

Not here:
    - Starting Jenkins jobs for bot statuses → `workflows.coordinator`
    - Showing sessions in the hub window → `hub`
"""

# Assessment (pure layers + orchestration)
from .assessment import (
    apply_assessments,
    build_active_session_set,
    build_assessments,
    render_explain,
)
from .assessment_layers import (
    IssueFacts,
    assess_issue_state,
    assess_liveness,
    assess_session,
    assess_transition,
    decide,
)

# Audit trail
from .audit import (
    append_run,
    assessment_to_record,
    get_audit_file_path,
)

# Cleanup
from .cleanup import (
    cleanup_stale_sessions,
    delete_session_folder,
    get_stale_sessions,
)

# Configuration
from .config import (
    get_github_username,
    load_repo_vscodeclaude_config,
    load_vscodeclaude_config,
    repo_full_name_from_url,
    sanitize_folder_name,
)

# Launch cycle and status data
from .cycle import (
    StatusData,
    collect_status,
    rate_limit_or_raise,
    run_launch_cycle,
)

# Detection (Windows / IO boundary)
from .detection import (
    DetectionSnapshot,
    capture_detection_snapshot,
    check_vscode_running,
    clear_vscode_process_cache,
    clear_vscode_window_cache,
    gather_signals,
)

# Per-repo launch batch
from .eligible_launch import process_eligible_issues

# Helpers (re-exported for backward compatibility)
from .helpers import (
    TO_BE_DELETED_FILENAME,
    add_to_be_deleted,
    get_stage_display_name,
    load_to_be_deleted,
    remove_from_to_be_deleted,
    truncate_title,
)

# Intervention
from .intervention import run_intervention
from .issue_cache import build_cached_issues_by_repo

# Issue filtering
from .issues import (
    _filter_eligible_vscodeclaude_issues,
    get_cached_eligible_vscodeclaude_issues,
    get_eligible_vscodeclaude_issues,
    get_human_action_labels,
)

# Session launch
from .session_launch import (
    launch_vscode,
    prepare_and_launch_session,
    regenerate_session_files,
    validate_target_repo,
)

# Session restart
from .session_restart import restart_closed_sessions

# Session management
from .sessions import (
    add_session,
    get_session_for_issue,
    get_sessions_file_path,
    load_sessions,
    load_sessions_strict,
    remove_session,
    save_sessions,
    update_session_pid,
    warn_orphan_folders,
)

# Session spec and launcher
from .startup_script import create_startup_script

# Status
from .status import (
    check_folder_dirty,
    display_status_table,
    get_folder_git_status,
    get_issue_current_status,
    get_next_action,
    is_issue_closed,
    is_session_stale,
    status_rows,
)

# Status banner file
from .status_file import create_status_file

# Types and constants
from .types import (
    DEFAULT_MAX_SESSIONS,
    DEFAULT_PROMPT_TIMEOUT,
    Decision,
    DetectionSignals,
    IssueState,
    LaunchCycleResult,
    LaunchOutcome,
    LaunchOutcomeKind,
    LivenessRule,
    LivenessVerdict,
    RepoVSCodeClaudeConfig,
    SessionAction,
    SessionAssessment,
    StatusRow,
    Transition,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    VSCodeClaudeSessionStore,
)

# Workspace setup
from .workspace import (
    create_vscode_task,
    create_workspace_file,
    run_setup_commands,
    update_gitignore,
    validate_mcp_json,
    validate_setup_commands,
)
from .workspace_git import (
    create_working_folder,
    get_working_folder_path,
    setup_git_repo,
)

__all__ = [
    # Types
    "VSCodeClaudeSession",
    "VSCodeClaudeSessionStore",
    "VSCodeClaudeConfig",
    "RepoVSCodeClaudeConfig",
    # Assessment types
    "LivenessRule",
    "SessionAction",
    "DetectionSignals",
    "LivenessVerdict",
    "IssueState",
    "Transition",
    "Decision",
    "SessionAssessment",
    # Assessment (pure layers + orchestration)
    "IssueFacts",
    "assess_liveness",
    "assess_issue_state",
    "assess_transition",
    "decide",
    "assess_session",
    "build_assessments",
    "apply_assessments",
    "render_explain",
    # Audit trail
    "get_audit_file_path",
    "append_run",
    "assessment_to_record",
    # Detection (Windows / IO boundary)
    "DetectionSnapshot",
    "capture_detection_snapshot",
    "gather_signals",
    # Constants
    "DEFAULT_MAX_SESSIONS",
    "DEFAULT_PROMPT_TIMEOUT",
    # Session management
    "get_sessions_file_path",
    "load_sessions",
    "load_sessions_strict",
    "save_sessions",
    "check_vscode_running",
    "clear_vscode_process_cache",
    "clear_vscode_window_cache",
    "get_session_for_issue",
    "add_session",
    "remove_session",
    "build_active_session_set",
    "update_session_pid",
    "warn_orphan_folders",
    # Configuration
    "load_vscodeclaude_config",
    "load_repo_vscodeclaude_config",
    "get_github_username",
    "sanitize_folder_name",
    "repo_full_name_from_url",
    # Launch cycle and status data
    "LaunchCycleResult",
    "LaunchOutcome",
    "LaunchOutcomeKind",
    "StatusData",
    "build_cached_issues_by_repo",
    "collect_status",
    "rate_limit_or_raise",
    "run_launch_cycle",
    # Intervention
    "run_intervention",
    # Issue filtering
    "get_human_action_labels",
    "get_eligible_vscodeclaude_issues",
    "get_cached_eligible_vscodeclaude_issues",
    "_filter_eligible_vscodeclaude_issues",
    # Workspace setup
    "get_working_folder_path",
    "create_working_folder",
    "setup_git_repo",
    "validate_mcp_json",
    "validate_setup_commands",
    "run_setup_commands",
    "update_gitignore",
    "create_workspace_file",
    "create_startup_script",
    "create_vscode_task",
    "create_status_file",
    # Session launch
    "launch_vscode",
    "prepare_and_launch_session",
    "process_eligible_issues",
    "regenerate_session_files",
    "validate_target_repo",
    # Session restart
    "restart_closed_sessions",
    # Helpers
    "TO_BE_DELETED_FILENAME",
    "add_to_be_deleted",
    "get_stage_display_name",
    "load_to_be_deleted",
    "remove_from_to_be_deleted",
    "truncate_title",
    # Status
    "get_issue_current_status",
    "is_issue_closed",
    "is_session_stale",
    "check_folder_dirty",
    "get_folder_git_status",
    "get_next_action",
    "display_status_table",
    "status_rows",
    "StatusRow",
    # Cleanup
    "get_stale_sessions",
    "delete_session_folder",
    "cleanup_stale_sessions",
]
