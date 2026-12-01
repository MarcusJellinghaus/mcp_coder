# Summary — #1526 chore(tools): drop wrapper scripts covered by MCP tools or inlinable in CI

## Goal

Bring mcp_coder's `tools/` to the best version found in any sibling repo, file by file, and
remove wrapper scripts that an MCP tool or a one-line CI command replaces. mcp_coder's copy
then becomes the master that sibling repos copy (propagation is out of scope here).

Rules from the issue:
1. MCP equivalent and not used by CI → delete.
2. Used by CI, one-line working code → inline the line in `ci.yml`, delete `.sh` and `.bat`.
3. Used by CI with real logic (a Python program) → keep.
4. No MCP equivalent, used locally → keep (a `.sh` partner is optional).
5. Shared files: adopt any repo-neutral improvement a sibling has, then mcp_coder is master.

**Convergence guard:** adopt sibling code only where a step says so. Anything else that
differs is repo-specific or stale — leave it.

## Architectural / design changes

- **CI no longer depends on shell wrappers.** `import-linter`, `vulture`, `tach` and `deptry`
  run their tool directly in the `ci.yml` matrix (`lint-imports`,
  `vulture src tests vulture_whitelist.py --min-confidence 60`, `tach check`, `deptry src`).
  Matrix `name:` values (required-check names) stay unchanged. Local use goes through the
  MCP tools (`run_lint_imports_check`, `run_vulture_check`, `run_tach_check`,
  `run_deptry_check`, `run_ruff_check`, `run_mypy_check`, `run_pylint_check`).
- **`tools/` keeps only two kinds of script:** Python programs CI runs
  (`read_github_deps.py`, `check_no_url_deps.py`, `check_forbidden_calls.py`,
  `ci_coverage_summary.py`) and local helpers with no MCP equivalent (`tach_docs`,
  `pydeps_graph`, `reinstall_local`, `forbidden_calls_check`, `lychee_check`,
  `test_profiler*`, `get_pytest_performance_stats.bat`).
- **Shared files are repo-neutral.** Headers and docstrings no longer name mcp_coder where the
  file is meant to be copied as-is; the repo-specific bits are listed in the shared-files
  table's "What to adjust" column, which is the single inventory of `tools/` for propagation.
- **Behaviour fixes adopted from siblings:**
  - `ci_coverage_summary.py` strips the `src.<pkg>.` prefix that `coverage xml` writes after
    `coverage combine`, so the per-package table shows one row per package, not one `src` row.
    One `ROOT_PACKAGE` constant serves as display name and prefix.
  - `tach_docs.py` inserts tach's real Mermaid output instead of a hard-coded diagram, fails
    (exit 1) on empty output or a tach error and shows tach's stdout/stderr.
  - `pydeps_graph.{sh,bat}` no longer write stderr into the committed `.dot`.
  - `lychee_check` also checks `SECURITY.md`, forwards arguments, and gets a `.sh` partner.
  - `reinstall_local.sh` works on Windows Git Bash (`.venv/Scripts`, Windows-form env vars).
- **`read_github_deps.main(project_dir: Path | None = None)`** becomes testable; CI's
  `--specs` output is unchanged.
- **Docs:** one CI table in `python.md` (check → MCP tool → CI command) replaces two
  overlapping tables; the `github.md` CI template runs full pylint, whitelisted vulture and a
  separate `tests` job.

## Files

### Deleted
- `tools/lint_imports.sh`, `tools/lint_imports.bat`
- `tools/vulture_check.sh`, `tools/vulture_check.bat`
- `tools/tach_check.sh`, `tools/tach_check.bat`
- `tools/deptry_check.sh`, `tools/deptry_check.bat`
- `tools/ruff_check.sh`, `tools/ruff_check.bat`
- `tools/mypy.bat`
- `tools/pylint_check_for_errors.bat`

### Created
- `tests/tools/test_read_github_deps.py`
- `tools/lychee_check.sh`

### Modified
- `.github/workflows/ci.yml`
- `tach.toml`
- `tools/read_github_deps.py`
- `tools/ci_coverage_summary.py`, `tests/tools/test_ci_coverage_summary.py`
- `tools/tach_docs.py`, `tests/tools/test_tach_docs.py`
- `tools/pydeps_graph.sh`, `tools/pydeps_graph.bat`
- `tools/lychee_check.bat`
- `tools/test_profiler.bat`
- `tools/forbidden_calls_check.sh`, `tools/forbidden_calls_check.bat`, `tools/__init__.py`
- `tools/reinstall_local.sh`, `tools/reinstall_local.bat`
- `docs/architecture/dependencies/dependency_graph.html` (one line, by hand)
- `docs/architecture/dependencies/readme.md`
- `docs/processes-prompts/refactoring-guide.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`
- `docs/repository-setup/README.md`
- `docs/repository-setup/internal.md`
- `docs/repository-setup/python.md`
- `docs/repository-setup/github.md`

## Steps

| Step | Content |
|---|---|
| 1 | Delete the 12 wrappers, inline 4 commands in `ci.yml`, fix direct references |
| 2 | `read_github_deps.py`: adopt mcp-tools-py's copy + new tests (TDD) |
| 3 | `ci_coverage_summary.py`: `ROOT_PACKAGE` + `src.` prefix fix (TDD) |
| 4 | `tach_docs.py`: real Mermaid diagram + error handling (TDD) |
| 5 | `pydeps_graph.{sh,bat}` fixes + `dependencies/readme.md` |
| 6 | `lychee_check.bat` update + new `lychee_check.sh` |
| 7 | `test_profiler.bat`: escape parentheses |
| 8 | Repo-neutral headers: `forbidden_calls_check.{sh,bat}`, `tools/__init__.py` |
| 9 | `reinstall_local.{sh,bat}`: repo-neutral, Git Bash venv fix |
| 10 | Shared-files table (`README.md`) + `internal.md` |
| 11 | `python.md` CI table + `github.md` CI template |

## Constraints for every step

- The implement workflow has no Bash and no tach: shell scripts are edited, not run.
- Use MCP tools only (`delete_this_file`, `edit_file`, `save_file`, ...).
- After each step run `run_format_code`, `run_pylint_check`, `run_mypy_check` and the fast
  unit tests (`run_pytest_check` with `-n auto` and the "not …_integration" marker set from
  CLAUDE.md); all must pass.
- Comments and docstrings describe what the code does, not which issue changed it.

## Out of scope (manual, after merge — needs Bash)

- Run `tools/tach_docs.sh`, review and commit the regenerated `dependency_graph.html`.
- `git update-index --chmod=+x tools/lychee_check.sh`.
- Run `tools/pydeps_graph.sh`, commit the regenerated `.dot`.
- Test `source tools/reinstall_local.sh` on Windows Git Bash (fresh clone; with
  `MCP_CODER_VENV_PATH` set as `claude_local.bat` sets it).
- Check the next PR's coverage summary shows one row per package.
