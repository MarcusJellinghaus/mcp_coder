# Step 9 — Launchers and `jenkins_watch` note

Issue points 10 and 12. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_9.md`). Implement
> step 9 only: add `claude.sh` and `claude_local.sh` to the launcher list and table, give
> the POSIX form next to the Windows-only launcher details, mark the mcp-workspace
> `PYTHONPATH` example as Windows-only, and add one line to the `/jenkins_watch` row. Run
> the project's checks, then make one commit.

## WHERE

- `docs/repository-setup/claude-code.md` — `## Launcher Scripts` (keep the heading), the
  "Environment Variables" sentence and table, "`mcp-workspace` Server" → "Required env",
  and the "Meta" command table, `/jenkins_watch` row
- `docs/repository-setup/README.md` — shared-files row `claude_local.bat` / `claude.bat`

## WHAT

1. `claude-code.md`, "Launcher Scripts": "Two launcher scripts" → list `claude.bat` /
   `claude.sh` (standard) and `claude_local.bat` / `claude_local.sh` (local source).
   The sentence "Both check the tool env for `mcp-workspace.exe` and `mcp-tools-py.exe`"
   (claude-code.md:196): name the binaries without the extension, e.g. "check the tool env
   for `mcp-workspace` and `mcp-tools-py` (`.exe` on Windows)".
2. `claude-code.md`, "Environment Variables": add `claude.sh`, `claude_local.sh` to the
   launcher names. Table row `MCP_CODER_PROJECT_DIR` (claude-code.md:137): value
   `%CD%` (Windows) / `$PWD` (POSIX) instead of `%CD%` alone.
3. `claude-code.md`, mcp-workspace "Required env": mark
   `PYTHONPATH: ${MCP_CODER_VENV_DIR}\Lib\` as the Windows form.
4. `claude-code.md`, "Meta" table, `/jenkins_watch` row: append to the Purpose cell
   "`init` does not deploy the `tools/jenkins_*` scripts." The skill stays deployed
   (`/epic_run` builds on it).
5. Setup `README.md`: row becomes `claude_local.bat` / `claude.bat`, `claude_local.sh` /
   `claude.sh`; "What to adjust" mentions the Claude path for both.

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): list the POSIX launchers, note jenkins scripts`
