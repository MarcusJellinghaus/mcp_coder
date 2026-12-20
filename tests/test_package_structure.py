"""Structural rules for package ``__init__.py`` files.

Every ``src/**/__init__.py`` may hold only a docstring, imports, module-level
(annotated) assignments and ``if TYPE_CHECKING:`` blocks without ``else``.
Logic belongs in a submodule. ``INIT_EXCEPTIONS`` lists the few statement
types a specific file may additionally contain, with the reason.

Every ``tach.toml`` module that is a package states in its docstring what it
owns (``Responsibility:``) and what does not belong there (``Not here:``).
"""

import ast
import tomllib
from pathlib import Path

import pytest

REPO_DIR: Path = Path(__file__).resolve().parents[1]
SRC_DIR: Path = REPO_DIR / "src"

# tach module path -> reason it needs no responsibility docstring
DOCSTRING_EXCLUDED: dict[str, str] = {
    "mcp_coder": "root docstring documents the public API",
    "tests": "test package, not source",
}
REQUIRED_SECTIONS: tuple[str, ...] = ("Responsibility:", "Not here:")

# rel path (posix, relative to src/) -> (allowed statement labels, reason)
INIT_EXCEPTIONS: dict[str, tuple[frozenset[str], str]] = {
    "mcp_coder/__init__.py": (
        frozenset({"try", "def __getattr__"}),
        "PEP 562 lazy loading of the public API; dependency guard; "
        "__version__ fallback",
    ),
    "mcp_coder/workflow_utils/__init__.py": (
        frozenset({"def __getattr__"}),
        "PEP 562 lazy loading of commit_operations / label_transitions",
    ),
}


def _label(stmt: ast.stmt) -> str:
    """Return a label naming the statement type (and name for defs/classes)."""
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return f"def {stmt.name}"
    if isinstance(stmt, ast.ClassDef):
        return f"class {stmt.name}"
    return type(stmt).__name__.lower()


def _is_allowed(stmt: ast.stmt, index: int) -> bool:
    """Return True if the statement is allowed in any ``__init__.py``."""
    if (
        index == 0
        and isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    ):
        return True
    if isinstance(stmt, (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign)):
        return True
    return (
        isinstance(stmt, ast.If)
        and isinstance(stmt.test, ast.Name)
        and stmt.test.id == "TYPE_CHECKING"
        and not stmt.orelse
    )


def find_init_violations(source: str, rel_path: str) -> list[str]:
    """Return one ``"<rel_path>:<lineno>: <label>"`` entry per disallowed statement."""
    allowed = INIT_EXCEPTIONS.get(rel_path, (frozenset(), ""))[0]
    return [
        f"{rel_path}:{stmt.lineno}: {_label(stmt)}"
        for index, stmt in enumerate(ast.parse(source).body)
        if not _is_allowed(stmt, index) and _label(stmt) not in allowed
    ]


_ALLOWED_SOURCE = '''"""Doc."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from .x import f

if TYPE_CHECKING:
    from .y import Y

__all__ = ["REG"]
REG: list[int] = [f(1)]
HANDLER = partial(f, on=True)
'''

_TRY_SOURCE = "try:\n    import y\nexcept ImportError:\n    pass\n"
_DEF_FOO = "def foo() -> None: ...\n"
_DEF_GETATTR = "def __getattr__(name): ...\n"
_PKG = "mcp_coder/pkg/__init__.py"
_ROOT = "mcp_coder/__init__.py"
_WORKFLOW_UTILS = "mcp_coder/workflow_utils/__init__.py"


@pytest.mark.parametrize(
    ("source", "rel_path", "ok"),
    [
        pytest.param(_ALLOWED_SOURCE, _PKG, True, id="allowed-statements"),
        pytest.param(_DEF_FOO, _PKG, False, id="def"),
        pytest.param("class Foo: ...\n", _PKG, False, id="class"),
        pytest.param(
            "if TYPE_CHECKING:\n    import y\nelse:\n    y = None\n",
            _PKG,
            False,
            id="type-checking-with-else",
        ),
        pytest.param(_TRY_SOURCE, _ROOT, True, id="root-try"),
        pytest.param(_DEF_FOO, _ROOT, False, id="root-def"),
        pytest.param(_DEF_GETATTR, _ROOT, True, id="root-getattr"),
        pytest.param(_DEF_GETATTR, _WORKFLOW_UTILS, True, id="workflow-utils-getattr"),
        pytest.param(_DEF_FOO, _WORKFLOW_UTILS, False, id="workflow-utils-def"),
        pytest.param(_TRY_SOURCE, _PKG, False, id="try-not-excepted"),
        pytest.param(_DEF_GETATTR, _PKG, False, id="getattr-not-excepted"),
    ],
)
def test_checker_on_synthetic_source(source: str, rel_path: str, ok: bool) -> None:
    """The checker accepts allowed statements and flags others per file."""
    assert (find_init_violations(source, rel_path) == []) is ok


def test_init_files_follow_content_rule() -> None:
    """Every ``src/**/__init__.py`` follows the content rule."""
    violations: list[str] = []
    for path in sorted(SRC_DIR.rglob("__init__.py")):
        text = path.read_text(encoding="utf-8")
        violations.extend(
            find_init_violations(text, path.relative_to(SRC_DIR).as_posix())
        )
    assert not violations, "\n".join(violations)


def test_tach_packages_have_responsibility_docstring() -> None:
    """Every ``tach.toml`` package docstring has the required sections."""
    tach = tomllib.loads((REPO_DIR / "tach.toml").read_text(encoding="utf-8"))
    failures: list[str] = []
    for module in tach["modules"]:
        path: str = module["path"]
        if path in DOCSTRING_EXCLUDED:
            continue
        init = SRC_DIR / path.replace(".", "/") / "__init__.py"
        if not init.exists():  # single-file module
            continue
        doc = ast.get_docstring(ast.parse(init.read_text(encoding="utf-8"))) or ""
        failures.extend(
            f"{path}: missing {section}"
            for section in REQUIRED_SECTIONS
            if section not in doc
        )
    assert not failures, "\n".join(failures)
