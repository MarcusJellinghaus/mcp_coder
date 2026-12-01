# Step 11 — `python.md` CI table and `github.md` CI template

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_11.md` exactly.
> Merge the quality-tool tables of `docs/repository-setup/python.md` into one CI table and
> fix the CI example in `docs/repository-setup/github.md`. Docs only. Run the checks,
> produce one commit.

## WHERE
- `docs/repository-setup/python.md`
- `docs/repository-setup/github.md` ("CI Workflow Example" YAML block)

## WHAT

### `python.md`
1. Key Sections table, `[tool.ruff]` row: `tools/ruff_check.sh` / `.bat` →
   `mcp__mcp-tools-py__run_ruff_check` (keep `run_format_code`).
2. "CI Workflow for Python": replace the `Matrix item | Tool` table with (rows in `ci.yml`
   matrix order):

   | Check | MCP tool | CI command |
   |---|---|---|
   | `ruff-format` | `run_format_code` | `ruff format --check src tests tools` |
   | `ruff` | `run_ruff_check` | `ruff check src tests tools` |
   | `mypy` | `run_mypy_check` | `mypy --strict src tests tools` |
   | `file-size` | `check_file_size` (mcp-workspace) | `mcp-coder check file-size --max-lines 750 --allowlist-file .large-files-allowlist` |
   | `no-url-deps` | — | `python tools/check_no_url_deps.py` |
   | `forbidden-calls` | — | `python tools/check_forbidden_calls.py` |
   | `import-linter` | `run_lint_imports_check` | `lint-imports` |
   | `vulture` | `run_vulture_check` | `vulture src tests vulture_whitelist.py --min-confidence 60` |
   | `pylint` | `run_pylint_check` | `pylint ./src ./tests ./tools` |
   | `tach` | `run_tach_check` | `tach check` |
   | `deptry` | `run_deptry_check` | `deptry src` |

   Followed by one sentence: tests run as their own jobs (`unit-tests`,
   `integration-tests`); locally use `run_pytest_check`.
3. "Development Tools":
   - Replace "Convenience scripts for local development. Create a `tools/` directory with
     these scripts:" with a pointer: the shared `tools/` scripts and what to adjust are in
     the [shared-files table](README.md#files-shared-with-other-projects).
   - Keep "Formatting Tools".
   - Delete the whole "Quality Check Tools" subsection (table, "For Claude Code" note and
     "Shell scripts are for human developers and CI pipelines").
   - Keep "Performance Analysis Tools" unchanged.

### `github.md` CI example
- `pylint -E ./src ./tests ./tools` → `pylint ./src ./tests ./tools`.
- `vulture src tests --min-confidence 60` → `vulture src tests vulture_whitelist.py --min-confidence 60`.
- Remove the `pytest` matrix item; add a separate job after `test`:
  ```yaml
  tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
        with:
          python-version: "3.11"
      - run: pip install -e ".[dev]"
      - run: pytest
  ```

## ALGORITHM
None.

## Verification
- `search_files` for `ruff_check\.(sh|bat)|lint_imports\.(sh|bat)|tach_check\.(sh|bat)|vulture_check\.(sh|bat)|deptry_check\.(sh|bat)|mypy\.bat|pylint_check_for_errors|errors only|pylint -E`
  in `docs/` → only the rewritten `tool-inventory.md` row remains (the `run_*_check` MCP
  tool names don't match).
- Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`docs(repository-setup): one CI table with MCP tools; fix CI template`
