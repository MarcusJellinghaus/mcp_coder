"""Guard: no test patches a name inside the verify modules.

The verify command takes its domain calls as injected probes, so tests pass
fakes instead of patching module globals. This scans every test file for the
three ways a patch can still target a verify module: a string literal naming
``mcp_coder.cli.commands.verify…``, a ``patch.object`` / ``monkeypatch.setattr``
on a verify module object, and an ``f"{<verify module>.__name__}.…"`` target.
"""

import ast
from pathlib import Path

import pytest

# Matches verify.py, the verify_*.py modules and the verify/ package
_PREFIX = "mcp_coder.cli.commands.verify"

# Packages whose ``from <package> import <name>`` can bind a verify module
_PARENT_PACKAGES = frozenset({"mcp_coder.cli.commands", _PREFIX})

# Calls whose first argument is the object being patched
_PATCH_ATTRS = frozenset({"object", "setattr", "delattr"})

# String literals starting with the prefix that are not patch targets,
# mapped to the reason they are allowed.
_ALLOWED: dict[str, str] = {}

_TESTS_ROOT = next(p for p in Path(__file__).resolve().parents if p.name == "tests")


def _dotted(node: ast.expr) -> str | None:
    """Return ``a.b.c`` for a Name/Attribute chain, else None."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return None if base is None else f"{base}.{node.attr}"
    return None


def _verify_module_names(tree: ast.AST) -> set[str]:
    """Names bound to a verify module object by the file's imports."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith(_PREFIX):
                    names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module in _PARENT_PACKAGES:
            for alias in node.names:
                if f"{node.module}.{alias.name}".startswith(_PREFIX):
                    names.add(alias.asname or alias.name)
    return names


def _is_verify_module(node: ast.expr, modules: set[str]) -> bool:
    """True if *node* names a verify module object."""
    dotted = _dotted(node)
    return dotted is not None and (dotted in modules or dotted.startswith(_PREFIX))


def _is_patch_target(node: ast.AST, modules: set[str]) -> bool:
    """True if *node* names a verify module as a patch target."""
    if isinstance(node, ast.Constant):
        return (
            isinstance(node.value, str)
            and node.value.startswith(_PREFIX)
            and node.value not in _ALLOWED
        )
    if isinstance(node, ast.Call):
        return (
            isinstance(node.func, ast.Attribute)
            and node.func.attr in _PATCH_ATTRS
            and bool(node.args)
            and _is_verify_module(node.args[0], modules)
        )
    if isinstance(node, ast.FormattedValue):
        value = node.value
        return (
            isinstance(value, ast.Attribute)
            and value.attr == "__name__"
            and _is_verify_module(value.value, modules)
        )
    return False


def _patch_target_lines(source: str) -> list[int]:
    """Return the line numbers of verify patch targets in *source*."""
    tree = ast.parse(source)
    modules = _verify_module_names(tree)
    return sorted(
        {
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.expr) and _is_patch_target(node, modules)
        }
    )


@pytest.mark.parametrize(
    "source",
    [
        'patch("mcp_coder.cli.commands.verify.x")',
        "from mcp_coder.cli.commands import verify_sections\n"
        'patch.object(verify_sections, "version", None)',
        "from mcp_coder.cli.commands import verify_formatting\n"
        'monkeypatch.setattr(verify_formatting, "x", None)',
        "import mcp_coder.cli.commands.verify_file_access_section as section\n"
        'monkeypatch.setattr(section, "x", None)',
        "import mcp_coder.cli.commands.verify_sections\n"
        "patch.object(mcp_coder.cli.commands.verify_sections, 'x')",
        "from mcp_coder.cli.commands import verify_file_access_section\n"
        'patch(f"{verify_file_access_section.__name__}.verify_file_access")',
        'patch(f"mcp_coder.cli.commands.verify_sections.{name}")',
    ],
)
def test_guard_flags_patch_target(source: str) -> None:
    """Each way of patching a verify module is found."""
    assert _patch_target_lines(source)


@pytest.mark.parametrize(
    "source",
    [
        "from mcp_coder.cli.commands.verify_sections import _print_project_section\n"
        "_print_project_section(project_dir, symbols, out)",
        "from mcp_coder.cli.commands import verify_sections\n"
        "verify_sections._prompt_source(None, 'x')",
        "import mcp_coder.cli.commands.verify_formatting as fmt\nassert fmt.__name__",
        'from mcp_coder.cli.commands import prompt\npatch.object(prompt, "x", None)',
        'patch("mcp_coder.cli.commands.prompt.resolve_claude_settings_path")',
    ],
)
def test_guard_ignores_plain_use(source: str) -> None:
    """Imports, calls and patches of other modules are not flagged."""
    assert _patch_target_lines(source) == []


def test_no_test_patches_a_verify_module() -> None:
    """No test file patches a name inside the verify modules."""
    this_file = Path(__file__).resolve()
    hits: list[str] = []
    for path in sorted(_TESTS_ROOT.rglob("*.py")):
        if path.resolve() == this_file:
            continue
        source = path.read_text(encoding="utf-8")
        hits.extend(
            f"{path.relative_to(_TESTS_ROOT)}:{line}"
            for line in _patch_target_lines(source)
        )
    assert hits == []
