"""Type definitions and constants for vscodeclaude feature."""

import json
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, NamedTuple, NotRequired, TypedDict


class VSCodeClaudeSession(TypedDict):
    """Single session tracking data."""

    folder: str  # Full path to working folder
    repo: str  # "owner/repo" format
    issue_number: int
    status: str  # e.g., "status-07:code-review"
    vscode_pid: int | None
    vscode_pid_create_time: float | None  # Unix epoch seconds from psutil
    started_at: str  # ISO 8601
    restarted_at: NotRequired[str]  # ISO 8601 UTC, set on each restart
    is_intervention: bool
    # Persisted liveness baseline ("never observed" until first apply() run).
    last_active: bool | None
    last_active_rule: str | None
    # ISO 8601 UTC; when the session was first assessed inactive outside grace.
    inactive_since: NotRequired[str]


class LivenessRule(StrEnum):
    """Which detection rule decided a session's liveness verdict."""

    TITLE = "title"
    SETUP = "setup_process"
    PID = "pid"
    CMDLINE = "cmdline"
    NO_ARTIFACTS = "no_artifacts"
    NO_MATCH = "no_match"
    NO_WINDOW = "no_window"


class SessionAction(StrEnum):
    """The next action decided for a session."""

    KEEP_ACTIVE = "keep_active"
    RESTART = "restart"
    DELETE = "delete"
    REMOVE_MISSING = "remove_missing"
    INVESTIGATE_ZOMBIE = "investigate_zombie"
    SKIP = "skip"
    HOLD = (
        "hold"  # eligible but blocked by an open native dependency: kept, not restarted
    )


WindowCheck = Literal["closed", "possibly_open", "cant_tell"]
"""Result of the silent macOS check for a session's VS Code window."""


@dataclass(frozen=True)
class DetectionSignals:
    """Immutable detection inputs captured at the IO/Windows boundary."""

    folder_exists: bool
    title_match: bool
    cmdline_match: bool
    pid_alive: bool
    found_pid: int | None
    age_seconds: float
    within_grace: bool  # plain bool, computed in gather_signals (Step 4)
    directory_empty: bool  # plain bool, computed in gather_signals (Step 4)
    window_count: int  # VSCode windows seen in the snapshot (diagnostic)
    title_authoritative: bool  # a title miss is trusted (past grace only)
    # min(age since inactive_since, age_seconds); None without a usable stamp.
    inactive_seconds: float | None = None
    setup_match: bool = False  # a setup process runs for this folder
    windows_uncheckable: bool = False  # automatic DELETE / RESTART are held
    window_check: WindowCheck | None = None  # macOS only; None elsewhere
    window_remembered: bool = False  # title_match is a remembered "listed" answer


@dataclass(frozen=True)
class LivenessVerdict:
    """Result of the liveness layer."""

    active: bool
    rule: LivenessRule


@dataclass(frozen=True)
class IssueState:
    """Result of the issue-state layer."""

    is_open: bool
    is_stale: bool
    is_blocked: bool
    is_unassigned: bool
    is_eligible: bool
    stale_target: str | None = None
    blocked_label: str | None = None  # matching ignore label, as written on the issue
    dependency_blocked: bool = False  # open native "blocked by" issue
    # The issue could not be loaded, on every path: no or empty cache, failed
    # or empty single fetch, empty issue, or unknown state.
    unknown: bool = False
    is_ineligible: bool = False  # current status needs no session
    no_status_label: bool = False  # the issue has no ``status-*`` label at all


@dataclass(frozen=True)
class Transition:
    """Result of the transition layer."""

    flipped_to_inactive: bool  # active -> inactive flip flag
    prior_last_active: bool | None  # persisted baseline (log/audit only)
    # Seconds the session has been inactive; None = not stamped yet.
    inactive_seconds: float | None = None


@dataclass(frozen=True)
class Decision:
    """Result of the decision layer."""

    action: SessionAction
    reason: str
    destructive: bool


DirtyReason = Literal["uncommitted", "unpushed", "stash"]
"""Why a folder is Dirty: the first of these found, in this order."""


@dataclass(frozen=True)
class SessionAssessment:
    """Aggregated, frozen assessment built once per session per run.

    Embeds the four typed sub-results (``verdict``/``issue_state``/
    ``transition``/``decision``); it is not a flattened bag of fields.
    Consumers read ``a.verdict.active``, ``a.decision.action``, etc.
    """

    folder: str
    signals: DetectionSignals
    verdict: LivenessVerdict
    issue_state: IssueState
    transition: Transition
    decision: Decision
    # Git status string computed once at build time ("Clean"/"Dirty"/"Missing"/
    # "No Git"/"Error"). Carried so later readers see the SAME snapshot that
    # fed ``decide`` instead of re-running git (TOCTOU-free determinism).
    git_status: str = ""
    # Set only when git_status == "Dirty".
    dirty_reason: DirtyReason | None = None

    def _flatten(self) -> dict[str, Any]:
        """Flatten signals + the four typed sub-results into a JSON-safe dict.

        Single shared source for ``to_audit_record`` and ``to_explain`` so the
        audit trail and the Next Action tooltip cannot drift.

        Returns:
            A JSON-safe dict of the folder, signals, and the four typed
            sub-results.
        """
        issue_state: dict[str, Any] = {
            "is_open": self.issue_state.is_open,
            "is_stale": self.issue_state.is_stale,
            "is_blocked": self.issue_state.is_blocked,
            "is_unassigned": self.issue_state.is_unassigned,
            "is_eligible": self.issue_state.is_eligible,
            "stale_target": self.issue_state.stale_target,
            "blocked_label": self.issue_state.blocked_label,
            "dependency_blocked": self.issue_state.dependency_blocked,
        }
        # Only when set, so output for known facts stays unchanged.
        if self.issue_state.unknown:
            issue_state["unknown"] = True
        if self.issue_state.no_status_label:
            issue_state["no_status_label"] = True
        return {
            "folder": self.folder,
            "signals": {
                "folder_exists": self.signals.folder_exists,
                "title_match": self.signals.title_match,
                "cmdline_match": self.signals.cmdline_match,
                "pid_alive": self.signals.pid_alive,
                "found_pid": self.signals.found_pid,
                "age_seconds": self.signals.age_seconds,
                "within_grace": self.signals.within_grace,
                "directory_empty": self.signals.directory_empty,
                "window_count": self.signals.window_count,
                "title_authoritative": self.signals.title_authoritative,
                "inactive_seconds": self.signals.inactive_seconds,
                "setup_match": self.signals.setup_match,
                "windows_uncheckable": self.signals.windows_uncheckable,
                "window_check": self.signals.window_check,
                "window_remembered": self.signals.window_remembered,
            },
            "verdict": {
                "active": self.verdict.active,
                "rule": self.verdict.rule.value,
            },
            "issue_state": issue_state,
            "transition": {
                "flipped_to_inactive": self.transition.flipped_to_inactive,
                "prior_last_active": self.transition.prior_last_active,
                "inactive_seconds": self.transition.inactive_seconds,
            },
            "decision": {
                "action": self.decision.action.value,
                "reason": self.decision.reason,
                "destructive": self.decision.destructive,
            },
            "git_status": self.git_status,
        }

    def to_audit_record(self, session: "VSCodeClaudeSession") -> dict[str, Any]:
        """ONE serializer behind the audit trail, matching ``to_explain``.

        Returns:
            The flattened assessment dict enriched with the session's repo,
            issue number, and status.
        """
        record = self._flatten()
        record["repo"] = session["repo"]
        record["issue_number"] = session["issue_number"]
        record["status"] = session["status"]
        return record

    def to_explain(self) -> str:
        """Human-readable single-session dump (delegates to the same flattening).

        Returns:
            A newline-separated text block of the folder, signals, and the four
            typed sub-results.
        """
        data = self._flatten()
        lines = [f"folder: {data['folder']}"]
        for section in ("signals", "verdict", "issue_state", "transition", "decision"):
            lines.append(f"{section}:")
            for key, value in data[section].items():
                lines.append(f"  {key}: {value}")
        lines.append(f"git_status: {data['git_status']}")
        return "\n".join(lines)


class VSCodeClaudeSessionStore(TypedDict):
    """Session storage file structure."""

    sessions: list[VSCodeClaudeSession]
    last_updated: str  # ISO 8601


class VSCodeClaudeConfig(TypedDict):
    """Configuration for vscodeclaude feature."""

    workspace_base: str
    max_sessions: int


class RepoVSCodeClaudeConfig(TypedDict, total=False):
    """Per-repo vscodeclaude config (extends existing repo config)."""

    setup_commands_windows: list[str]
    setup_commands_linux: list[str]
    setup_commands_macos: list[str]


class LaunchCycleResult(NamedTuple):
    """Data of one launch cycle; the summary lines are already logged."""

    restarted: list[VSCodeClaudeSession]
    started: list[VSCodeClaudeSession]
    current_count: int  # active + restarted + started
    max_sessions: int
    active_folders: list[str]  # folders whose assessment is active


ISSUE_YOUR_TURN_ID = "issue_your_turn"
"""``internal_id`` of ``status-11q``: handed back to the author; no session starts."""


# Action kinds of status rows for eligible issues that have no session.
StatusRowKind = Literal["create", "create_untrusted", "needs_branch", "awaiting_merge"]


class StatusRow(NamedTuple):
    """One status row: issue key, folder, action kind and display texts."""

    repo_full_name: str
    number: int
    folder: str | None  # session folder path; None for no-session rows
    kind: SessionAction | StatusRowKind  # decided action for session rows
    status: str  # status label text
    git: str  # git status text ("-" without session)
    vscode: str  # VSCode liveness text ("-" without session)
    action: str  # next action text


# Kinds of launch-cycle outcomes recorded into a caller-owned sink.
LaunchOutcomeKind = Literal[
    "started", "restarted", "deleted", "removed_missing", "skipped"
]


class LaunchOutcome(NamedTuple):
    """One action (or deliberate non-action) of the launch cycle."""

    repo: str  # full name, owner/repo
    issue: int | None  # None for repo-level outcomes (capacity)
    kind: LaunchOutcomeKind
    reason: str
    at: datetime  # UTC, stamped when recorded


def record_outcome(
    outcomes: list[LaunchOutcome] | None,
    repo: str,
    issue: int | None,
    kind: LaunchOutcomeKind,
    reason: str,
) -> None:
    """Append a LaunchOutcome stamped now (UTC); no-op when outcomes is None.

    Args:
        outcomes: Caller-owned sink, appended in place; None records nothing.
        repo: Repository full name (``owner/repo``).
        issue: Issue number, or None for a repo-level outcome.
        kind: Outcome kind.
        reason: Short human-readable reason.
    """
    if outcomes is None:
        return
    outcomes.append(LaunchOutcome(repo, issue, kind, reason, datetime.now(UTC)))


# Default max sessions
DEFAULT_MAX_SESSIONS: int = 3

# Default timeout for mcp-coder prompt calls in startup scripts (seconds)
DEFAULT_PROMPT_TIMEOUT: int = 300  # 5 minutes


@dataclass(frozen=True)
class SessionSpec:
    """Typed launch-time/run-time contract for a vscodeclaude session.

    Written by ``startup_script.create_startup_script`` at launch time and consumed
    by ``session_setup`` at run time. Ephemeral and gitignored: regenerated on
    every restart, so it carries no version field.
    """

    issue_number: int | None  # None: repo session without an issue
    title: str
    repo: str
    status: str
    issue_url: str
    emoji: str
    commands: list[str]
    timeout: int
    mcp_config: str  # e.g. ".mcp.json" / ".mcp.linux.json"
    mcp_coder_install_path: str  # coordinator install dir (holds .venv)
    is_intervention: bool
    # Default keeps spec files written before this field loadable.
    untrusted_body: bool = False


# Filename for the per-session spec JSON written at launch time.
SESSION_SPEC_FILENAME: str = ".vscodeclaude_session.json"


def write_session_spec(folder: Path, spec: SessionSpec) -> Path:
    """Serialize ``spec`` to ``<folder>/.vscodeclaude_session.json``.

    Args:
        folder: Session folder to write the spec into.
        spec: The session spec to persist.

    Returns:
        The path to the written JSON file.
    """
    path = folder / SESSION_SPEC_FILENAME
    path.write_text(json.dumps(asdict(spec), indent=2), encoding="utf-8")
    return path


def read_session_spec(folder: Path) -> SessionSpec:
    """Load the session spec from ``<folder>/.vscodeclaude_session.json``.

    Keys the spec no longer declares are dropped, so a session folder written
    by an older launcher still loads. The asymmetry is deliberate: a *missing*
    key still raises, so any field added later needs a default.

    Args:
        folder: Session folder holding the spec JSON.

    Returns:
        The deserialized ``SessionSpec``.
    """
    data = json.loads((folder / SESSION_SPEC_FILENAME).read_text(encoding="utf-8"))
    names = {f.name for f in fields(SessionSpec)}
    return SessionSpec(**{k: v for k, v in data.items() if k in names})
