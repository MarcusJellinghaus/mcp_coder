# Step 4 — Update `docs/environments/environments.md`; acceptance greps

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Change only the file listed under WHERE. Run the checks listed at the end.
> Produce exactly one commit.

## WHERE

- `docs/environments/environments.md` (env var table, rows `DISABLE_AUTOUPDATER` and `MCP_TIMEOUT`)

## WHAT

Change only the "Set by" column (4th column):

- `DISABLE_AUTOUPDATER`:
  `` `llm/env.py` (default `DISABLE_AUTOUPDATER_DEFAULT` from `llm/claude_settings.py`), `command_templates.py`, batch launchers ``
- `MCP_TIMEOUT`:
  `` `llm/env.py` (default `MCP_TIMEOUT_MS` from `llm/claude_settings.py`), the test-command templates in `command_templates.py`, `vscodeclaude/session_setup.py`, batch launchers ``

## HOW / ALGORITHM / DATA

Documentation only — no code.

## Tests (TDD)

None (docs-only step).

## Acceptance greps

Use `mcp__mcp-workspace__search_files` with `glob="src/**/*.py"`:

1. `pattern="30000"` → exactly one match, in `src/mcp_coder/llm/claude_settings.py`.
2. `pattern="DISABLE_AUTOUPDATER=1"` → no match.
3. `pattern="\"DISABLE_AUTOUPDATER\", \"1\""` → no match.
4. `pattern="DISABLE_AUTOUPDATER_DEFAULT\s*(:\s*str\s*)?="` → exactly one match, in `claude_settings.py`.

If any grep fails, write one line to `pr_info/.blocked.txt` naming the failing
grep and stop.

## Checks

- Fast unit test suite, pylint, mypy, `run_tach_check`, `run_lint_imports_check`
- `run_format_code`, then commit: `docs(environments): name the claude_settings constants as source of the Claude env defaults`
