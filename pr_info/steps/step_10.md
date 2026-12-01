# Step 10 — Shared-files table (`README.md`) and `internal.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_10.md` exactly.
> Update the `tools/` rows of the shared-files table in `docs/repository-setup/README.md`
> and remove the moved rows from `docs/repository-setup/internal.md`. Docs only. Run the
> checks, produce one commit.

## WHERE
- `docs/repository-setup/README.md` ("Files Shared With Other Projects" table; columns
  `File / Folder | Cat | Mandatory? | Copy as-is? | What to adjust`)
- `docs/repository-setup/internal.md` ("Other Internal Scripts")

## WHAT

### `README.md`
Remove these rows:
- `` `tools/lint_imports.{sh,bat}`, `tach_check.*`, `vulture_check.*` ``
- `` `tools/ruff_check.{sh,bat}` ``
- `` `tools/reinstall_local.*` `` (I row)
- `` `tools/read_github_deps.py`, `tools/safe_delete_folder.py` `` (combined I row)

Insert, where the removed `tools/lint_imports` row was:

| File / Folder | Cat | Mandatory? | Copy as-is? | What to adjust |
|---|---|---|---|---|
| `tools/check_no_url_deps.py` | P | No | Yes | — |
| `tools/read_github_deps.py` | P | No | Yes | — |
| `tools/ci_coverage_summary.py` | P | No | Mostly | `ROOT_PACKAGE`, caveat text |
| `tools/check_forbidden_calls.py` | P | No | No | docstring, `_QUALITY_TOOLS`, `RULES` |
| `tools/forbidden_calls_check.{sh,bat}` | P | No | Yes | — |
| `tools/reinstall_local.{sh,bat}` | P | No | Yes | — |
| `tools/tach_docs.py` | P | No | No | title, module list, output dir |
| `tools/tach_docs.{sh,bat}` | P | No | Mostly | output paths in comments |
| `tools/pydeps_graph.{sh,bat}` | P | No | Mostly | package path, output dir |
| `tools/__init__.py` | P | No | Yes | — |
| `tools/test_profiler*.bat`, `tools/test_profiler.md`, `tools/test_profiler_plugin/` | P | No | Yes | — |
| `tools/get_pytest_performance_stats.bat` | P | No | No | marker list |
| `tools/lychee_check.{sh,bat}` | G | No | Mostly | file list |

Replace the combined I row with:
`` | `tools/safe_delete_folder.py` | I | — | — | mcp-coder repo only | ``

### `internal.md`
Remove the rows for `tools/reinstall_local.bat`, `tools/reinstall_local.sh`;
`tools/read_github_deps.py`; `tools/__init__.py`. Keep all other rows.

## ALGORITHM
None.

## Verification
- `search_files` for `lint_imports|ruff_check|tach_check|vulture_check` in
  `docs/repository-setup/README.md` → no hits.
- Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`docs(repository-setup): update tools/ rows of the shared-files table`
