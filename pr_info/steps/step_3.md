# Step 3 — Test: `__init__.py` content rule

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Create `tests/test_package_structure.py` with an AST checker that enforces the
> `__init__.py` content rule (decision 1) with the two per-statement-type exceptions
> (decision 2), a parametrised test on synthetic sources, and a test over every
> `src/**/__init__.py`. Write the synthetic tests first, then the checker. One commit.

## WHERE

- New: `tests/test_package_structure.py`

## Precondition

Steps 1 and 2 are committed. If the real-file test reports a violation in a file other
than the two exceptions listed below, write one line to `pr_info/.blocked.txt` naming the
file and statement, and stop.

## WHAT

```python
SRC_DIR: Path = Path(__file__).resolve().parents[1] / "src"

# rel path (posix, relative to src/) -> (allowed statement labels, reason)
INIT_EXCEPTIONS: dict[str, tuple[frozenset[str], str]] = {
    "mcp_coder/__init__.py": (
        frozenset({"try"}),
        "dependency guard must run before the heavy imports; __version__ fallback",
    ),
    "mcp_coder/workflow_utils/__init__.py": (
        frozenset({"def __getattr__"}),
        "PEP 562 lazy loading of commit_operations / label_transitions",
    ),
}

def _label(stmt: ast.stmt) -> str: ...
def _is_allowed(stmt: ast.stmt, index: int) -> bool: ...
def find_init_violations(source: str, rel_path: str) -> list[str]: ...

@pytest.mark.parametrize(("source", "rel_path", "ok"), [...])
def test_checker_on_synthetic_source(source: str, rel_path: str, ok: bool) -> None: ...

def test_init_files_follow_content_rule() -> None: ...
```

## ALGORITHM

```
_label: def/async def -> "def <name>"; class -> "class <name>"; else type(stmt).__name__.lower()
_is_allowed(stmt, i):
    i == 0 and stmt is Expr of str Constant            -> True   (docstring)
    stmt is Import | ImportFrom | Assign | AnnAssign   -> True
    stmt is If, test is Name "TYPE_CHECKING", no orelse -> True   (body not inspected)
    else False
find_init_violations: allowed = INIT_EXCEPTIONS.get(rel_path, (frozenset(), ""))[0]
    return [f"{rel_path}:{s.lineno}: {_label(s)}" for i, s in enumerate(ast.parse(source).body)
            if not _is_allowed(s, i) and _label(s) not in allowed]
```

`test_init_files_follow_content_rule`: for each `SRC_DIR.rglob("__init__.py")`, read with
`encoding="utf-8"`, collect `find_init_violations(text, path.relative_to(SRC_DIR).as_posix())`;
`assert not violations`. A whole allowed `try` is accepted; its body is not inspected.

## Synthetic cases (parametrised)

| Case | `rel_path` | ok |
|------|-----------|----|
| `_ALLOWED_SOURCE` (below) | `mcp_coder/pkg/__init__.py` | True |
| `def foo() -> None: ...` | `mcp_coder/pkg/__init__.py` | False |
| `class Foo: ...` | `mcp_coder/pkg/__init__.py` | False |
| `if TYPE_CHECKING:\n    import y\nelse:\n    y = None\n` | `mcp_coder/pkg/__init__.py` | False |
| `try:\n    import y\nexcept ImportError:\n    pass\n` | `mcp_coder/__init__.py` | True |
| `def foo() -> None: ...` | `mcp_coder/__init__.py` | False |
| `def __getattr__(name): ...` | `mcp_coder/workflow_utils/__init__.py` | True |
| `def foo() -> None: ...` | `mcp_coder/workflow_utils/__init__.py` | False |
| `try:\n    import y\nexcept ImportError:\n    pass\n` | `mcp_coder/pkg/__init__.py` | False |
| `def __getattr__(name): ...` | `mcp_coder/pkg/__init__.py` | False |

```python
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
```

Assert `(find_init_violations(source, rel_path) == []) is ok`. Sources are parsed only,
never executed.

## DATA

- `find_init_violations` → `list[str]`, one `"<rel_path>:<lineno>: <label>"` per violation;
  empty list means the file follows the rule.

## Done when

- All `src/**/__init__.py` pass; the synthetic cases prove a new `def` fails in any file,
  including the two exception files.
- The project's checks pass.
