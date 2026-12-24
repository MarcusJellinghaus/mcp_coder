# Step 9 — Launchers

Issue point 10. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_9.md`). Implement
> step 9 only: add `claude.sh` and `claude_local.sh` to the launcher list and table, and
> mark the mcp-workspace `PYTHONPATH` example as Windows-only. Run the project's checks,
> then make one commit.

## WHERE

- `docs/repository-setup/claude-code.md` — `## Launcher Scripts` (keep the heading), the
  "Environment Variables" sentence naming the launchers, and "`mcp-workspace` Server" →
  "Required env"
- `docs/repository-setup/README.md` — shared-files row `claude_local.bat` / `claude.bat`

## WHAT

1. `claude-code.md`, "Launcher Scripts": "Two launcher scripts" → list `claude.bat` /
   `claude.sh` (standard) and `claude_local.bat` / `claude_local.sh` (local source).
   "Environment Variables": add `claude.sh`, `claude_local.sh` to the launcher names.
2. `claude-code.md`, mcp-workspace "Required env": mark
   `PYTHONPATH: ${MCP_CODER_VENV_DIR}\Lib\` as the Windows form.
3. Setup `README.md`: row becomes `claude_local.bat` / `claude.bat`, `claude_local.sh` /
   `claude.sh`; "What to adjust" mentions the Claude path for both.

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): list the POSIX launchers`
