# Step 1 — Delete wrapper scripts, inline their commands in CI

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> Delete the listed wrapper scripts, inline their commands in `.github/workflows/ci.yml`,
> and fix the listed direct references. No Python code changes. Run the checks listed below,
> then produce one commit.

## WHERE

Delete (with `mcp__mcp-workspace__delete_this_file`):
- `tools/lint_imports.sh`, `tools/lint_imports.bat`
- `tools/vulture_check.sh`, `tools/vulture_check.bat`
- `tools/tach_check.sh`, `tools/tach_check.bat`
- `tools/deptry_check.sh`, `tools/deptry_check.bat`
- `tools/ruff_check.sh`, `tools/ruff_check.bat`
- `tools/mypy.bat`
- `tools/pylint_check_for_errors.bat`

Modify:
- `.github/workflows/ci.yml`
- `tach.toml`
- `docs/architecture/dependencies/dependency_graph.html`
- `docs/processes-prompts/refactoring-guide.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`

## WHAT

### `.github/workflows/ci.yml` — 4 matrix `cmd` values; keep every `name:` unchanged

| Job | name | Old cmd | New cmd |
|---|---|---|---|
| `push-checks` | `import-linter` | `uv pip show import-linter \| grep Version && ./tools/lint_imports.sh` | `uv pip show import-linter \| grep Version && lint-imports` |
| `push-checks` | `vulture` | `vulture --version && ./tools/vulture_check.sh` | `vulture --version && vulture src tests vulture_whitelist.py --min-confidence 60` |
| `pr-checks` | `tach` | `tach --version && ./tools/tach_check.sh` | `tach --version && tach check` |
| `pr-checks` | `deptry` | `deptry --version && ./tools/deptry_check.sh` | `deptry --version && deptry src` |

### `tach.toml`
Header line `# Run with: tach check (or tools/tach_check.bat)` → `# Run with: tach check`.

### `docs/architecture/dependencies/dependency_graph.html`
Delete only the line `<li><code>tools\\tach_check.bat</code> - Run boundary check</li>`.
(Full regeneration happens after merge.)

### `docs/processes-prompts/refactoring-guide.md` ("Standard Checks")
- "For humans / CI" block: `./tools/lint_imports.sh` → `lint-imports`,
  `./tools/tach_check.sh` → `tach check`.
- "For Claude Code" block: drop the trailing `# = ./tools/lint_imports.sh` and
  `# = ./tools/tach_check.sh` comments (keep the tool names).

### `docs/repository-setup/claude-permissions/tool-inventory.md`
Rewrite the row
`| ./tools/lint_imports.sh, tach_check.sh, vulture_check.sh | U | checks | run_lint_imports_check, ... | ✓ |`
like the `format_all.sh` row below it:
`` | `./tools/lint_imports.sh`, `tach_check.sh`, `vulture_check.sh` | U | — | not in this repo → delete? | ✓ | ``

## ALGORITHM
None (file deletions and text edits).

## Verification
- `search_files` for `lint_imports\.(sh|bat)|vulture_check\.(sh|bat)|tach_check\.(sh|bat)|deptry_check\.(sh|bat)|ruff_check\.(sh|bat)|mypy\.bat|pylint_check_for_errors`
  → remaining hits only in: `tools/tach_docs.py` (step 4), `docs/repository-setup/python.md`
  (step 11), the rewritten `tool-inventory.md` row, and the `pr_info/` plan files.
  (`README.md`'s rows use `{sh,bat}` / `.*` forms this regex doesn't match; step 10 checks them.)
- Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`chore(tools): drop wrapper scripts covered by MCP tools or inlined in CI`
