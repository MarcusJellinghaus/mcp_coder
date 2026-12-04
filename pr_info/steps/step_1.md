# Step 1 — `mcp_workspace_isolation` contract replaces the script's import rules

See [summary.md](summary.md) for context.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only:
> add the `mcp_workspace_isolation` contract to `.importlinter`, remove the two
> `workspace-*-direct-import` rules from `tools/check_forbidden_calls.py` and their four
> tests, and update the two docs as described. Run the checks listed at the end; all must
> pass. One commit.

## Precondition

Before editing, confirm with `search_files` (pattern `^\s*(from|import) mcp_workspace\b`,
glob `src/**/*.py`) that exactly these modules import `mcp_workspace`:
`src/mcp_coder/mcp_workspace.py`, `src/mcp_coder/mcp_workspace_git.py`,
`src/mcp_coder/mcp_workspace_github.py`, `src/mcp_coder/checks/branch_status.py`.
If any other module matches, write one line to `pr_info/.blocked.txt` naming it and stop.

## WHERE / WHAT / HOW

### 1. `.importlinter`

Replace the two comment blocks "Contract: MCP Workspace Git Operations Isolation" and
"Contract: MCP Workspace GitHub Operations Isolation" (each says "Enforced by
`tools/check_forbidden_calls.py` … import-linter cannot resolve external subpackages")
in place with:

```ini
# -----------------------------------------------------------------------------
# Contract: MCP Workspace Isolation
# -----------------------------------------------------------------------------
# The 'mcp_workspace' package is imported only by the modules listed in
# `ignore_imports`; everything else uses the shims. import-linter folds external
# subpackages into the top-level package, so the whole package is forbidden.
# Add a new importer here deliberately; an ignore that matches nothing fails.
# -----------------------------------------------------------------------------
[importlinter:contract:mcp_workspace_isolation]
name = MCP Workspace Isolation
type = forbidden
source_modules =
    mcp_coder
forbidden_modules =
    mcp_workspace
ignore_imports =
    mcp_coder.mcp_workspace -> mcp_workspace
    mcp_coder.mcp_workspace_git -> mcp_workspace
    mcp_coder.mcp_workspace_github -> mcp_workspace
    mcp_coder.checks.branch_status -> mcp_workspace
```

Do not touch the `subprocess_isolation` and `quality_tools_isolation` comments that
reference the script.

### 2. `tools/check_forbidden_calls.py`

- `RULES`: delete the `Rule("workspace-git-direct-import", …)` and
  `Rule("workspace-github-direct-import", …)` entries. `RULES` keeps `git` and
  `quality-tools`. No function signatures change.
- `Rule`: remove the `exclude` field (and its mention in the class docstring:
  "A forbidden pattern and the roots it applies to."). No remaining rule uses it.
  Drop the `()` exclude argument from the `git` and `quality-tools` rule definitions.
- `_applies`: remove the `if rel_path in rule.exclude: return False` check; it becomes
  `return any(rel_path.startswith(f"{root}/") for root in rule.paths)`.
- Module docstring:
  - Summary line → `Fail if ``src/`` runs git or quality tools as a subprocess.`
  - `Rules (no allowlist beyond each shim importing its own upstream package):` →
    `Rules (no allowlist):`
  - Delete the `workspace-git-direct-import` and `workspace-github-direct-import` bullets.
  - Leave the "out of scope" line for step 2.

### 3. `tests/tools/test_check_forbidden_calls.py`

Delete `test_git_operations_import_excluded_in_shim`,
`test_git_operations_import_elsewhere_is_hit`,
`test_github_operations_import_excluded_in_shim`,
`test_github_operations_import_elsewhere_is_hit`. No new tests: the contract itself is
the test, verified by `run_lint_imports_check`.

### 4. `docs/architecture/enforcement.md`, "Shim boundary", first paragraph

Replace with (keep the second paragraph about quality tools unchanged):

> Git and the `mcp_workspace` git/GitHub operations are reached only through the shims
> `mcp_coder.mcp_workspace_git` and `mcp_coder.mcp_workspace_github`. The
> `mcp_workspace_isolation` contract in [`.importlinter`](../../.importlinter) forbids
> importing `mcp_workspace` outside the modules in its `ignore_imports`, which holds the
> full list of allowed importers. import-linter folds external subpackages into the top-level package, so it
> cannot stop an allowed importer from using another part of `mcp_workspace` (e.g. the
> git shim importing `github_operations`); the shims are small and review covers that.
> import-linter cannot see subprocess calls, so the `git` rule in `RULES` in
> [`tools/check_forbidden_calls.py`](../../tools/check_forbidden_calls.py) guards literal
> argv lists.

### 5. `docs/repository-setup/quality-and-security-checks.md`, `forbidden-calls` bullet

Replace the bullet body with:

> text scan of `src/` for literal `["git", …]` argv lists and literal argv lists that run
> a Python quality tool (`["pytest", …]`, `"-m", "pytest"`, `"run", "pytest"`). Why:
> [`enforcement.md`](../architecture/enforcement.md#shim-boundary).

## ALGORITHM

None — configuration, deletion and prose only.

## DATA

`find_violations` / `scan` / `main` unchanged; `RULES` shrinks from 4 to 2 entries.

## Checks

1. `run_lint_imports_check` — must pass, including the new contract. If it fails on
   `mcp_workspace_isolation`, write one line to `pr_info/.blocked.txt` with the reported
   import or unmatched ignore and stop.
2. `run_pytest_check(extra_args=["-n", "auto", "tests/tools/test_check_forbidden_calls.py"])`
3. `run_format_code`, `run_pylint_check`, `run_mypy_check`, `run_ruff_check`
4. Fast unit tests (marker exclusions from CLAUDE.md).

## Commit

`ci(forbidden-calls): move mcp_workspace import rules to import-linter`
