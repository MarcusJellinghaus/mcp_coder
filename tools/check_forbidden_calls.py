"""Fail if ``src/`` runs git, gh or quality tools as a subprocess.

Rules (no allowlist):

- ``git``: an argv list starting with ``"git"`` (``["git", ...]``, also split
  across lines). Use ``mcp_coder.mcp_workspace_git`` instead.
- ``gh``: an argv list starting with ``"gh"``, also split across lines. Use
  ``mcp_coder.mcp_workspace_github`` instead.
- ``quality-tools``: an argv with a Python quality tool (pytest, pylint, mypy,
  ruff, vulture, bandit, lint-imports, tach, deptry) as ``["<tool>"``,
  ``"-m", "<tool>"`` or ``"run", "<tool>"``, also split across lines. Use the
  quality-tool boundary instead.

This is a text scan, not an AST check. It guards against accidents, not
deliberate bypass: an argv that never spells ``"git"`` literally
(``[GIT_BIN, ...]``, ``shlex.split("git status")``) is not caught.

``quality-tools`` also misses ``[exe, "pytest"]``, ``("pytest", "-q")``, flags
between ``run`` and the tool, ``["uvx", "ruff"]`` and shell strings. It can hit
non-argv text such as ``x = ["mypy", "pylint"]``, ``cfg["mypy"]`` or
``Literal["pytest", "mypy"]``. Nothing in ``src/`` does today; narrow the
pattern if later work needs such text.

Out of scope: tests, shell text in ``command_templates.py``,
and scripts under ``tools/``.
"""

import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Rule:
    """A forbidden pattern and the roots it applies to."""

    id: str
    patterns: tuple[re.Pattern[str], ...]
    paths: tuple[str, ...]
    message: str


_QUALITY_TOOLS = "pytest|pylint|mypy|ruff|vulture|bandit|lint-imports|tach|deptry"

RULES: tuple[Rule, ...] = (
    Rule(
        "git",
        (re.compile(r'\[\s*"git"'),),
        ("src",),
        "use `mcp_coder.mcp_workspace_git`",
    ),
    Rule(
        "gh",
        (re.compile(r'\[\s*"gh"'),),
        ("src",),
        "use `mcp_coder.mcp_workspace_github`",
    ),
    Rule(
        "quality-tools",
        (re.compile(rf'(?:\[\s*|"-m",\s*|"run",\s*)"(?:{_QUALITY_TOOLS})"'),),
        ("src",),
        "use the quality-tool boundary, not a subprocess",
    ),
)


def _applies(rule: Rule, rel_path: str) -> bool:
    return any(rel_path.startswith(f"{root}/") for root in rule.paths)


def find_violations(
    rel_path: str, text: str, rules: Sequence[Rule] = RULES
) -> list[str]:
    """Return "<path>:<line>: [<rule id>] <message>" for every hit in one file."""
    hits: list[str] = []
    for rule in rules:
        if not _applies(rule, rel_path):
            continue
        for pattern in rule.patterns:
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                hits.append(f"{rel_path}:{line}: [{rule.id}] {rule.message}")
    return hits


def scan(root: Path) -> list[str]:
    """Return all violations in every *.py under ``root / "src"``."""
    hits: list[str] = []
    for py in sorted((root / "src").rglob("*.py")):
        rel_path = py.relative_to(root).as_posix()
        hits.extend(find_violations(rel_path, py.read_text(encoding="utf-8")))
    return hits


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def main() -> int:
    """Print violations; return 1 if any, else 0."""
    hits = scan(_repo_root())
    if hits:
        for hit in hits:
            print(hit)
        print()
        print(f"ERROR: {len(hits)} forbidden call(s) found in src/")
        return 1

    print("OK: no forbidden calls")
    return 0


if __name__ == "__main__":
    sys.exit(main())
