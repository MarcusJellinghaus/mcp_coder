"""Command registry with decorator-based registration."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mcp_coder.icoder.core.types import Command, OutputText, Response


class CommandRegistry:
    """Registry of slash commands. Simple dict + decorator."""

    def __init__(self) -> None:
        self._commands: dict[str, Command] = {}

    def register(self, name: str, description: str) -> Callable[..., Any]:
        """Decorator to register a command handler.

        Usage:
            @registry.register("/help", "Show available commands")
            def handle_help(args: list[str]) -> Response:
                ...

        Returns:
            Decorator that registers the handler function.
        """

        def decorator(
            func: Callable[[list[str]], Response],
        ) -> Callable[[list[str]], Response]:
            self._commands[name] = Command(
                name=name, description=description, handler=func
            )
            return func

        return decorator

    def has_command(self, name: str) -> bool:
        """Check if a command with the given name exists.

        Returns:
            True if a command with the given name is registered.
        """
        return name in self._commands

    def add_command(self, command: Command) -> None:
        """Register a pre-built Command directly."""
        self._commands[command.name] = command

    def get(self, name: str) -> Command | None:
        """Return the registered command with ``name``, or ``None``.

        Args:
            name: The command name to look up (e.g. ``/help``).

        Returns:
            The matching :class:`Command`, or ``None`` when unregistered.
        """
        return self._commands.get(name)

    def dispatch(self, text: str) -> Response | None:
        """Parse input and dispatch to registered handler.

        Unrecognized slash commands return an error Response.

        Returns:
            Response if input is a slash command, None if not.
        """
        text = text.strip()
        if not text or not text.startswith("/"):
            return None

        parts = text.split()
        name = parts[0].lower()
        args = parts[1:]

        if name in self._commands:
            return self._commands[name].handler(args)

        return Response(
            actions=(
                OutputText(
                    text=f"Unknown command: {name}. Type /help for available commands."
                ),
            )
        )

    def filter_by_input(self, input_text: str) -> list[Command]:
        """Return commands matching input_text for autocomplete.

        Returns:
            Matching commands sorted by name, or empty list if input
            doesn't start with '/'.
        """
        if not input_text.startswith("/"):
            return []
        prefix = input_text.split()[0].lower()
        return sorted(
            [c for c in self._commands.values() if c.name.lower().startswith(prefix)],
            key=lambda c: c.name,
        )

    def get_all(self) -> list[Command]:
        """Return all registered commands (for /help display)."""
        return list(self._commands.values())


def create_default_registry() -> CommandRegistry:
    """Create registry with all built-in commands registered.

    Returns:
        CommandRegistry with help, clear, and quit commands.
    """
    # Import here to avoid circular imports
    from mcp_coder.icoder.core.commands.clear import (  # noqa: PLC0415  # import cycle
        register_clear,
    )
    from mcp_coder.icoder.core.commands.help import (  # noqa: PLC0415  # import cycle
        register_help,
    )
    from mcp_coder.icoder.core.commands.load import (  # noqa: PLC0415  # import cycle
        register_load,
    )
    from mcp_coder.icoder.core.commands.quit import (  # noqa: PLC0415  # import cycle
        register_quit,
    )

    registry = CommandRegistry()
    register_help(registry)
    register_clear(registry)
    register_load(registry)
    register_quit(registry)
    return registry
