"""Workflow runtime: runs a workflow script and owns everything around it.

The runtime owns the step line format (:func:`log_step`), the success label,
the end line and the failure path: a :class:`WorkflowAbort` becomes a
"Failed" comment and the label its reason maps to; any other escape takes
the :func:`~mcp_coder.workflow_utils.failure_handling.run_guarded` crash
net. All of it is driven by the workflow's :class:`WorkflowDefinition`.

Workflow scripts and their steps own none of this: a step returns its
result or raises :class:`WorkflowAbort`; it never returns an exit code and
never touches labels or comments. Two kinds of step are exceptions: terminal
outcome steps, which return the exit code the script returns, and notice
steps, which post a comment and let the run continue. A script that returns
an ``int`` exits with that code and skips the success label and the end line.
"""

import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils import failure_handling
from mcp_coder.workflow_utils.failure_handling import (
    CommentField,
    WorkflowAbort,
    WorkflowFailure,
)
from mcp_coder.workflow_utils.label_transitions import apply_final_label

logger = logging.getLogger(__name__)

CommentParts = tuple[list[CommentField], str | None]
"""Extra comment fields and an optional extra section."""


@dataclass(frozen=True)
class WorkflowDefinition:
    """A workflow's data, read by the runtime.

    Attributes:
        display_name: Title of the failure comment, e.g. ``"Planning"``.
        busy_label_id: Label ID held while the workflow runs.
        failure_labels: Failure reason -> label ID; must contain ``"general"``,
            which unknown reasons map to, and crashes too unless
            ``crash_label_id`` is set.
        step_texts: Step key -> :meth:`str.format` template for :func:`log_step`.
        success_label_id: Rule returning the success label ID for the project
            directory; ``None`` sets no success label.
        failed_parts: Extra comment parts for a :class:`WorkflowAbort`, from
            the run and the abort's reason; its fields can also override or
            remove the ``Stage``, ``Error`` and ``Next step`` fields by label.
        crashed_parts: Extra comment parts for a crash, from the run.
        end_line: Line logged at OUTPUT after success, from the script's
            result and the elapsed seconds.
        crash_label_id: Label ID set on a crash; ``None`` uses
            ``failure_labels["general"]``. Aborts never use it.
        abort_report_guard: Called before an abort is reported; False means
            the issue moved on (closed or another status): the abort is only
            logged, with no label and no comment. Crashes are not guarded.
    """

    display_name: str
    busy_label_id: str
    failure_labels: Mapping[str, str]
    step_texts: Mapping[str, str]
    success_label_id: Callable[[Path], str] | None = None
    failed_parts: Callable[["RunContext", str], CommentParts] | None = None
    crashed_parts: Callable[["RunContext"], CommentParts] | None = None
    end_line: Callable[[object, float], str] | None = None
    crash_label_id: str | None = None
    abort_report_guard: Callable[["RunContext"], bool] | None = None


@dataclass(frozen=True)
class RunContext:
    """Everything a workflow's steps need about the current run.

    Attributes:
        project_dir: Path to the project git repository.
        issue_number: Issue the workflow works on, if known.
        provider: LLM provider name.
        mcp_config: Path to the MCP config file, if any.
        settings_file: Path to the LLM settings file, if any.
        update_issue_labels: Whether labels are changed on the issue.
        post_issue_comments: Whether failure comments are posted.
        start_time: ``time.time()`` at the start of the workflow.
        definition: The workflow's definition.
        auto_merge: Whether the workflow may merge the PR after success.
    """

    project_dir: Path
    issue_number: int | None
    provider: str
    mcp_config: str | None
    settings_file: str | None
    update_issue_labels: bool
    post_issue_comments: bool
    start_time: float
    definition: WorkflowDefinition
    auto_merge: bool = False


def log_step(definition: WorkflowDefinition, key: str, /, **values: object) -> None:
    """Log the step text ``key`` of ``definition`` at OUTPUT.

    User text such as an issue title must be passed as a value, never be part
    of the template: values are inserted literally.

    Args:
        definition: The workflow definition holding the step texts.
        key: Key of the step text.
        **values: Values for the template's fields.
    """
    logger.log(OUTPUT, "%s", definition.step_texts[key].format(**values))


def run_workflow(run: RunContext, script: Callable[[RunContext], object]) -> int:
    """Run ``script`` under the shared safety net and report its outcome.

    An ``int`` returned by ``script`` that is not a ``bool`` is the exit
    code, with no success label and no end line. Any other return value is
    success: the success label is applied (when the definition has a rule and
    labels are updated), then the end line is logged. A :class:`WorkflowAbort`
    is reported as a "Failed" comment with the label of its reason; any other
    exception takes the ``run_guarded`` crash net, with the definition's
    ``crash_label_id`` (default: the general failure label). ``run.start_time``
    is used as given.

    Args:
        run: The run context; its definition drives labels and comments.
        script: The workflow script.

    Returns:
        The script's ``int`` return value; else ``0`` on success, the label
        exit code when the success label could not be applied, ``1`` on an
        abort or a netted exception.
    """
    return run_workflow_result(run, script)[0]


def run_workflow_result(
    run: RunContext, script: Callable[[RunContext], object]
) -> tuple[int, object | None]:
    """Run ``script`` as :func:`run_workflow` does; also return its result.

    Used to hand a script's result over to a second runtime call.

    Args:
        run: The run context; its definition drives labels and comments.
        script: The workflow script.

    Returns:
        The exit code :func:`run_workflow` returns, and the script's return
        value, or ``None`` when the script did not return (abort or crash).
    """
    definition = run.definition
    crashed_parts = definition.crashed_parts
    build_comment = (lambda _outcome: crashed_parts(run)) if crashed_parts else None
    results: list[object] = []

    def body() -> int:
        value = script(run)
        results.append(value)
        return _finish(run, value)

    rc = failure_handling.run_guarded(
        body,
        project_dir=run.project_dir,
        from_label_id=definition.busy_label_id,
        general_category=(
            definition.crash_label_id or definition.failure_labels["general"]
        ),
        workflow_title=definition.display_name,
        build_comment=build_comment,
        update_issue_labels=run.update_issue_labels,
        post_issue_comments=run.post_issue_comments,
        issue_number=run.issue_number,
        on_abort=lambda abort: _report_abort(run, abort),
    )
    return rc, (results[0] if results else None)


def _apply_success_label(run: RunContext) -> int:
    """Apply the success label when a rule is set and labels are updated.

    Returns:
        ``0`` when no label was due or it was applied, else the label rc.
    """
    rule = run.definition.success_label_id
    if rule is None or not run.update_issue_labels:
        return 0
    args = (run.project_dir, run.definition.busy_label_id, rule(run.project_dir))
    if run.issue_number is None:
        return apply_final_label(*args)
    return apply_final_label(*args, run.issue_number)


def _finish(run: RunContext, result: object) -> int:
    """Success path, unless the script returned an exit code.

    Returns:
        The script's ``int`` as given; otherwise ``0``, or the label rc (with
        no end line) when the label failed.
    """
    if isinstance(result, int) and not isinstance(result, bool):
        return result
    rc = _apply_success_label(run)
    if rc:
        return rc
    end_line = run.definition.end_line
    if end_line:
        logger.log(OUTPUT, "%s", end_line(result, time.time() - run.start_time))
    return 0


def _report_abort(run: RunContext, abort: WorkflowAbort) -> None:
    """Report ``abort`` as a "Failed" comment and the label of its reason.

    Comment fields: the base ``Stage`` / ``Error`` / ``Next step``, then the
    definition's ``failed_parts``, then ``abort.fields``, merged by label;
    a ``None`` value removes the label. The banner uses the abort's own
    stage, message and ``next_step``. When the definition's
    ``abort_report_guard`` returns False, the abort is only logged.
    """
    definition = run.definition
    guard = definition.abort_report_guard
    if guard is not None and not guard(run):
        logger.error(
            "Issue #%s moved on; abort not reported: %s: %s",
            run.issue_number,
            abort.stage,
            abort.message,
        )
        return
    elapsed = time.time() - run.start_time
    parts, extra = (
        definition.failed_parts(run, abort.reason)
        if definition.failed_parts
        else ([], None)
    )
    merged: dict[str, str | None] = {
        "Stage": abort.stage,
        "Error": abort.message,
        "Next step": abort.next_step,
    }
    merged.update(parts)
    merged.update(abort.fields)
    comment = failure_handling.build_failure_comment(
        run.project_dir,
        title=definition.display_name,
        kind="Failed",
        fields=list(merged.items()),
        elapsed=elapsed,
        extra_section=extra,
    )
    labels = definition.failure_labels
    failure = WorkflowFailure(
        category=labels.get(abort.reason, labels["general"]),
        stage=abort.stage,
        message=abort.message,
        elapsed_time=elapsed,
        next_step=abort.next_step,
    )
    failure_handling.handle_workflow_failure(
        failure,
        comment,
        run.project_dir,
        from_label_id=definition.busy_label_id,
        update_issue_labels=run.update_issue_labels,
        post_issue_comments=run.post_issue_comments,
        issue_number=run.issue_number,
    )
