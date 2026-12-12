"""Session orchestration for vscodeclaude feature.

Main functions for preparing, launching, and managing sessions.

Session Lifecycle Rules:
- Sessions are created for issues at human_action statuses with commands
- Eligible statuses: status-01:created, status-04:plan-review, status-07:code-review
- Ineligible: bot_pickup (02, 05, 08), bot_busy (03, 06, 09), pr-created (10)

Branch Handling Rules:
- status-01:created: Use linked branch if exists, fall back to 'main' if not
- status-04:plan-review: REQUIRE linked branch, skip if missing
- status-07:code-review: REQUIRE linked branch, skip if missing

Restart Behavior:
- Every restart runs 'git fetch origin' to sync with remote
- status-01 restarts: Stay on current branch, fetch only
- status-04/07 restarts: Verify linked branch, checkout if different, pull
- Status changes (01→04): Auto-switch to linked branch if repo is clean

Branch Verification on Restart:
1. git fetch origin (always, all statuses)
2. If status-04/07:
   a. Get linked branch from GitHub API
   b. If no linked branch → skip restart, show "!! No branch"
   c. Check repo dirty (git status --porcelain)
   d. If dirty → skip restart, show "!! Dirty"
   e. git checkout <linked_branch>
   f. git pull
   g. If git error → skip restart, show "!! Git error"
3. Update .vscodeclaude_status.txt with branch name
4. Regenerate session files
5. Launch VSCode

Cleanup Behavior:
- Stale sessions (status changed, closed, bot stage, pr-created) eligible for --cleanup
- Dirty folders (uncommitted changes) require manual cleanup, never auto-deleted

Dirty Folder Protection:
- Sessions with uncommitted git changes are never auto-deleted
- Display shows "!! Manual cleanup" for these cases
- Dirty detection: any output from 'git status --porcelain'

Status Table Indicators:
- (active): VSCode is running
- !! No branch: status-04/07 without linked branch
- !! Dirty: Repo has uncommitted changes, can't switch branch
- !! Git error: Git operation failed
- → Needs branch: Eligible issue at status-04/07 needs linked branch
- Blocked (dependency): Open native blocker; kept, not restarted
- → Delete (with --cleanup): Session is stale or label-blocked (ignore label)
- → Restart: Normal restart needed
- → Create and start: New session can be created

Intervention Sessions:
- Follow same branch rules as normal sessions
- is_intervention flag doesn't affect branch requirements

---

## Decision Matrix: Session Actions by State

### Launch Behavior (New Sessions)

| Status | Branch State | Action | Reason |
|--------|--------------|--------|--------|
| 01:created | No linked | Launch on `main` | Fallback allowed for status-01 |
| 01:created | Has linked | Launch on linked | Use linked branch if available |
| 04:plan-review | No linked | Skip, log error | Branch required for status-04 |
| 04:plan-review | Has linked | Launch on linked | Normal flow |
| 04:plan-review | Multiple linked | Skip, log error | Ambiguous branch state |
| 07:code-review | No linked | Skip, log error | Branch required for status-07 |
| 07:code-review | Has linked | Launch on linked | Normal flow |
| 07:code-review | Multiple linked | Skip, log error | Ambiguous branch state |
| 10:pr-created | Any | No session | PR-created issues don't need sessions |

### Restart Behavior (Existing Sessions)

| Status | Branch | VSCode | Folder | Blocked | Git Fetch | Action | Indicator |
|--------|--------|--------|--------|---------|-----------|--------|-----------|
| 01 | Any | Running | Any | No | - | No action | (active) |
| 01 | Any | Closed | Clean | No | Success | Restart, stay on branch | → Restart |
| 01 | Any | Closed | Dirty | No | Success | Skip | !! Dirty |
| 01 | Any | Closed | Clean | Yes | - | Delete (with --cleanup) | → Delete (with --cleanup) |
| 01 | Any | Closed | Clean | No | Failed | Skip | !! Git error |
| 04 | No linked | Closed | Clean | No | Success | Skip | !! No branch |
| 04 | Multiple | Closed | Clean | No | Success | Skip | !! Multi-branch |
| 04 | Has linked | Running | Any | No | - | No action | (active) |
| 04 | Has linked | Closed | Dirty | No | Success | Skip | !! Dirty |
| 04 | Has linked | Closed | Clean | No | Failed | Skip | !! Git error |
| 04 | Has linked | Closed | Clean | No | Success | Checkout + pull + restart | → Restart |
| 04 | Has linked | Closed | Clean | Yes | - | Delete (with --cleanup) | → Delete (with --cleanup) |
| 07 | No linked | Closed | Clean | No | Success | Skip | !! No branch |
| 07 | Multiple | Closed | Clean | No | Success | Skip | !! Multi-branch |
| 07 | Has linked | Running | Any | No | - | No action | (active) |
| 07 | Has linked | Closed | Dirty | No | Success | Skip | !! Dirty |
| 07 | Has linked | Closed | Clean | No | Failed | Skip | !! Git error |
| 07 | Has linked | Closed | Clean | No | Success | Checkout + pull + restart | → Restart |
| 07 | Has linked | Closed | Clean | Yes | - | Delete (with --cleanup) | → Delete (with --cleanup) |
| Any | Any | Closed | Clean | Native | - | Hold | Blocked (dependency) |

Blocked = Yes means an ignore label; Native means an open native "blocked by"
issue and no other reason to delete the session.

**Priority Order for Restart Decisions:**
1. VSCode running → (active)
2. Skip reason (no branch/dirty/git error/multi-branch) → !! indicators
3. Ignore label → → Delete (with --cleanup)
4. Stale (status changed to ineligible) → → Delete (with --cleanup)
5. Open native blocker → Blocked (dependency); replaces only a Restart that
   already passed the guard. A stale, closed or unassigned session is still
   deleted, and the time guard's skip ("inactive less than 5 min, waiting
   before acting") still beats it.
6. Normal flow → → Restart

### Status Display (No Existing Session)

| Status | Branch State | Issue State | Indicator |
|--------|--------------|-------------|-----------|
| 01 | Any | Open, eligible | → Create and start |
| 04 | No linked | Open, eligible | → Needs branch |
| 04 | Multiple linked | Open, eligible | → Needs branch |
| 04 | Has linked | Open, eligible | → Create and start |
| 07 | No linked | Open, eligible | → Needs branch |
| 07 | Multiple linked | Open, eligible | → Needs branch |
| 07 | Has linked | Open, eligible | → Create and start |
| 10:pr-created | Any | Open | (No session row) |

---

## Common Scenarios

### Scenario 1: Fresh Planning Session
```
Status: 04:plan-review
Branch: feature/issue-123 (linked)
VSCode: Not running
Folder: Does not exist
Action: Create folder, clone, checkout feature/issue-123, launch VSCode
```

### Scenario 2: Planning Approved, Status Changed
```
Initial: Status 04:plan-review on feature/issue-123
User approves plan, status changes to 05:bot-pickup
VSCode: Running
Action: No restart (bot status ineligible), marked stale for cleanup
Display: "→ Delete (with --cleanup)"
```

### Scenario 3: Restart After VSCode Closed
```
Status: 07:code-review
Branch: feature/issue-123 (linked)
VSCode: Closed (user closed it)
Folder: Clean (no uncommitted changes)
Restart flow:
  1. git fetch origin
  2. Get linked branch: feature/issue-123
  3. Check dirty: Clean
  4. git checkout feature/issue-123
  5. git pull
  6. Regenerate session files
  7. Launch VSCode
```

### Scenario 4: Restart Blocked by Uncommitted Work
```
Status: 04:plan-review
Branch: feature/issue-123 (linked)
VSCode: Closed
Folder: Dirty (user made changes)
Action: Skip restart
Display: "!! Dirty"
Reason: Can't switch branches with uncommitted changes
```

### Scenario 5: Issue Moved to Code Review, No Branch
```
Status: 07:code-review
Branch: None linked (forgot to link in GitHub)
VSCode: Closed
Action: Skip restart
Display: "!! No branch"
Reason: Status-07 requires linked branch
```

### Scenario 6: Multiple Branches Linked
```
Status: 04:plan-review
Branch: Multiple branches linked to issue in GitHub
VSCode: Closed
Action: Skip restart
Display: "!! Multi-branch"
Reason: Ambiguous which branch to use
Fix: Unlink all but one branch in GitHub
```

### Scenario 7: Status-01 Without Branch
```
Status: 01:created
Branch: No linked branch
VSCode: Not running
Folder: Does not exist
Action: Create folder, clone, checkout main, launch VSCode
Display: "→ Create and start"
Reason: Status-01 allows fallback to main
```

### Scenario 8: Network Failure on Restart
```
Status: 04:plan-review
Branch: feature/issue-123 (linked)
VSCode: Closed
Folder: Clean
git fetch origin: FAILS (network down)
Action: Skip restart
Display: "!! Git error"
Reason: Can't proceed without fetch
```

---

## State Transitions

```
NEW ISSUE (status-01:created)
    ├─► Has linked branch → Launch on linked branch
    └─► No linked branch → Launch on main

PLANNING PHASE (status-04:plan-review)
    ├─► Has linked branch + clean → Launch/restart
    ├─► Has linked branch + dirty → Skip (!! Dirty)
    ├─► No linked branch → Skip (!! No branch)
    └─► Multiple branches → Skip (!! Multi-branch)

CODE REVIEW (status-07:code-review)
    ├─► Has linked branch + clean → Launch/restart
    ├─► Has linked branch + dirty → Skip (!! Dirty)
    ├─► No linked branch → Skip (!! No branch)
    └─► Multiple branches → Skip (!! Multi-branch)

PR CREATED (status-10:pr-created)
    └─► No session created (displayed separately)
```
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
