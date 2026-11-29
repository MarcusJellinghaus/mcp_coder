"""Static configuration for the two review workflows.

The shared review engine (Step 7) is driven by a :class:`ReviewConfig` instance
rather than branching on the workflow name. ``review-implementation`` and
``review-plan`` differ in only a handful of values (label ids, prompt headers,
log naming, and two behaviour booleans), so both are expressed as frozen
:class:`ReviewConfig` instances here.

The ``failure_labels`` mapping keeps per-workflow terminal labels as plain data
(``reason -> label internal_id``) so that ``handle_workflow_failure`` — which
already takes label-id strings — needs no per-workflow enum.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ReviewConfig:
    """Static description of one review workflow.

    Attributes:
        name: Workflow verb, ``"review-implementation"`` or ``"review-plan"``.
        display_name: Human-readable lane title used in issue comment
            headings and the handoff Stage field, ``"Implementation Review"``
            or ``"Plan Review"``.
        stage_label: Stage label in front of the lane's commit headers,
            ``"Code review"`` or ``"Plan review"``.
        log_stem: Stem for the per-run log file
            (``pr_info/{log_stem}_review_log_{n}.md``).
        session_dir_name: Directory name for persisted LLM sessions.
        reviewer_prompt_header: ``prompts.md`` header for the reviewer session.
        supervisor_prompt_header: ``prompts.md`` header for the supervisor
            session (shared across both workflows).
        busy_label_id: ``bot_busy`` label held while the workflow runs.
        success_label_id: Terminal label applied on a successful review.
        escalate_label_id: Label applied when the supervisor escalates to a
            human.
        inject_base_branch: Whether the reviewer prompt is given a base branch
            to diff against (implementation only).
        run_after_steps: Whether after-steps (rebase + CI) run (implementation
            only).
        thread_pr_feedback: Whether each round fetches branch status and threads
            the PR review feedback section into the reviewer + supervisor
            (implementation only). The plan lane makes no GitHub call.
        failure_labels: Mapping of failure ``reason`` to terminal label
            ``internal_id``.
        strict_from_round: Round number from which the stricter severity floor
            applies (shared by the severity backstop and the prompt
            substitution so the enforced and stated numbers match).
        tie_break: Per-lane sentence stating how the reviewer breaks ties when
            two options are otherwise equivalent.
        enforce_implementation_gates: Whether the implementation-lane safety
            gates run: the pre-flight open-tasks check (Gate 1) and the
            CI-proven exit guard (Gate 2). ``True`` for ``review-implementation``
            only. Deliberately distinct from ``run_after_steps`` (which means
            "run rebase + CI").
    """

    name: str
    display_name: str
    stage_label: str
    log_stem: str
    session_dir_name: str
    reviewer_prompt_header: str
    supervisor_prompt_header: str
    busy_label_id: str
    success_label_id: str
    escalate_label_id: str
    inject_base_branch: bool
    run_after_steps: bool
    thread_pr_feedback: bool
    failure_labels: dict[str, str]
    strict_from_round: int = 3
    tie_break: str = ""
    enforce_implementation_gates: bool = False

    def round_label(self, run_number: int, round_number: int) -> str:
        """Return the commit stage label of one review round.

        Args:
            run_number: 1-based review run; omitted from the label for run 1.
            round_number: 1-based round within the run.

        Returns:
            Label such as ``"Plan review round 2"`` or
            ``"Code review 2 round 1"``.
        """
        run = f" {run_number}" if run_number > 1 else ""
        return f"{self.stage_label}{run} round {round_number}"


REVIEW_IMPLEMENTATION = ReviewConfig(
    name="review-implementation",
    display_name="Implementation Review",
    stage_label="Code review",
    log_stem="implementation",
    session_dir_name="review_implementation_sessions",
    reviewer_prompt_header="Review Implementation Reviewer",
    supervisor_prompt_header="Review Supervisor",
    busy_label_id="code_reviewing",
    success_label_id="ready_pr",
    escalate_label_id="code_review",
    inject_base_branch=True,
    run_after_steps=True,
    thread_pr_feedback=True,
    failure_labels={
        "general": "code_review_failed",
        "timeout": "code_review_timeout",
        "mcp_unavailable": "code_review_mcp",
        "ci": "code_review_ci",
        "tasks": "code_review_open_tasks",
        "ci_unknown": "code_review_ci_unknown",
        "branch_moved": "code_review_ci",
    },
    strict_from_round=3,
    tie_break="default to better code quality",
    enforce_implementation_gates=True,
)


REVIEW_PLAN = ReviewConfig(
    name="review-plan",
    display_name="Plan Review",
    stage_label="Plan review",
    log_stem="plan",
    session_dir_name="review_plan_sessions",
    reviewer_prompt_header="Review Plan Reviewer",
    supervisor_prompt_header="Review Supervisor",
    busy_label_id="plan_reviewing",
    success_label_id="plan_ready",
    escalate_label_id="plan_review",
    inject_base_branch=False,
    run_after_steps=False,
    thread_pr_feedback=False,
    failure_labels={
        "general": "plan_review_failed",
        "timeout": "plan_review_timeout",
        "mcp_unavailable": "plan_review_mcp",
    },
    strict_from_round=3,
    tie_break="default to simpler plans",
    enforce_implementation_gates=False,
)
