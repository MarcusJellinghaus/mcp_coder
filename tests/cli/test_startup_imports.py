"""Guard: light CLI invocations load no workflow, foreign command or vendor SDK."""

import json
import sys

import pytest

from mcp_coder.utils.subprocess_runner import execute_subprocess

# Runs main() with the given argv in a fresh interpreter and prints all loaded
# module names as JSON on the last stdout line.
_PROBE = """
import json, sys
sys.argv = ["mcp-coder", *json.loads(sys.argv[1])]
from mcp_coder.cli.main import main
try:
    main()
except SystemExit:
    pass
finally:
    names = sorted(sys.modules)
    print()
    print(json.dumps(names))
"""

_VENDOR_STACK = ("langchain_core", "google.genai", "openai", "anthropic", "httpx")


def _loaded_modules(argv: list[str]) -> list[str]:
    """Run main() with *argv* in a fresh interpreter.

    Returns:
        The names of all loaded modules.
    """
    result = execute_subprocess([sys.executable, "-c", _PROBE, json.dumps(argv)])
    assert result.return_code == 0, result.stderr
    last_line = result.stdout.strip().splitlines()[-1]
    names: list[str] = json.loads(last_line)
    return names


@pytest.mark.parametrize(
    ("argv", "own_modules", "blocked"),
    [
        (
            ["--version"],
            set(),
            (*_VENDOR_STACK, "mcp_workspace.checks.branch_status"),
        ),
        (["--help"], set(), ()),
        (
            ["check", "file-size", "--help"],
            {"mcp_coder.cli.commands.check_file_sizes"},
            _VENDOR_STACK,
        ),
    ],
    ids=["version", "help", "check-file-size-help"],
)
def test_light_invocation_imports(
    argv: list[str], own_modules: set[str], blocked: tuple[str, ...]
) -> None:
    """No workflow module, no foreign command module, no blocked module."""
    loaded = _loaded_modules(argv)
    names = [m for m in loaded if m.startswith("mcp_coder.")]

    assert "mcp_coder.cli.main" in names
    workflows = [n for n in names if n.startswith("mcp_coder.workflows.")]
    assert not workflows
    commands = {n for n in names if n.startswith("mcp_coder.cli.commands.")}
    assert commands <= own_modules
    leaked = [m for m in loaded for b in blocked if m == b or m.startswith(b + ".")]
    assert not leaked
