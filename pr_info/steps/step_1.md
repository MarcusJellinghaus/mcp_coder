# Step 1: Shim `mcp_coder.utils.toolkit_contract`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the test first, then the shim, then the import-linter and doc edits. Run the
project's checks; one commit for the whole step.

## Precondition

`mcp_coder_utils.toolkit_contract` must be importable in the project venv (it exists since
mcp-coder-utils PR #102). If importing it fails, write one line to `pr_info/.blocked.txt`
and stop.

## WHERE

- Create `tests/utils/test_toolkit_contract_shim.py`
- Create `src/mcp_coder/utils/toolkit_contract.py`
- Modify `.importlinter`
- Modify `.claude/CLAUDE.md`
- Modify `docs/architecture/toolkit-interface.md`
- Modify `docs/architecture/architecture.md`

## WHAT

### Test (first) — `tests/utils/test_toolkit_contract_shim.py`

```python
"""The toolkit_contract shim re-exports mcp-coder-utils' check_toolkit unchanged."""

import mcp_coder_utils.toolkit_contract as upstream

from mcp_coder.utils import toolkit_contract as shim


def test_shim_reexports_check_toolkit() -> None:
    """check_toolkit is the very same object in the shim."""
    assert shim.check_toolkit is upstream.check_toolkit
```

Tests may import `mcp_coder_utils` directly (same as `tests/utils/test_verify_render_shim.py`).

### Shim — `src/mcp_coder/utils/toolkit_contract.py`

```python
"""Shim for mcp-coder-utils' toolkit contract check."""

from mcp_coder_utils.toolkit_contract import check_toolkit

__all__ = ["check_toolkit"]
```

## HOW

- `.importlinter`, contract `[importlinter:contract:mcp_coder_utils_isolation]`, append to
  `ignore_imports` after `mcp_coder.utils.fs -> mcp_coder_utils`:
  `    mcp_coder.utils.toolkit_contract -> mcp_coder_utils`
- `.claude/CLAUDE.md`, Shared Libraries table: add a row after the `mcp_coder.utils.toolkit` row:
  `| \`mcp_coder.utils.toolkit_contract\` | \`mcp_coder_utils.toolkit_contract\` | \`check_toolkit\` |`
- `docs/architecture/toolkit-interface.md` lines 14-15 currently read
  "mcp-coder imports them only through the `mcp_coder.utils.toolkit` shim." Reword so the
  types come through `mcp_coder.utils.toolkit` and the contract check `check_toolkit`
  (used by the toolkit contract tests) through `mcp_coder.utils.toolkit_contract`.
- `docs/architecture/architecture.md` line 97 (shims row): add
  `` `utils/toolkit_contract` (toolkit contract check) `` after `` `utils/toolkit` (toolkit contract) ``.

## ALGORITHM

None — pure re-export.

## DATA

`check_toolkit(toolkit, project_dir, *, failing_request="test@quick") -> list[str]`,
re-exported unchanged.
