# Step 8 — Repo-neutral headers: `forbidden_calls_check`, `tools/__init__.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md` exactly.
> Replace the header comments / docstring so the files can be copied to any repo unchanged.
> No behaviour change, no tests. Run the checks, produce one commit.

## WHERE
- `tools/forbidden_calls_check.sh`
- `tools/forbidden_calls_check.bat`
- `tools/__init__.py`

## WHAT
- `forbidden_calls_check.sh` line 2:
  `# Check src for git and quality-tool subprocess argv and direct mcp_workspace imports`
  → ``# Run tools/check_forbidden_calls.py; the rules are in its RULES``
- `forbidden_calls_check.bat` line 2 →
  `REM Run tools\check_forbidden_calls.py; the rules are in its RULES`
- Usage lines and the commands stay unchanged.
- `tools/__init__.py` docstring:
  `"""Tools package for MCP Coder development utilities."""`
  → `"""Development scripts for this repository (CI helpers and local tools)."""`

## ALGORITHM
None.

## Verification
- `search_files` for `mcp_workspace|MCP Coder` in these three files → no hits.
- Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`chore(tools): repo-neutral headers for shared tool files`
