"""Start/end log lines with the duration of a workflow phase.

``log_phase(name, step=None)`` logs two lines at INFO, with fixed keys and no
free text::

    phase=<name> event=start workflow=<w>[ step=<s>]
    phase=<name> event=end status=<ok|error|exit> duration_s=<n.n> workflow=<w>[ step=<s>]

``mcp_coder.jenkins_operations.phase_timeline`` parses these lines and this
module's logger name (``PHASE_LOGGER``) without importing this module: change
both together.

INFO lines are hidden when the log level is OUTPUT; the coordinator runs
workflows at INFO by default. They stay INFO for ``status=error`` too, because
Jenkins marks builds UNSTABLE on WARNING / ERROR lines.

Status rules:

- ``exit`` on ``SystemExit`` or ``KeyboardInterrupt`` (this covers a
  ``sys.exit(1)`` failure path);
- ``error`` on any other exception, or after ``phase.fail()`` in a ``with``
  block;
- ``ok`` otherwise. The decorator form takes its status from exceptions only,
  so a decorated function that returns a failure value logs ``ok``.

Exceptions are always re-raised unchanged; ``log_phase`` raises nothing of its
own.

``workflow`` is ``get_workflow()``, or ``unknown`` when unset; worker threads
(hub) do not see the main thread's context and also log ``unknown``.
``step`` is only logged where the caller passes it; nested phases do not
inherit it.

Usable as ``with log_phase("x") as phase:`` and as ``@log_phase("x")``: a
``contextmanager`` object is a ``ContextDecorator`` that builds a fresh
generator per decorated call, so the decorator is thread-safe. Do not decorate
an ``async def`` (the phase would end before the body runs); use ``with``
inside it.
"""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

from mcp_coder.llm.run_context import get_workflow

logger = logging.getLogger(__name__)


class Phase:
    """Handle yielded by ``log_phase``; ``fail()`` marks the phase ``error``."""

    def __init__(self) -> None:
        """Start as not failed."""
        self.failed: bool = False

    def fail(self) -> None:
        """Mark the phase as failed; its end line logs ``status=error``."""
        self.failed = True


@contextmanager
def log_phase(name: str, step: int | None = None) -> Iterator[Phase]:
    """Log an INFO start line and an INFO end line with the phase's duration.

    Lines::

        phase=<name> event=start workflow=<w>[ step=<s>]
        phase=<name> event=end status=<ok|error|exit> duration_s=<n.n> workflow=<w>[ step=<s>]

    Status is ``exit`` on ``SystemExit`` / ``KeyboardInterrupt`` (also a
    ``sys.exit(1)`` failure path), ``error`` on another exception or after
    ``fail()``, else ``ok``; the decorator form takes its status from
    exceptions only. Exceptions are re-raised unchanged. ``workflow`` is
    ``unknown`` when unset, also on worker threads (hub) that do not see the
    main thread's context. ``step`` is not inherited by nested phases. Do not
    decorate an ``async def`` (the phase would end before the body runs); use
    ``with`` inside it.

    Args:
        name: Phase name, without spaces.
        step: Optional step number appended to both lines.

    Yields:
        The ``Phase`` handle; call ``fail()`` to log ``status=error``.

    Raises:
        SystemExit: Re-raised unchanged from the phase body.
        KeyboardInterrupt: Re-raised unchanged from the phase body.
    """
    handle = Phase()
    workflow = get_workflow() or "unknown"
    suffix = f" step={step}" if step is not None else ""
    logger.info("phase=%s event=start workflow=%s%s", name, workflow, suffix)
    started = time.monotonic()
    status = "ok"
    try:
        yield handle
        status = "error" if handle.failed else "ok"
    except (SystemExit, KeyboardInterrupt):
        status = "exit"
        raise
    except BaseException:
        status = "error"
        raise
    finally:
        logger.info(
            "phase=%s event=end status=%s duration_s=%.1f workflow=%s%s",
            name,
            status,
            time.monotonic() - started,
            workflow,
            suffix,
        )
