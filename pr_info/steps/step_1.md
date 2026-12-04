# Step 1 — Shim `checks.file_sizes`, remove `--generate-allowlist`, delete `list_files` wrapper

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement step 1 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_1.md`.
> Write the tests first, then the implementation. Run pylint, mypy, pytest (fast unit tests,
> `-n auto`), tach and lint-imports; all must pass. Format, then make exactly one commit.

## WHERE

- `src/mcp_coder/checks/file_sizes.py` (rewrite)
- `src/mcp_coder/checks/__init__.py`
- `src/mcp_coder/mcp_workspace.py`
- `tach.toml`
- `src/mcp_coder/cli/parsers.py`
- `src/mcp_coder/cli/commands/check_file_sizes.py`
- `tests/checks/test_file_sizes.py` (replace)
- `tests/cli/commands/test_check_file_sizes.py`
- `docs/cli-reference.md` (only remove the removed flag — required by `tests/docs/test_cli_reference.py::test_flags_in_command_sections_exist`)

## WHAT

### Tests first

`tests/checks/test_file_sizes.py` — replace the whole file with a shim-contract test (model:
`tests/checks/test_branch_status.py`):

```python
import mcp_workspace.checks.file_sizes as upstream
import mcp_coder.checks.file_sizes as shim

def test_shim_reexports_upstream_objects() -> None:
    assert set(shim.__all__) == {
        "CheckResult", "FileMetrics", "check_file_sizes", "count_lines",
        "load_allowlist", "render_allowlisted", "render_output",
    }
    for name in shim.__all__:
        assert getattr(shim, name) is getattr(upstream, name)
```

`tests/cli/commands/test_check_file_sizes.py`:
- Delete the five `--generate-allowlist` tests (`test_generate_allowlist_outputs_paths`,
  `test_generate_allowlist_returns_zero_when_no_violations`, `test_generate_allowlist_flag_parsing`,
  `test_generate_allowlist_outputs_violation_paths`, `test_generate_allowlist_with_no_violations`).
- Remove `generate_allowlist=...` from every `argparse.Namespace`, and
  `assert call_args.generate_allowlist is False` from `test_default_argument_values`.
- `FileMetrics(path=Path("src/big_file.py"), ...)` → `FileMetrics(path="src/big_file.py", ...)`.
- Add one end-to-end test that the pass output uses upstream wording, e.g. with one 50-line file
  and `max_lines=600`: `"File size check passed: all" in out and "within 600 lines" in out`.
- Add one test: a stale entry is reported on failure too (`"Stale allowlist entries (1):"` present
  together with a violation).

### Implementation

`src/mcp_coder/checks/file_sizes.py`:

```python
"""Thin shim re-exporting the file-size check from mcp_workspace.

The CLI and the ``check_file_size`` MCP tool share this implementation, so the
same allowlist gives the same result. Only names mcp-coder uses are re-exported.
"""

from mcp_workspace.checks.file_sizes import (
    CheckResult, FileMetrics, check_file_sizes, count_lines,
    load_allowlist, render_allowlisted, render_output,
)

__all__: list[str] = [ ...the 7 names... ]
```

`src/mcp_coder/checks/__init__.py`: keep only `from .branch_status import collect_branch_status`
and `__all__ = ["collect_branch_status"]` (`tests/test_module_exports.py` imports it from the package).

`src/mcp_coder/mcp_workspace.py`:
- Delete `list_files`, the `_list_files` import, `_external_logger`, `"list_files"` from `__all__`,
  and the now-unused `logging` / `Path` imports.
- Docstring first line: `"""Wrapper for mcp-workspace gitignore and file access utilities.`

`tach.toml`:
- In `[[modules]] path = "mcp_coder.checks"` remove
  `{ path = "mcp_coder.mcp_workspace" }, # MCP workspace file utilities`.
- Comment above `path = "mcp_coder.mcp_workspace"`: replace
  `# MCP workspace file utilities (list_files, etc.).` with
  `# MCP workspace gitignore, file access and verify-section re-exports.`

`src/mcp_coder/cli/parsers.py`: delete the `--generate-allowlist` argument (nothing else yet).

`src/mcp_coder/cli/commands/check_file_sizes.py`:

```python
from mcp_coder.checks.file_sizes import check_file_sizes, load_allowlist, render_output

def execute_check_file_sizes(args: argparse.Namespace) -> int:
    # unchanged project_dir / allowlist handling, then:
    result = check_file_sizes(project_dir, args.max_lines, allowlist)
    print(render_output(result, args.max_lines))
    return 0 if result.passed else 1
```

`docs/cli-reference.md` `### check file-size`: remove the sentence about `--generate-allowlist`
and the `mcp-coder check file-size --generate-allowlist > .large-files-allowlist` example line.
Full docs come in step 4.

## DATA

- `FileMetrics.path` is now `str` with forward slashes; `CheckResult.stale_entries` is sorted.
- Exit codes unchanged: 0 pass, 1 violations.

## Checks

- `tach` passes with the dependency removed (no `mcp_coder.checks.*` module imports `mcp_coder.mcp_workspace`).
- `vulture` / pylint: no unused imports left in `mcp_workspace.py`.
