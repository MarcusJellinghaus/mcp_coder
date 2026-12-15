"""Replace one command's handler without naming the module it lives in."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock, patch

from mcp_coder.cli import registry


@contextmanager
def stub_handler(command: str, **mock_kwargs: Any) -> Iterator[MagicMock]:
    """Make the pipeline dispatch *command* to a MagicMock.

    The pipeline resolves every handler through ``registry.load``. Only the
    lookup of *command*'s handler is answered with the mock, so a test does
    not depend on the module that defines the handler.

    Args:
        command: Registry name of the command, e.g. ``"verify"``.
        **mock_kwargs: Passed to ``MagicMock`` (``return_value``, ``side_effect``).

    Yields:
        The mock standing in for the handler.
    """
    target = registry.ENTRIES[command].handler
    handler = MagicMock(**mock_kwargs)
    real_load = registry.load

    def _load(name: str) -> Any:
        return handler if name == target else real_load(name)

    with patch("mcp_coder.cli.pipeline.load", side_effect=_load):
        yield handler
