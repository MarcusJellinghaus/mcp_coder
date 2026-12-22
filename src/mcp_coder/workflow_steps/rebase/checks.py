"""Deterministic check layer for the ``mcp-coder rebase`` workflow.

Runs one ``action@depth`` request per call (``_run_check``) and reduces its
findings to line-insensitive failure keys. The toolkit is loaded at the
current checkout, so a baseline run at ``pre_sha`` uses the old commit's
toolkit. ``check_loop.py`` compares a request's baseline against its
post-rebase verification run as a pure set difference.
"""

import logging
import time
from pathlib import Path

from mcp_coder.utils.toolkit_runner import load_toolkit, run_request
from mcp_coder.workflow_utils.failure_handling import format_elapsed_time

logger = logging.getLogger(__name__)


class CheckRunError(Exception):
    """A check failed to RUN (infrastructure), as opposed to reporting failures."""


FailureKey = str
"""``"<action>: <Finding.key>"``, e.g. ``"test: tests/test_a.py::test_x"``.

Finding keys are line-insensitive; the action prefix avoids collisions.
"""


def _format_failure_keys(keys: set[FailureKey]) -> str:
    """Render failure keys as sorted, one-per-line text ("" for an empty set).

    Sorted output is required for determinism: besides feeding the regression
    prompt, this string doubles as the stall-guard comparison value.

    Returns:
        The sorted, newline-joined text rendering of the keys, or an empty
        string for an empty set.
    """
    return "\n".join(sorted(keys))


def _run_check(project_dir: Path, request: str) -> tuple[set[FailureKey], str]:
    """Run one ``action@depth`` request and reduce it to failure keys.

    The toolkit is loaded on every call, so a run at an older commit (the
    baseline at ``pre_sha``) uses that commit's toolkit config. The request
    logs one INFO line with its status, one-line summary and duration.

    Args:
        project_dir: Path to the project directory.
        request: The ``action@depth`` request to run.

    Returns:
        ``(keys, fix_text)``: the ``"<action>: <key>"`` failure keys of its
        findings, and for a ``findings`` result its ``fix_text`` (falling back
        to ``summary``); ``""`` for any other status.

    Raises:
        CheckRunError: If the toolkit fails to load or the request fails to run.
    """
    try:
        loaded = load_toolkit(project_dir)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise CheckRunError(f"toolkit: {exc}") from exc
    started = time.monotonic()
    result = run_request(loaded, project_dir, request)
    logger.info(
        "%s %s: %s (%s)",
        request,
        result.status,
        " ".join(result.summary.split()),
        format_elapsed_time(time.monotonic() - started),
    )
    if result.status == "error":
        raise CheckRunError(f"{request}: {result.summary}")
    action = request.split("@")[0]
    keys = {f"{action}: {finding.key}" for finding in result.findings}
    fix_text = (
        (result.fix_text or result.summary) if result.status == "findings" else ""
    )
    return keys, fix_text
