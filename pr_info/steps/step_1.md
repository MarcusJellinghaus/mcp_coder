# Step 1 — Split the source: smoke test and FILE ACCESS section out of `verify.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly. This is a pure move (rules: `.claude/knowledge_base/refactoring_principles.md`). Change nothing inside a moved function. Edit only what this step lists. Finish with all checks green and produce exactly one commit.

## Preconditions

- `src/mcp_coder/cli/commands/verify.py` defines `_SMOKE_TEST_FILE`, `_smoke_test_skip_reason`, `_print_file_access_section` and `_run_mcp_edit_smoke_test` at top level. If not, write one line to `pr_info/.blocked.txt` and stop.
- The collection-count call from the summary reports **472**. If not, write one line with the actual count to `pr_info/.blocked.txt` and stop.

## TDD order

Pure move, so the existing tests are the spec. First do the source move (A), dry run included, so rope rewrites the imports project-wide and the dry run shows every file it touches (tests included). Then apply the test-side changes (B–E) as fix-ups on top of rope's output: where rope already rewrote an import or call that B or D names, bring it to the exact form given there (plain by-name imports, no module-qualified calls). Then run the tests. Do not commit between A and B–E: everything lands in one commit. Without the fixture (C), 15 tests would call the real LLM.

## A. Source move

**WHERE**: `src/mcp_coder/cli/commands/`

**HOW**:
1. `mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/cli/commands/verify.py", symbol_names=["_SMOKE_TEST_FILE", "_smoke_test_skip_reason", "_run_mcp_edit_smoke_test"], dest_file="src/mcp_coder/cli/commands/verify_mcp_edit_smoke.py", dry_run=True)`. Review, then run it without `dry_run`.
2. Same for `symbol_names=["_print_file_access_section"]`, `dest_file="src/mcp_coder/cli/commands/verify_file_access_section.py"`.
3. Apply the fix-up from the summary.

**WHAT** (signatures unchanged, bodies byte-identical):

`verify_mcp_edit_smoke.py`
```python
"""MCP edit smoke test for the verify command's LLM TEST section."""

import contextlib
from pathlib import Path

from ...llm.interface import prompt_llm
from ...mcp_workspace import FileAccess, get_file_access, validate_access_rules
from ...utils.text_io import write_repo_text
from ...utils.verify_render import Row

# POSIX spelling on all platforms: used in the LLM prompt and the access check
_SMOKE_TEST_FILE = ".scratch/mcp_coder_verify.md"

def _smoke_test_skip_reason(project_dir: Path) -> str | None: ...
def _run_mcp_edit_smoke_test(project_dir: Path, provider: str, mcp_config: str,
    symbols: dict[str, str], env_vars: dict[str, str] | None = None,
    settings_file: str | None = None) -> Row: ...
```

`verify_file_access_section.py`
```python
"""FILE ACCESS section of the verify command."""

from pathlib import Path

from ...mcp_workspace import format_file_access_section, verify_file_access
from ...utils.verify_render import Row, SectionBuilder
from .verify_sections import _lookup_reference_projects

def _print_file_access_section(project_dir: Path, mcp_config_path: str | None,
    env_vars: dict[str, str], symbols: dict[str, str], out: SectionBuilder) -> bool: ...
```

`verify.py` after the move:
- Add the by-name imports `from .verify_file_access_section import _print_file_access_section` and `from .verify_mcp_edit_smoke import _run_mcp_edit_smoke_test`. The call sites in `_run_verify` stay plain `_print_file_access_section(...)` / `_run_mcp_edit_smoke_test(...)`.
- Remove the imports that are now unused: `contextlib`, `FileAccess`, `format_file_access_section`, `get_file_access`, `validate_access_rules`, `verify_file_access`, `write_repo_text`, and `_lookup_reference_projects` from the `.verify_sections` import list. Keep the comment above that import; it still describes the remaining names.
- Keep `logger`, `execute_verify` and `_run_verify` unchanged.

**DATA**: unchanged. `_run_mcp_edit_smoke_test` returns a `Row`; `_print_file_access_section` returns `bool` (False when any row is [ERR]); `_smoke_test_skip_reason` returns `str | None`.

## B. `tests/cli/commands/test_verify_mcp_edit_smoke.py`

- Module docstring: `"""Tests for the _run_mcp_edit_smoke_test function in verify_mcp_edit_smoke."""` (name replacement only).
- Imports: `from mcp_coder.cli.commands.verify import execute_verify` and `from mcp_coder.cli.commands.verify_mcp_edit_smoke import _run_mcp_edit_smoke_test`.
- Change the 13 literal `"mcp_coder.cli.commands.verify.prompt_llm"` patches (on the tests that call `_run_mcp_edit_smoke_test` directly) to `"mcp_coder.cli.commands.verify_mcp_edit_smoke.prompt_llm"`.
- Change the 2 `f"{_VERIFY}.get_file_access"` patches (in `test_smoke_test_gitignore_check_error_displays_warning` and on `test_gitignore_check_error_does_not_stop_verify`) to the literal `"mcp_coder.cli.commands.verify_mcp_edit_smoke.get_file_access"`.
- Keep the 3 `f"{_VERIFY}.prompt_llm"` patches on the `execute_verify` tests, the `_VERIFY` constant and the class fixture `_mock_validate_mcp`.
- In `test_smoke_test_does_not_affect_exit_code`, the comment `# prompt_llm returns OK for test prompt but does not edit file` is stale after the move: `mock_prompt_llm` (`verify.prompt_llm`) now serves only the test prompt, and the smoke test's `prompt_llm` comes from the conftest autouse fixture `_mock_smoke_test_prompt_llm` (C). Per the issue's Decisions table (replace names only), change it to `# prompt_llm returns OK for test prompt but _mock_smoke_test_prompt_llm does not edit file`.

## C. `tests/cli/commands/conftest.py`

- In `_mock_verify_file_access`: `f"{_VERIFY}.verify_file_access"` → `"mcp_coder.cli.commands.verify_file_access_section.verify_file_access"`.
- In `_mock_lookup_reference_projects`: `f"{_VERIFY}._lookup_reference_projects"` → `"mcp_coder.cli.commands.verify_file_access_section._lookup_reference_projects"`.
- Keep both fixture names.
- Add directly after `_mock_lookup_reference_projects`:

```python
@pytest.fixture(autouse=True)
def _mock_smoke_test_prompt_llm() -> Generator[MagicMock, None, None]:
    """Keep the MCP edit smoke test inside execute_verify off the real LLM."""
    with patch(
        "mcp_coder.cli.commands.verify_mcp_edit_smoke.prompt_llm",
        return_value={"text": "done"},
    ) as mock:
        yield mock
```

- Keep every `_run_mcp_edit_smoke_test` patch at `verify` (incl. `_make_verify_mocks`).

## D. `tests/cli/commands/test_verify_file_access_section.py`

- Import line `from mcp_coder.cli.commands import verify, verify_sections` → `from mcp_coder.cli.commands import verify_file_access_section, verify_sections`.
- `real_file_access` fixture: `f"{verify.__name__}.verify_file_access"` → `f"{verify_file_access_section.__name__}.verify_file_access"`.
- `_section` helper: `verify._print_file_access_section(` → `verify_file_access_section._print_file_access_section(`.

## E. `vulture_whitelist.py`

Directly after the `_._mock_verify_file_access` entry, add:
```python
# cli/commands/conftest.py - Autouse fixture keeping the smoke test's prompt_llm off the real LLM
_._mock_smoke_test_prompt_llm
```

## ALGORITHM (verification)

```
run format_code
run mypy, ruff, lint-imports, tach, vulture, pylint (all must pass)
run pytest <UNIT> on tests/cli/commands; then the full <UNIT> suite once
collection count == 472
search tests/ for r"verify\.(verify_file_access|_lookup_reference_projects|get_file_access)['\"]" and r"_VERIFY\}\.(verify_file_access|_lookup_reference_projects|get_file_access)" -> 0 hits
check_file_size(max_lines=650): none of verify.py, verify_mcp_edit_smoke.py, verify_file_access_section.py, conftest.py listed
```

In `test_verify_mcp_edit_smoke.py`, `verify.prompt_llm` may remain only as `f"{_VERIFY}.prompt_llm"` on the 3 `execute_verify` tests.

If a check fails and no edit allowed by this step fixes it, write one line to `pr_info/.blocked.txt` and stop.

## Commit

Run `mcp__mcp-tools-py__run_format_code`, then commit all files above:
`refactor(verify): move smoke test and FILE ACCESS section out of verify.py`
