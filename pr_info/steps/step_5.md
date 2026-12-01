# Step 5 — `pydeps_graph.{sh,bat}` fixes and the dependency-graph readme

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` exactly.
> Edit the two pydeps scripts and `docs/architecture/dependencies/readme.md`. No tests
> (shell scripts; Bash is not available). Run the checks, produce one commit.

## WHERE
- `tools/pydeps_graph.sh`
- `tools/pydeps_graph.bat`
- `docs/architecture/dependencies/readme.md`
- Reference: mcp-workspace `tools/pydeps_graph.bat` (the `where pydeps` block).

## WHAT

### Both scripts
- DOT step: stderr to null instead of into the committed `.dot`:
  - `.sh`: `... --show-dot > docs/architecture/dependencies/pydeps_graph.dot 2>/dev/null || true`
  - `.bat`: `... --show-dot > docs/architecture/dependencies/pydeps_graph.dot 2>nul`
- Drop every line claiming `pydeps_graph.html` renders the DOT file:
  - header comment `Alternatively, view pydeps_graph.html which renders DOT in browser.`
  - `.bat` success branch: `echo To view HTML: start ...pydeps_graph.html`
  - failure branch (both): the `echo.`/empty-echo line before, plus
    `Alternative: View the HTML version which renders DOT in browser:` and the following
    `start`/`open ...pydeps_graph.html` line.
- Keep the "Options used" comment block and the `To view SVG` / `To view` line.

### `.bat` only
Insert before `echo Generating dependency graph with pydeps...`:
```bat
where pydeps >nul 2>&1
if errorlevel 1 (
    echo ERROR: pydeps not found. Install with: pip install pydeps
    exit /b 1
)
```

### `docs/architecture/dependencies/readme.md`
- `dependency_graph.html`, `dependency_report.html` row: say the graph is committed and the
  report is gitignored (e.g. "tach diagram (committed) and report (gitignored) of the
  declared module dependencies").
- `pydeps_graph.html` row: "static snapshot with its own hard-coded graph; does not render
  the `.dot` and is not regenerated" (Produced by: "static; not regenerated").

## ALGORITHM
None.

## Verification
- `search_files` for `renders DOT|View the HTML|To view HTML` in `tools/` → no hits.
- Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`fix(tools): keep pydeps stderr out of the committed .dot`
