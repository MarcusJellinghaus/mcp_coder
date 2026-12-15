"""Guard: light CLI invocations load no workflow and no foreign command module."""

import json
import sys

import pytest

from mcp_coder.utils.subprocess_runner import execute_subprocess

# Runs main() with the given argv in a fresh interpreter and prints the loaded
# mcp_coder modules as JSON on the last stdout line.
_PROBE = """
import json, sys
sys.argv = ["mcp-coder", *json.loads(sys.argv[1])]
from mcp_coder.cli.main import main
try:
    main()
except SystemExit:
    pass
finally:
    names = sorted(m for m in sys.modules if m.startswith("mcp_coder."))
    print()
    print(json.dumps(names))
"""


def _loaded_modules(argv: list[str]) -> list[str]:
    """Run main() with *argv* in a fresh interpreter.

    Returns:
        The names of the loaded ``mcp_coder.*`` modules.
    """
    result = execute_subprocess([sys.executable, "-c", _PROBE, json.dumps(argv)])
    assert result.return_code == 0, result.stderr
    last_line = result.stdout.strip().splitlines()[-1]
    names: list[str] = json.loads(last_line)
    return names


@pytest.mark.parametrize(
    ("argv", "own_modules"),
    [
        (["--version"], set()),
        (["--help"], set()),
        (
            ["check", "file-size", "--help"],
            {"mcp_coder.cli.commands.check_file_sizes"},
        ),
    ],
    ids=["version", "help", "check-file-size-help"],
)
def test_light_invocation_imports(argv: list[str], own_modules: set[str]) -> None:
    """No workflow module, and no command module but the command's own."""
    names = _loaded_modules(argv)

    assert "mcp_coder.cli.main" in names
    workflows = [n for n in names if n.startswith("mcp_coder.workflows.")]
    assert not workflows
    commands = {n for n in names if n.startswith("mcp_coder.cli.commands.")}
    assert commands <= own_modules
