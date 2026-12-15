"""Definition of the review workflows, built from the lane's ReviewConfig."""

from dataclasses import dataclass

from mcp_coder.workflow_utils.runtime import RunContext, WorkflowDefinition

from .config import ReviewConfig


@dataclass(frozen=True, kw_only=True)
class ReviewDefinition(WorkflowDefinition):
    """Review's workflow definition; carries the lane's ReviewConfig.

    ``kw_only`` lets ``config`` follow the base class's defaulted fields.

    Attributes:
        config: The lane config (``REVIEW_PLAN`` or ``REVIEW_IMPLEMENTATION``).
    """

    config: ReviewConfig


def review_definition(config: ReviewConfig) -> ReviewDefinition:
    """Return the workflow definition of one review lane.

    The script sets the final label and the end line itself, so
    ``success_label_id`` and ``end_line`` stay ``None``; review aborts carry
    their comment fields, so ``failed_parts`` and ``crashed_parts`` stay
    ``None`` too.

    Args:
        config: The lane config.

    Returns:
        The definition, with ``config`` attached for :func:`review_config`.
    """
    return ReviewDefinition(
        display_name=config.display_name,
        busy_label_id=config.busy_label_id,
        failure_labels=config.failure_labels,
        step_texts={},
        config=config,
    )


def review_config(run: RunContext) -> ReviewConfig:
    """Return the lane config of a review run.

    Args:
        run: A run context built with :func:`review_definition`.

    Returns:
        The ``ReviewConfig`` the definition was built from.

    Raises:
        TypeError: If the run's definition is not a :class:`ReviewDefinition`.
    """
    if not isinstance(run.definition, ReviewDefinition):
        raise TypeError(
            "review_config needs a run built with review_definition, got "
            f"{type(run.definition).__name__}"
        )
    return run.definition.config
