"""Guard: no code outside ``config`` reads ``labels.json`` or its raw dicts.

``config.label_config`` is the only owner of the labels file; everyone else
uses ``load_label_catalogue()``. This scans ``src/``, ``tools/`` and ``tests/``
(``src/mcp_coder/config/`` and ``tests/config/`` exempt) for:

1. ``from ...config.label_config import`` of a private name or
   ``validate_labels_config``;
2. attribute access ``label_config.<private name>`` (also through an alias);
3. a string ``"labels.json"`` or one ending in ``/labels.json`` (opening it);
4. a string containing ``label_config._`` or
   ``label_config.validate_labels_config`` (patch targets);
5. in ``src/`` and ``tools/`` only: any use of ``catalogue_from_config`` —
   production code gets the model from ``load_label_catalogue()`` alone.

Docstrings are skipped.
"""

from __future__ import annotations

import ast
from pathlib import Path, PurePosixPath

import pytest

_REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents if p.name == "tests"
).parent

_MODULE_SUFFIX = "config.label_config"
_PARENT_SUFFIX = "config"
_MODULE_NAME = "label_config"
_VALIDATOR = "validate_labels_config"
_BUILDER = "catalogue_from_config"
_FILE_NAME = "labels.json"
_PATCH_MARKERS = (f"{_MODULE_NAME}._", f"{_MODULE_NAME}.{_VALIDATOR}")

# (scanned root, exempt subfolder or None)
_SCANNED: tuple[tuple[str, str | None], ...] = (
    ("src", "src/mcp_coder/config"),
    ("tools", None),
    ("tests", "tests/config"),
)


def _is_hidden(name: str) -> bool:
    """True for a name only ``config`` and ``tests/config`` may use."""
    return name.startswith("_") or name == _VALIDATOR


def _is_production(rel_path: PurePosixPath) -> bool:
    """True for files under ``src/`` or ``tools/``."""
    return rel_path.parts[0] in ("src", "tools")


def _dotted(node: ast.expr) -> str | None:
    """Return ``a.b.c`` for a Name/Attribute chain, else None."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return None if base is None else f"{base}.{node.attr}"
    return None


def _docstring_ids(tree: ast.AST) -> set[int]:
    """Return the ids of the docstring Constant nodes of *tree*."""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            first = node.body[0] if node.body else None
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                ids.add(id(first.value))
    return ids


def _module_aliases(tree: ast.AST) -> set[str]:
    """Names bound to the ``label_config`` module object by the imports."""
    names = {_MODULE_NAME}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.endswith(_MODULE_SUFFIX):
                    names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and (node.module or "").endswith(
            _PARENT_SUFFIX
        ):
            for alias in node.names:
                if alias.name == _MODULE_NAME:
                    names.add(alias.asname or alias.name)
    return names


def _is_module_ref(node: ast.expr, aliases: set[str]) -> bool:
    """True if *node* names the ``label_config`` module."""
    dotted = _dotted(node)
    return dotted is not None and (
        dotted in aliases or dotted.endswith(f".{_MODULE_NAME}")
    )


def _string_reason(value: str) -> str | None:
    """Return why a string constant is a raw read, else None."""
    if value == _FILE_NAME or value.endswith(f"/{_FILE_NAME}"):
        return f"names {_FILE_NAME}"
    if any(marker in value for marker in _PATCH_MARKERS):
        return "patch target inside label_config"
    return None


def _node_reasons(node: ast.AST, aliases: set[str], production: bool) -> list[str]:
    """Return the rule breaks of one node (docstrings already excluded)."""
    reasons: list[str] = []
    if isinstance(node, ast.ImportFrom):
        names = [alias.name for alias in node.names]
        if (node.module or "").endswith(_MODULE_SUFFIX):
            reasons.extend(
                f"imports {name} from label_config"
                for name in names
                if _is_hidden(name)
            )
        if production and _BUILDER in names:
            reasons.append(f"imports {_BUILDER}")
    elif isinstance(node, ast.Attribute):
        if _is_hidden(node.attr) and _is_module_ref(node.value, aliases):
            reasons.append(f"uses label_config.{node.attr}")
        if production and node.attr == _BUILDER:
            reasons.append(f"uses {_BUILDER}")
    elif isinstance(node, ast.Name):
        if production and node.id == _BUILDER:
            reasons.append(f"uses {_BUILDER}")
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        reason = _string_reason(node.value)
        if reason is not None:
            reasons.append(reason)
    return reasons


def _violations(source: str, rel_path: PurePosixPath) -> list[str]:
    """Return ``file:line: reason`` for each raw label read in *source*."""
    tree = ast.parse(source)
    docstrings = _docstring_ids(tree)
    aliases = _module_aliases(tree)
    production = _is_production(rel_path)
    found: list[str] = []
    for node in ast.walk(tree):
        if id(node) in docstrings:
            continue
        found.extend(
            f"{rel_path}:{getattr(node, 'lineno', 0)}: {reason}"
            for reason in _node_reasons(node, aliases, production)
        )
    return sorted(set(found))


def _scanned_files() -> list[PurePosixPath]:
    """Every scanned ``*.py`` file, relative to the repo root."""
    files: list[PurePosixPath] = []
    for root, exempt in _SCANNED:
        for path in sorted((_REPO_ROOT / root).rglob("*.py")):
            rel = PurePosixPath(path.relative_to(_REPO_ROOT).as_posix())
            if exempt is not None and rel.is_relative_to(exempt):
                continue
            files.append(rel)
    return files


_TESTS = PurePosixPath("tests/some/test_x.py")
_SRC = PurePosixPath("src/mcp_coder/some/module.py")


@pytest.mark.parametrize(
    "source",
    [
        "from mcp_coder.config.label_config import _read_labels_file",
        "from mcp_coder.config.label_config import validate_labels_config",
        "from mcp_coder.config import label_config\nlabel_config._read_labels_file(p)",
        "import mcp_coder.config.label_config as lc\nlc.validate_labels_config(c)",
        "from mcp_coder.config import label_config as lc\nlc._read_labels_file(p)",
        'open("labels.json")',
        'root / "labels.json"',
        'Path("src/mcp_coder/config/labels.json")',
        'patch("mcp_coder.config.label_config._read_labels_file")',
        'patch("mcp_coder.config.label_config.validate_labels_config")',
    ],
)
def test_guard_flags_raw_read(source: str) -> None:
    """Each rule 1-4 snippet is a hit, in tests and in src alike."""
    assert _violations(source, _TESTS)
    assert _violations(source, _SRC)


@pytest.mark.parametrize(
    "source",
    [
        "from mcp_coder.config.label_config import catalogue_from_config",
        "catalogue_from_config(data)",
        "from mcp_coder.config import label_config\n"
        "label_config.catalogue_from_config(data)",
    ],
)
def test_guard_flags_builder_in_production_only(source: str) -> None:
    """Rule 5: the builder is a hit in src/ and tools/, not in tests/."""
    assert _violations(source, _SRC)
    assert _violations(source, PurePosixPath("tools/x.py"))
    assert not _violations(source, _TESTS)


@pytest.mark.parametrize(
    "source",
    [
        '"""Reads labels.json once."""',
        'def f() -> None:\n    """Return the labels.json data."""',
        'class C:\n    """labels.json"""',
        "from mcp_coder.config.label_config import load_label_catalogue",
        'patch("mcp_coder.x.load_label_catalogue")',
        'msg = f"Label {name}: missing; labels.json: {value!r}"',
        'Path("tests/workflows/config/test_labels.json")',
        "from mcp_coder.config.label_config import StatusInfo",
    ],
)
def test_guard_ignores_allowed_use(source: str) -> None:
    """Docstrings, the public API and messages naming the file are no hit."""
    assert not _violations(source, _SRC)


@pytest.mark.parametrize("path", _scanned_files(), ids=str)
def test_no_raw_label_reads(path: PurePosixPath) -> None:
    """No file outside config reads labels.json or the private reader."""
    source = (_REPO_ROOT / path).read_text(encoding="utf-8")
    violations = _violations(source, path)
    assert not violations, "\n".join(violations)
