"""Shared workflow failure handling utilities.

Holds :class:`WorkflowAbort`, building and parsing the failure comment, the
failure banner, the label transition and comment posting, and the
:func:`run_guarded` safety net. All workflows and the workflow runtime use it.
"""

import contextlib
import logging
import os
import signal
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp_coder.llm.error_summary import summarize_exception
from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.mcp_workspace_git import (
    extract_issue_number_from_branch,
    get_current_branch_name,
    get_latest_commit_sha,
    git_diff,
)
from mcp_coder.mcp_workspace_github import IssueManager
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.github_target import Target, manager_kwargs
from mcp_coder.workflow_utils.label_transitions import update_workflow_label
from mcp_coder.workflow_utils.phase_log import log_phase

logger = logging.getLogger(__name__)

SHORT_SHA_LENGTH = 7

_NO_DIFF = "No changes found"  # git_diff's sentinel for an empty diff

CommentField = tuple[str, str | None]

FIELD_ORDER: tuple[str, ...] = (
    "Category",
    "Stage",
    "Error",
    "Work saved",
    "Reason",
    "Branch",
    "Base",
    "PR",
    "Likely conflicting files",
    "Uncommitted files",
    "Progress",
    "Verdict",
    "Next step",
    "Elapsed",
    "Build",
)

FAILURE_KINDS: tuple[str, ...] = ("Failed", "Handed Off", "Crashed")

_HEADING_PREFIX = "## ❌ "
_BUILD_PREFIX = "**Build:** "


@dataclass(frozen=True)
class WorkflowFailure:
    """Structured failure info shared across workflows.

    Attributes:
        category: Label ID in labels.json, e.g. "pr_creating_failed".
        stage: Workflow stage where failure occurred, e.g. "prerequisites".
        message: Human-readable error description.
        elapsed_time: Optional elapsed time in seconds.
        next_step: Optional hint on what to do next; shown in the banner when set.
    """

    category: str
    stage: str
    message: str
    elapsed_time: float | None = None
    next_step: str | None = None


class WorkflowAbort(BaseException):
    """A step's deliberate workflow failure; reported by the runtime, never swallowed.

    Derives from :class:`BaseException` so the many ``except Exception``
    handlers between a step and the runtime let it pass. A plain subclass, not
    a frozen dataclass: ``contextlib`` sets ``__traceback__`` on it while it
    passes through a ``with`` block. Never raise it in async / langchain code
    or in worker threads, and never let it escape ``run_workflow``.

    Attributes:
        reason: Key of the workflow definition's failure labels, e.g.
            ``"timeout"``; unknown keys map to ``"general"``.
        stage: Stage shown in the failure comment and banner.
        message: Human-readable error description; also ``str(abort)``.
        next_step: Optional hint for the user on what to do next.
        fields: Extra comment fields merged over the definition's
            ``failed_parts`` by label; a ``None`` value removes the label.
            Never shown in the banner.
    """

    def __init__(
        self,
        reason: str,
        stage: str,
        message: str,
        next_step: str | None = None,
        *,
        fields: tuple[CommentField, ...] = (),
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.stage = stage
        self.message = message
        self.next_step = next_step
        self.fields = fields

    @classmethod
    def from_llm_error(
        cls, exc: BaseException, stage: str, message: str | None = None
    ) -> "WorkflowAbort":
        """Build an abort from an LLM exception, classified by :func:`llm_failure_reason`.

        Args:
            exc: The exception raised by an LLM call.
            stage: Stage template; ``{reason}`` is replaced by the reason.
            message: Explicit message; defaults to the server-naming MCP
                message for :class:`McpServersUnavailableError`, else ``str(exc)``.

        Returns:
            The abort, with reason ``"general"`` for an unclassified exception.
        """
        reason = llm_failure_reason(exc) or "general"
        if message is None:
            message = (
                format_mcp_unavailable_message(exc)
                if isinstance(exc, McpServersUnavailableError)
                else str(exc)
            )
        return cls(reason, stage.format(reason=reason), message)


def llm_failure_reason(exc: BaseException) -> str | None:
    """Map an LLM exception to a workflow failure reason, else None.

    This is the single exception→reason classifier shared by all workflows.

    Args:
        exc: The exception raised by an LLM call.

    Returns:
        ``"timeout"`` for :class:`LLMTimeoutError`, ``"mcp_unavailable"`` for
        :class:`McpServersUnavailableError`, ``"auth"`` for
        :class:`LLMAuthError` (Claude login or langchain API key), or ``None``
        for any other exception (i.e. not a categorizable LLM failure).
    """
    if isinstance(exc, LLMTimeoutError):
        return "timeout"
    if isinstance(exc, McpServersUnavailableError):
        return "mcp_unavailable"
    if isinstance(exc, LLMAuthError):
        return "auth"
    return None


def format_mcp_unavailable_message(error: McpServersUnavailableError) -> str:
    """Build a clear, server-naming failure message for the typed guard error.

    The guard raises ``McpServersUnavailableError`` when a Claude session starts
    without its configured MCP servers. This turns the carried
    ``unavailable_servers`` mapping into a human-readable, deterministically
    ordered message suitable for a workflow failure comment.

    Args:
        error: The typed guard error carrying ``unavailable_servers``.

    Returns:
        A message naming each unavailable server and its status, e.g.
        ``"MCP servers unavailable: mcp-tools-py (failed), mcp-workspace
        (unknown). ..."``. Falls back to ``"unknown"`` when no servers were
        recorded.
    """
    servers = error.unavailable_servers or {}
    named = (
        ", ".join(f"{name} ({status})" for name, status in sorted(servers.items()))
        or "unknown"
    )
    return (
        f"MCP servers unavailable: {named}. The Claude session started without "
        f"its configured tools and was aborted; check the MCP server logs and "
        f".mcp.json."
    )


def exception_summary(exc: BaseException) -> str:
    """Summarize an exception for a workflow failure log or comment.

    Args:
        exc: The exception to summarize.

    Returns:
        :func:`format_mcp_unavailable_message` for
        :class:`McpServersUnavailableError`, else
        :func:`~mcp_coder.llm.error_summary.summarize_exception`.
    """
    if isinstance(exc, McpServersUnavailableError):
        return format_mcp_unavailable_message(exc)
    return summarize_exception(exc)


def get_diff_stat(project_dir: Path) -> str:
    """Get git diff --stat for uncommitted changes.

    Returns:
        Diff stat output, or empty string on error.
    """
    try:
        stat = git_diff(project_dir, ["HEAD", "--stat"])
    except Exception:  # pylint: disable=broad-exception-caught
        return ""  # git_diff raises on a non-repo or git failure
    return "" if stat == _NO_DIFF else stat


def format_elapsed_time(seconds: float) -> str:
    """Format seconds into human-readable string like '12m 34s' or '1h 5m 30s'.

    Returns:
        Human-readable time string.
    """
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    if minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def _branch_head(project_dir: Path) -> tuple[str | None, str | None]:
    """Return (branch name, short HEAD sha). Never raises.

    Returns:
        ``(None, None)`` when the branch lookup fails or yields no branch;
        ``(branch, None)`` when only the SHA lookup fails; otherwise
        ``(branch, sha)`` with the SHA truncated to ``SHORT_SHA_LENGTH``.
    """
    try:
        branch = get_current_branch_name(project_dir)
    except Exception:  # pylint: disable=broad-exception-caught
        return None, None
    if not branch:
        return None, None
    try:
        sha = get_latest_commit_sha(project_dir)
    except Exception:  # pylint: disable=broad-exception-caught
        return branch, None
    if not sha:
        return branch, None
    return branch, sha[:SHORT_SHA_LENGTH]


def _order_key(field: CommentField) -> float:
    """Sort key placing ``field`` by ``FIELD_ORDER``; unknown labels before Next step.

    Args:
        field: ``(label, value)`` comment field.

    Returns:
        The label's index in ``FIELD_ORDER`` when known; otherwise
        ``FIELD_ORDER.index("Next step") - 0.5`` so unknown fields sort
        just before "Next step".
    """
    label = field[0]
    if label in FIELD_ORDER:
        return FIELD_ORDER.index(label)
    return FIELD_ORDER.index("Next step") - 0.5


def build_failure_comment(
    target: Target,
    *,
    title: str,
    kind: str,
    fields: Sequence[CommentField] = (),
    elapsed: float | None = None,
    extra_section: str | None = None,
) -> str:
    """Build the shared structured failure / hand-off / crash issue comment.

    Renders ``## ❌ <title> <kind>``, then the non-``None`` fields sorted by
    ``FIELD_ORDER`` (unknown labels just before ``Next step``), then an
    optional extra section after one blank line. ``Elapsed`` and ``Build``
    (from ``BUILD_URL``) are added here, and ``Branch`` (local branch and
    HEAD) for a project directory. A repo-URL target has no checkout, so its
    caller passes ``Branch`` itself.

    Args:
        target: Project directory or GitHub repo URL.
        title: Workflow title, e.g. ``"Implementation"``.
        kind: One of ``FAILURE_KINDS``: ``"Failed"``, ``"Handed Off"`` or
            ``"Crashed"``.
        fields: Caller fields as ``(label, value)``; ``None`` values are skipped.
        elapsed: Optional elapsed seconds.
        extra_section: Optional free-form section appended at the end.

    Returns:
        The comment body.
    """
    branch, sha = _branch_head(target) if isinstance(target, Path) else (None, None)
    branch_value = None if not branch else (f"{branch} @ {sha}" if sha else branch)
    all_fields: list[CommentField] = [
        *fields,
        ("Branch", branch_value),
        ("Elapsed", format_elapsed_time(elapsed) if elapsed is not None else None),
        ("Build", os.environ.get("BUILD_URL") or None),
    ]
    kept = sorted((f for f in all_fields if f[1] is not None), key=_order_key)
    lines = [f"{_HEADING_PREFIX}{title} {kind}"]
    lines.extend(f"**{label}:** {value}" for label, value in kept)
    if extra_section:
        lines.extend(["", extra_section])
    return "\n".join(lines)


@dataclass(frozen=True)
class FailureComment:
    """Parsed workflow failure / hand-off / crash comment.

    Inverse of :func:`build_failure_comment` for the parts the hub shows.

    Attributes:
        title: Workflow title, e.g. ``"Implementation"``.
        kind: One of ``FAILURE_KINDS``.
        error: First line of the ``Error`` value, or ``None``.
        reason: First line of the ``Reason`` value, or ``None``.
        build_url: Value of the first ``**Build:** `` line, or ``None``.
    """

    title: str
    kind: str
    error: str | None
    reason: str | None
    build_url: str | None


def parse_failure_comment(body: str) -> FailureComment | None:
    """Parse a comment built by :func:`build_failure_comment`.

    Fields are read from the lines after the heading up to the first blank
    line, so an extra section is never read as a field and only the first
    line of a multi-line value is kept. ``Build`` is searched in the whole
    body, because a blank line inside an ``Error`` value ends the field
    block before it.

    Args:
        body: Issue comment body, with LF or CRLF line endings.

    Returns:
        The parsed comment, or ``None`` when the first line is not a workflow
        heading with one of ``FAILURE_KINDS`` and a non-empty title.
    """
    lines = body.splitlines()
    if not lines or not lines[0].startswith(_HEADING_PREFIX):
        return None
    heading = lines[0][len(_HEADING_PREFIX) :].strip()
    kind = next((k for k in FAILURE_KINDS if heading.endswith(f" {k}")), None)
    if kind is None:
        return None
    title = heading[: -len(kind)].strip()
    if not title:
        return None

    fields: dict[str, str] = {}
    for line in lines[1:]:
        if not line.strip():
            break
        if line.startswith("**") and ":** " in line:
            label, value = line[2:].split(":** ", 1)
            fields.setdefault(label, value.strip())

    build_url = next(
        (
            line[len(_BUILD_PREFIX) :].strip()
            for line in lines
            if line.startswith(_BUILD_PREFIX)
        ),
        None,
    )
    return FailureComment(
        title=title,
        kind=kind,
        error=fields.get("Error") or None,
        reason=fields.get("Reason") or None,
        build_url=build_url or None,
    )


def log_failure_banner(failure: WorkflowFailure) -> None:
    """Log the shared WORKFLOW FAILED banner (ERROR): Category, Stage, Error.

    A ``Next step`` line follows ``Error`` only when ``failure.next_step`` is set.

    Args:
        failure: Structured failure information shown in the banner.
    """
    logger.error("=" * 60)
    logger.error("WORKFLOW FAILED")
    logger.error("Category: %s", failure.category)
    logger.error("Stage: %s", failure.stage)
    logger.error("Error: %s", failure.message)
    if failure.next_step:
        logger.error("Next step: %s", failure.next_step)
    logger.error("=" * 60)


@log_phase("failure_comment")
def handle_workflow_failure(
    failure: WorkflowFailure,
    comment_body: str,
    project_dir: Path,
    from_label_id: str,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
    issue_number: int | None = None,
) -> None:
    """Handle workflow failure: log banner, set label, post comment.

    Label update respects the ``update_issue_labels`` flag.  The comment is
    only posted when ``post_issue_comments`` is *True*.

    Args:
        failure: Structured failure information.
        comment_body: Pre-formatted comment body to post on the issue.
        project_dir: Path to the project git repository.
        from_label_id: Current workflow label ID to transition from.
        update_issue_labels: Whether to attempt a label transition.
        post_issue_comments: Whether to post a comment on the issue.
        issue_number: Caller-provided issue number; falls back to branch
            name extraction when *None*.
    """
    # 1. Log failure banner
    log_failure_banner(failure)

    # 2. Resolve issue number
    resolved_issue_number = issue_number
    if resolved_issue_number is None:
        try:
            branch_name = get_current_branch_name(project_dir)
            resolved_issue_number = (
                extract_issue_number_from_branch(branch_name) if branch_name else None
            )
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning("Failed to extract issue number from branch: %s", exc)

    # 3. Create shared IssueManager if needed for label update or comment
    needs_label_update = update_issue_labels
    needs_comment = post_issue_comments and resolved_issue_number is not None
    if needs_label_update or needs_comment:
        try:
            issue_manager = IssueManager(project_dir)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.error("Failed to create IssueManager: %s", exc)
            return

        # 4. Set failure label (non-blocking)
        if needs_label_update:
            try:
                update_workflow_label(
                    issue_manager,
                    from_label_id=from_label_id,
                    to_label_id=failure.category,
                    validated_issue_number=resolved_issue_number,
                    log_level=OUTPUT,
                )
            except Exception as exc:  # pylint: disable=broad-exception-caught
                logger.warning("Failed to update issue label: %s", exc)

        # 5. Post GitHub comment (non-blocking)
        if needs_comment:
            try:
                issue_manager.add_comment(resolved_issue_number, comment_body)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                logger.warning("Failed to post failure comment: %s", exc)


@log_phase("failure_comment")
def post_issue_comment(target: Target, issue_number: int, body: str) -> None:
    """Post a comment on the issue. Best-effort: logs a warning on failure, never raises.

    Args:
        target: Project directory or GitHub repo URL.
        issue_number: Issue to comment on.
        body: Comment body in Markdown.
    """
    try:
        manager = (
            IssueManager(target)
            if isinstance(target, Path)
            else IssueManager(**manager_kwargs(target))
        )
        manager.add_comment(issue_number, body)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to post comment: %s", exc)


@dataclass(frozen=True)
class GuardOutcome:
    """Context describing an escape netted by :func:`run_guarded`.

    Passed to the ``build_comment`` callback, which is called once at net
    time, so a workflow can add fields and a section to the "Crashed" comment
    (e.g. ``implement``'s ``Progress: X/Y`` line, read from the task tracker).

    Attributes:
        caught_exception: The exception that escaped, or *None* for a
            ``SystemExit`` (SIGTERM / ``sys.exit``).
        sigterm_received: Whether the SIGTERM handler fired before the escape.
        elapsed_time: Seconds elapsed since the guard started.
        stage: Generic stage label (``"SIGTERM received"`` or
            ``"Unexpected exit"``).
        message: Human-readable failure message.
    """

    caught_exception: BaseException | None
    sigterm_received: bool
    elapsed_time: float
    stage: str
    message: str


def _safe(handler: Callable[[Any], None], arg: Any) -> None:
    """Call ``handler(arg)``; log any exception so failure handling never crashes."""
    try:
        handler(arg)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.error("Safety net failure handling also failed: %s", exc, exc_info=True)


def run_guarded(
    body: Callable[[], int],
    *,
    project_dir: Path,
    from_label_id: str,
    general_category: str,
    workflow_title: str,
    build_comment: (
        Callable[[GuardOutcome], tuple[list[CommentField], str | None]] | None
    ) = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
    issue_number: int | None = None,
    on_abort: Callable[[WorkflowAbort], None] | None = None,
) -> int:
    """Run ``body`` under a shared LLM-failure safety net.

    A **clean return** from ``body()`` — any exit code (``0`` or ``1``) — is
    terminal; the net stays silent. The net fires **only on an escape**: an
    unexpected :class:`Exception` (netted, returns ``1``) or a
    :class:`SystemExit` (netted, then **re-raised** to preserve SIGTERM /
    ``sys.exit`` parity). Every netted escape maps to ``general_category`` —
    precise reasons (see :func:`llm_failure_reason`) come only from the
    deliberate in-body classify-and-fail paths.

    Args:
        body: The workflow callable returning an exit code.
        project_dir: Path to the project git repository.
        from_label_id: Current workflow (busy) label ID to transition from.
        general_category: General failure label applied on any netted escape.
        workflow_title: Workflow title; the net comment heading is always
            ``## ❌ <workflow_title> Crashed``.
        build_comment: Optional callback returning ``(extra_fields,
            extra_section)`` for the net comment; called once at net time
            with the :class:`GuardOutcome`.
        update_issue_labels: Whether to attempt a label transition.
        post_issue_comments: Whether to post a failure comment.
        issue_number: Caller-provided issue number for the failure handler.
        on_abort: Optional handler for a :class:`WorkflowAbort` escaping
            ``body``; called instead of the net (a failing handler is logged,
            never raised). Without it a ``WorkflowAbort`` is netted like any
            other unexpected exception.

    Returns:
        ``body``'s exit code on a clean return, or ``1`` on a netted
        (non-``SystemExit``) escape or a handled :class:`WorkflowAbort`.

    Raises:
        SystemExit: Re-raised after netting when ``body`` exits via
            ``sys.exit`` / SIGTERM.
    """
    start = time.time()
    sigterm_received = False

    def sigterm_handler(_signum: int, _frame: Any) -> None:
        nonlocal sigterm_received
        sigterm_received = True
        sys.exit(1)

    def _net(caught: BaseException | None) -> None:
        # Wrapped by the caller in try/except so net-failure never crashes.
        stage = "SIGTERM received" if sigterm_received else "Unexpected exit"
        if isinstance(caught, McpServersUnavailableError):
            message = format_mcp_unavailable_message(caught)
        elif sigterm_received:
            message = "Workflow terminated by signal"
        else:
            message = "Workflow exited without reaching a terminal state"
        outcome = GuardOutcome(
            caught_exception=caught,
            sigterm_received=sigterm_received,
            elapsed_time=time.time() - start,
            stage=stage,
            message=message,
        )
        extra_fields, extra = build_comment(outcome) if build_comment else ([], None)
        comment = build_failure_comment(
            project_dir,
            title=workflow_title,
            kind="Crashed",
            fields=[("Stage", stage), ("Error", message), *extra_fields],
            elapsed=outcome.elapsed_time,
            extra_section=extra,
        )
        handle_workflow_failure(
            WorkflowFailure(
                category=general_category,
                stage=stage,
                message=message,
                elapsed_time=outcome.elapsed_time,
            ),
            comment,
            project_dir,
            from_label_id=from_label_id,
            update_issue_labels=update_issue_labels,
            post_issue_comments=post_issue_comments,
            issue_number=issue_number,
        )

    previous_handler = None
    try:
        previous_handler = signal.signal(signal.SIGTERM, sigterm_handler)
    except (OSError, ValueError):
        logger.debug("Could not register SIGTERM handler")

    try:
        return body()
    except SystemExit:
        _safe(_net, None)
        raise
    except WorkflowAbort as abort:
        if on_abort is None:
            logger.error("Unexpected exception in workflow: %s", abort, exc_info=True)
            _safe(_net, abort)
        else:
            _safe(on_abort, abort)
        return 1
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.error("Unexpected exception in workflow: %s", exc, exc_info=True)
        _safe(_net, exc)
        return 1
    finally:
        if previous_handler is not None:
            with contextlib.suppress(OSError, ValueError):
                signal.signal(signal.SIGTERM, previous_handler)
