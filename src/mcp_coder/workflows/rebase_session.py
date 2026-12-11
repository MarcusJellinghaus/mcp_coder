"""One resumable LLM turn of the ``mcp-coder rebase`` workflow.

Each exchange is persisted under ``.mcp-coder/rebase_sessions``.
"""

import logging
from collections.abc import Sequence
from pathlib import Path

from mcp_coder.llm.interface import prompt_llm
from mcp_coder.llm.storage.session_storage import store_session
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.workflow_steps.constants import LLM_INACTIVITY_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)


def _prompt_in_session(
    prompt: str,
    session_id: str | None,
    *,
    project_dir: Path,
    provider: str,
    env_vars: dict[str, str],
    mcp_config: str | None,
    settings_file: str | None,
    step_name: str,
    bash_grants: Sequence[str] | None = None,
) -> tuple[str, str | None]:
    """Send one prompt in the resumable rebase LLM session.

    Issues a single ``prompt_llm`` call (``session_id=None`` starts the
    session; a previous id resumes it), then best-effort persists the exchange
    under ``.mcp-coder/rebase_sessions``. LLM errors/timeouts propagate to the
    orchestrator, which maps them to a needs-human exit. ``bash_grants`` are
    passed on regression-fix turns only.

    Returns:
        ``(response_text, new_session_id)`` — the caller threads the session
        id into the next call. A provider that reports no session id (the turn
        was not recorded, e.g. langchain drops an id nothing was stored under)
        never clears the id passed in: that conversation is still on disk, so
        the next step resumes it rather than silently starting a blank one.
    """
    branch_name = get_branch_name_for_logging(project_dir)
    response = prompt_llm(
        prompt,
        provider=provider,
        session_id=session_id,
        # Tool-using site (conflict/regression edits): inactivity budget, not wall-clock.
        timeout=LLM_INACTIVITY_TIMEOUT_SECONDS,
        env_vars=env_vars,
        project_dir=str(project_dir),
        mcp_config=mcp_config,
        settings_file=settings_file,
        branch_name=branch_name,
        bash_grants=bash_grants,
        step_name=step_name,
    )
    try:
        path = store_session(
            response_data=response,
            prompt=prompt,
            store_path=str(project_dir / ".mcp-coder" / "rebase_sessions"),
            step_name=step_name,
            branch_name=branch_name,
        )
        logger.info("Rebase session %s saved: %s", step_name, path)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to store rebase session: %s", exc)
    new_session_id = response.get("session_id")
    if new_session_id is None:
        logger.warning(
            "Step %s returned no resumable session id; keeping the current one",
            step_name,
        )
        new_session_id = session_id
    return response.get("text", "") or "", new_session_id
