"""Process-wide run context for LLM logging: the workflow (CLI command) name.

Workflows call prompt_llm sequentially on the main thread; code that moves
prompt_llm into threads must run it under contextvars.copy_context().
"""

from contextvars import ContextVar

_workflow: ContextVar[str | None] = ContextVar("mcp_coder_workflow", default=None)


def set_workflow(name: str | None) -> None:
    """Set the workflow name for this context; None clears it.

    Args:
        name: Workflow name, e.g. ``"implement"`` or ``"check-branch-status"``.
    """
    _workflow.set(name)


def get_workflow() -> str | None:
    """Return the workflow name for this context.

    Returns:
        The workflow name, or None when unset.
    """
    return _workflow.get()
